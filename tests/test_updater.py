"""Tests for program updates: release parsing, checksum, safe extraction and the install over a copy of the program."""
import hashlib
import io
import json
import os
import socket
import sqlite3
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import closing
from pathlib import Path
from unittest import mock

from tests import test_api
from tools import build_release
from wmm import swap
from wmm.agent import shutdown, updater
from wmm.server import api

RELEASE = {"tag_name": "v9.9.9", "body": "notes", "html_url": "https://github.com/mrbot0/WMMS/releases/tag/v9.9.9",
           "assets": [{"name": "WindowsMaintenanceManager-9.9.9.zip", "browser_download_url": "https://github.com/x/zip"},
                      {"name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/x/sums"}]}


class Parsing(unittest.TestCase):
    def test_release_and_versions(self):
        r = updater.parse_release(RELEASE)
        self.assertEqual((r["version"], r["zip_name"]), ("9.9.9", "WindowsMaintenanceManager-9.9.9.zip"))
        self.assertGreater(updater.version_tuple("v2.10.0"), updater.version_tuple("2.9.9"))
        with self.assertRaises(updater.UpdateError):
            updater.version_tuple("latest")

    def test_check(self):
        with mock.patch.object(updater, "_get", return_value=json.dumps(RELEASE).encode()):
            self.assertTrue(updater.check("2.1.0")["available"])
            self.assertFalse(updater.check("9.9.9")["available"])
        nessuna = urllib.error.HTTPError(updater.LATEST_URL, 404, "Not Found", {}, None)
        with mock.patch.object(updater, "_get", side_effect=nessuna):
            self.assertIn("no release", updater.check("2.1.0")["reason"])

    def test_github_answers_few_questions(self):
        for codice in (403, 429):
            with mock.patch.object(updater, "_get", side_effect=urllib.error.HTTPError(updater.LATEST_URL, codice, "rate limit", {}, None)):
                r = updater.check("1.0.0")
            self.assertEqual((r["available"], r["latest"]), (False, None))
            self.assertIn("try again later", r["reason"])
        with mock.patch.object(updater, "_get", side_effect=urllib.error.HTTPError(updater.LATEST_URL, 500, "broken", {}, None)), self.assertRaises(updater.UpdateError):
            updater.check("1.0.0")

    def test_checksum_lookup_and_download_hosts(self):
        h = "a" * 64
        self.assertEqual(updater.expected_hash(f"{h}  x.zip\n{'b' * 64}  y.zip", "x.zip"), h)
        with self.assertRaises(updater.UpdateError):
            updater.expected_hash(f"{h}  other.zip", "x.zip")
        with self.assertRaises(updater.UpdateError):
            updater._get("https://evil.example.com/x.zip", 10)


class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.zip = build_release.build(self.base / "release")
        self.version = build_release.version()
        self.rilascio = {"version": self.version, "zip_name": self.zip.name, "zip_url": "https://github.com/zip", "sums_url": "https://github.com/sums"}
        self.target = self.base / "installed"
        (self.target / "dati").mkdir(parents=True)
        (self.target / "dati" / "wmm.db").write_text("history", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def serve(self, pacchetto: bytes, sums: str):
        return mock.patch.object(updater, "_get", side_effect=lambda url, *a, **k: pacchetto if url.endswith("zip") else sums.encode())

    def test_install_copies_the_program_and_keeps_the_data(self):
        with self.serve(self.zip.read_bytes(), (self.base / "release" / "SHA256SUMS.txt").read_text()):
            esito = updater.install(self.rilascio, self.base / "dati", target=self.target)
        self.assertEqual(esito["installed"], self.version)
        self.assertTrue((self.target / "wmm" / "agent" / "updater.py").exists())
        self.assertEqual((self.target / "dati" / "wmm.db").read_text(encoding="utf-8"), "history")

    def test_wrong_checksum_installs_nothing(self):
        with self.serve(self.zip.read_bytes(), f"{'0' * 64}  {self.zip.name}"):
            with self.assertRaises(updater.UpdateError):
                updater.install(self.rilascio, self.base / "dati", target=self.target)
        self.assertFalse((self.target / "wmm").exists())

    def test_zip_with_paths_outside_its_folder_is_refused(self):
        dati = io.BytesIO()
        with zipfile.ZipFile(dati, "w") as zf:
            zf.writestr("../../evil.txt", "x")
        pacchetto = dati.getvalue()
        with self.serve(pacchetto, f"{hashlib.sha256(pacchetto).hexdigest()}  {self.zip.name}"):
            with self.assertRaises(updater.UpdateError):
                updater.install(self.rilascio, self.base / "dati", target=self.target)
        self.assertFalse((self.base / "evil.txt").exists())

    def test_package_of_another_version_is_refused(self):
        rilascio = dict(self.rilascio, version="9.9.9")
        with self.serve(self.zip.read_bytes(), (self.base / "release" / "SHA256SUMS.txt").read_text()):
            with self.assertRaises(updater.UpdateError):
                updater.install(rilascio, self.base / "dati", target=self.target)


class UpdateApi(unittest.TestCase):
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request
    admin = True

    def test_the_console_proves_that_it_knows_the_key(self):
        stato, dati, _ = self.request("GET", "/api/v1/agent/proof?nonce=" + "a" * 32, token=False)
        self.assertEqual(stato, 200)
        self.assertNotIn(self.agent.token, json.dumps(dati))
        self.assertTrue(swap.proves(self.port, self.agent.token))
        self.assertFalse(swap.proves(self.port, "0" * 32))
        self.assertEqual(self.request("GET", "/api/v1/agent/proof?nonce=x")[0], 400)

    def test_nobody_else_can_listen_on_the_port(self):
        with socket.socket() as altro:
            altro.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with self.assertRaises(OSError):
                altro.bind(("127.0.0.1", self.port))

    def test_a_new_console_takes_only_a_well_formed_key(self):
        for valore, atteso in (("c" * 32, True), ("short", False)):
            with mock.patch.dict("os.environ", {"WMM_NEXT_KEY": valore}):
                nuovo = api.Agent(Path(self.tmp.name), preview=True, admin=False)
                self.assertEqual(nuovo.token == valore, atteso)
                self.assertNotIn("WMM_NEXT_KEY", os.environ)  # programs started by the console never see it

    def test_check_and_install(self):
        with mock.patch.object(updater, "check", return_value={"available": False, "current": "2.2.0", "latest": "2.2.0", "reason": ""}):
            self.assertEqual(self.request("GET", "/api/v1/update/check")[0], 200)
            self.assertEqual(self.request("POST", "/api/v1/update/install")[0], 409)
        disponibile = dict(updater.parse_release(RELEASE), available=True, current="2.2.0", latest="9.9.9")
        with mock.patch.object(updater, "check", return_value=disponibile), mock.patch.object(updater, "prepare", return_value=(Path("new"), "x")), \
                mock.patch.object(updater, "msi_installed", return_value=False) as msi, mock.patch.object(updater, "refusal", return_value="") as rifiuto, \
                mock.patch.object(shutdown, "scheduled_run_active", return_value=True) as pianificata, mock.patch.object(updater, "trial") as prova, \
                mock.patch.object(updater, "launch", return_value={"installed": "9.9.9", "restart": True, "next_key": "e" * 32}) as parte, \
                mock.patch.object(updater, "install_msi", return_value={"installed": "9.9.9", "method": "msi"}) as con_msi, \
                mock.patch.object(self.agent, "_schedule_shutdown") as chiude:
            self.assertGreaterEqual(self.request("POST", "/api/v1/update/install")[0], 400)  # a schedule is running: not now
            pianificata.return_value = False
            rifiuto.return_value = "project folder"
            self.assertGreaterEqual(self.request("POST", "/api/v1/update/install")[0], 400)
            prova.assert_not_called()
            rifiuto.return_value = ""
            prova.side_effect = updater.UpdateError("the new version does not work")
            self.assertGreaterEqual(self.request("POST", "/api/v1/update/install")[0], 400)
            parte.assert_not_called()  # it failed its trial: the console stays open and untouched
            chiude.assert_not_called()
            prova.side_effect = None
            stato, dati, _ = self.request("POST", "/api/v1/update/install")
            self.assertEqual((stato, dati["installed"], dati["restart"], dati["next_key"]), (200, "9.9.9", True, "e" * 32))
            with closing(sqlite3.connect(Path(self.tmp.name) / "wmm.db")) as db:
                registrato = "".join(str(r) for r in db.execute("SELECT * FROM runs"))
            self.assertIn("9.9.9", registrato)
            self.assertNotIn("e" * 32, registrato)  # History never holds the key
            parte.assert_called_once()
            chiude.assert_called_once()
            # A copy installed with the MSI is updated with the MSI, so Windows Installer keeps knowing what is installed.
            msi.return_value = True
            disponibile["msi_url"] = "https://github.com/x/msi"
            self.assertEqual(self.request("POST", "/api/v1/update/install")[1]["method"], "msi")
            con_msi.assert_called_once()
            parte.assert_called_once()
        self.assertEqual(self.request("POST", "/api/v1/update/back")[0], 409)  # nothing to go back to
        self.assertEqual(self.request("GET", "/api/v1/update/status")[1]["previous"], None)
        with mock.patch.object(updater, "check", side_effect=updater.UpdateError("offline")):
            self.assertEqual(self.request("GET", "/api/v1/update/check")[0], 502)


if __name__ == "__main__":
    unittest.main()
