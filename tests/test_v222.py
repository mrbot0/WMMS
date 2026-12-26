"""Tests for 2.22: who used the camera, permissions of the apps, stolen passwords, quarantine, programs removed or installed
together, the move to a new PC, updates of Windows and drivers. Nothing of this PC changes: registry, uninstallers, winget,
DISM and pnputil are given by the tests, except for a real quarantine that only an administrator can make (the CI)."""
import base64
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests import test_api
from wmm.agent import acl, apps, appsettings, bulk, centralmove, consent, deploy, driverstore, pcmove, pwned, quarantine, suspicious, traffic, undo, wifiqr, winupdates
from wmm.agent.core import is_admin


def wait_for(domanda, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        if domanda():
            return True
        time.sleep(0.02)
    return False


def filetime(quando: datetime) -> int:
    return int((quando.astimezone(timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds() * 10_000_000)


class Registry:
    """The values of one key, with the undo journal reading them as it reads the real registry."""

    def __init__(self, **valori):
        self.v = dict(valori)

    def write(self, nome, valore, tipo=None):
        self.v[nome] = valore

    def delete(self, nome):
        self.v.pop(nome, None)


class UsesTests(unittest.TestCase):
    ORA = datetime(2026, 12, 26, 12, 0, 0)

    def row(self, app, giorni=0, minuti=1, cosa="webcam", desktop=True, **k):
        inizio = self.ORA - timedelta(days=giorni)
        return dict({"capability": cosa, "app": app, "desktop": desktop, "start": filetime(inizio), "stop": filetime(inizio + timedelta(minutes=minuti)) if minuti is not None else 0}, **k)

    def test_uses_of_one_program_are_one_row(self):
        with mock.patch.object(traffic, "store_names", lambda f: {x: "Camera" for x in f}):
            righe = consent.uses([self.row("C:\\Zoom\\app-1.2.3\\Zoom.exe", 3, 10), self.row("C:\\Zoom\\app-1.2.4\\Zoom.exe", 1, 5), self.row("C:\\Zoom\\app-1.2.4\\Zoom.exe", 1, 5),
                                  self.row("C:\\Zoom\\app-1.2.4\\Zoom.exe", 90, 5), self.row("Microsoft.WindowsCamera_8wekyb3d8bbwe", 2, 1, desktop=False), self.row("C:\\x.exe", 1, 1, cosa="contacts")], [], self.ORA)
        self.assertEqual([(r["name"], r["times"], r["seconds"], r["now"]) for r in righe], [("Zoom", 2, 900, False), ("Camera", 1, 60, False)])
        self.assertTrue(righe[0]["app"].endswith("app-1.2.4\\Zoom.exe"))

    def test_now_only_while_the_program_is_open(self):
        aperto = self.row("C:\\Zoom\\Zoom.exe", 0, None)
        self.assertTrue(consent.uses([aperto], ["c:\\zoom\\zoom.exe"], self.ORA)[0]["now"])
        self.assertFalse(consent.uses([aperto], [], self.ORA)[0]["now"])  # Windows wrote no end because the PC was turned off

    def test_the_database_of_windows(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "CapabilityAccessManager.db"
            with sqlite3.connect(f) as db:
                for t in ("Capabilities", "BinaryFullPaths", "PackageFamilyNames", "Users", "FileIDs", "AccessGUIDs", "ProgramIDs", "AppNames"):
                    db.execute(f"CREATE TABLE {t} (ID INTEGER PRIMARY KEY, StringValue TEXT)")
                db.executemany("INSERT INTO Capabilities VALUES (?, ?)", [(1, "webcam"), (2, "somethingElse")])
                db.execute("INSERT INTO BinaryFullPaths VALUES (1, 'C:\\Zoom\\Zoom.exe')")
                db.execute("INSERT INTO PackageFamilyNames VALUES (1, 'Microsoft.WindowsCamera_8wekyb3d8bbwe')")
                colonne = "ID INTEGER PRIMARY KEY, LastUsedTimeStart INTEGER, LastUsedTimeStop INTEGER, AccessBlocked INTEGER, Capability INTEGER, UserSid INTEGER"
                db.execute(f"CREATE TABLE NonPackagedUsageHistory ({colonne}, BinaryFullPath INTEGER)")
                db.execute(f"CREATE TABLE PackagedUsageHistory ({colonne}, PackageFamilyName INTEGER)")
                t = filetime(self.ORA)
                db.execute("INSERT INTO NonPackagedUsageHistory VALUES (1, ?, ?, 0, 1, 1, 1)", (t, t + 600_000_000))
                db.execute("INSERT INTO NonPackagedUsageHistory VALUES (2, ?, ?, 0, 2, 1, 1)", (t, t))
                db.execute("INSERT INTO PackagedUsageHistory VALUES (1, ?, ?, 1, 1, 1, 1)", (t, t))
            db.close()
            letto = consent.read_database(Path(d), f)
        self.assertEqual(letto["state"], "read")
        self.assertEqual({(r["app"], r["desktop"], bool(r.get("blocked"))) for r in letto["rows"] if r["capability"] == "webcam"},
                         {("C:\\Zoom\\Zoom.exe", True, False), ("Microsoft.WindowsCamera_8wekyb3d8bbwe", False, True)})
        self.assertFalse([r for r in letto["rows"] if r["capability"] not in ("webcam", "microphone", "location")])

    def test_the_copy_is_closed_before_anything_is_in_it(self):
        with tempfile.TemporaryDirectory() as d:
            f, visti = Path(d) / "x.db", []
            f.write_bytes(b"not a database at all" * 50)
            vera = shutil.copyfile

            def copia(da, a):
                visti.append((acl.read(Path(a).parent)[1], acl.open_to_others(Path(a).parent, 0x1), os.listdir(Path(a).parent)))
                return vera(da, a)
            with mock.patch.object(consent.shutil, "copyfile", copia):
                consent.read_database(Path(d), f)
            self.assertEqual(visti, [(True, False, [])])  # no permission from the folder above, nobody else reads, still empty
            self.assertEqual(os.listdir(d), ["x.db"])
            with mock.patch.object(acl, "new_folder", side_effect=OSError("no")), mock.patch.object(consent.shutil, "copyfile") as copiato:
                self.assertEqual(consent.read_database(Path(d), f)["state"], "error")
            copiato.assert_not_called()

    def test_a_missing_or_broken_database(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(consent.read_database(Path(d), Path(d) / "no.db")["state"], "none")
            (Path(d) / "x.db").write_bytes(b"not a database at all" * 50)
            self.assertEqual(consent.read_database(Path(d), Path(d) / "x.db")["state"], "error")


class PermissionTests(unittest.TestCase):
    APP = "Microsoft.WindowsCamera_8wekyb3d8bbwe"

    def test_what_an_app_may_do(self):
        def registro(capacita):
            yield {"capability": "webcam", "app": self.APP, "desktop": False, "state": "allow"}
            yield {"capability": "microphone", "app": self.APP, "desktop": False, "state": "allow"}
            yield {"capability": "location", "app": self.APP, "desktop": False, "state": "deny"}
            yield {"capability": "webcam", "app": "C:\\a-1.0\\x.exe", "desktop": True, "state": ""}
        with mock.patch.object(traffic, "store_names", lambda f: {x: "Camera" for x in f}):
            d = consent.permissions(registro, {"LetAppsAccessMicrophone": 0, "LetAppsAccessMicrophone_ForceDenyTheseApps": [self.APP]})
        self.assertEqual(d["apps"], [{"id": self.APP, "name": "Camera", "can": {"webcam": "allow", "microphone": "blocked", "location": "deny"}, "allowed": 1}])
        self.assertEqual(d["desktop"], {"webcam": 1})

    def test_block_and_give_back(self):
        r = Registry()
        with mock.patch.object(undo, "before_write") as prima:
            consent.block(self.APP, "webcam", True, r.v, r.write, r.delete)
            self.assertEqual(r.v, {"LetAppsAccessCamera_ForceDenyTheseApps": [self.APP], "LetAppsAccessCamera": 0})
            consent.block("Other.App_8wekyb3d8bbwe", "webcam", True, r.v, r.write, r.delete)
            consent.block(self.APP, "webcam", False, r.v, r.write, r.delete)
            self.assertEqual(r.v["LetAppsAccessCamera_ForceDenyTheseApps"], ["Other.App_8wekyb3d8bbwe"])
            consent.block("Other.App_8wekyb3d8bbwe", "webcam", False, r.v, r.write, r.delete)
        self.assertEqual(r.v, {})
        self.assertGreaterEqual(prima.call_count, 6)

    def test_refused(self):
        for famiglia, cosa, criteri in ((r"C:\x.exe", "webcam", {}), (self.APP, "broadFileSystemAccess", {}), (self.APP, "nothing", {}), (self.APP, "webcam", {"LetAppsAccessCamera": 2})):
            with self.assertRaises(consent.ConsentError):
                consent.block(famiglia, cosa, True, criteri, mock.Mock(side_effect=AssertionError), mock.Mock(side_effect=AssertionError))
        with self.assertRaises(consent.ConsentError):
            consent.page("https://example.com")
        self.assertTrue(consent.page("webcam").startswith("ms-settings:privacy-"))

    def test_names_of_the_store(self):
        nomi = traffic.store_names([self.APP, "Nobody.KnowsThis_8wekyb3d8bbwe"])
        self.assertEqual(nomi["Nobody.KnowsThis_8wekyb3d8bbwe"], "KnowsThis")
        self.assertTrue(nomi[self.APP])
        self.assertNotIn("ms-resource", nomi[self.APP])


class PwnedTests(unittest.TestCase):
    def test_only_five_characters_leave(self):
        impronta, chiesti = hashlib.sha1(b"password").hexdigest().upper(), []

        def servizio(url):
            chiesti.append(url)
            return f"{impronta[5:]}:9545824\r\n{'0' * 35}:0\r\n{'A' * 35}:3\r\n"
        self.assertEqual(pwned.ending(impronta[:5], servizio), {impronta[5:]: 9545824, "A" * 35: 3})  # those with 0 are false, only padding
        self.assertEqual(chiesti, [f"https://api.pwnedpasswords.com/range/{impronta[:5]}"])

    def test_refused_and_no_answer(self):
        for x in (hashlib.sha1(b"x").hexdigest().upper(), "abcde", "", None, "../.."):
            with self.assertRaises(ValueError):
                pwned.ending(x, mock.Mock(side_effect=AssertionError("asked")))
        with self.assertRaises(pwned.PwnedError):
            pwned.ending("ABCDE", mock.Mock(side_effect=urllib.error.URLError("down")))
        with self.assertRaises(pwned.PwnedError):
            pwned.ending("ABCDE", lambda url: "<html>login of the hotel</html>")

    def test_what_is_sent(self):
        with mock.patch.object(pwned.urllib.request, "urlopen") as apri:
            apri.return_value.__enter__.return_value = io.BytesIO(b"A" * 35 + b":1")
            pwned.ending("ABCDE")
        richiesta = apri.call_args[0][0]
        self.assertEqual((richiesta.get_header("Add-padding"), richiesta.data), ("true", None))


class QuarantineTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(os.path.realpath(tempfile.mkdtemp(prefix="wmm-test-")))
        self.addCleanup(shutil.rmtree, self.d, True)
        if not is_admin():  # a folder that only administrators open would be closed to this test too
            p = mock.patch.object(acl, "new_folder", lambda p, altri="": Path(p).mkdir())
            p.start()
            self.addCleanup(p.stop)
        self.exe = self.d / "spia.exe"
        self.dati = os.urandom(3 << 20 | 17)
        self.exe.write_bytes(self.dati)
        self.sha = hashlib.sha256(self.dati).hexdigest()

    def isolate(self, **k):
        return quarantine.isolate(self.d, str(self.exe), k.pop("sha", self.sha), "Unsigned", trova=k.pop("trova", lambda p: []), chiudi=k.pop("chiudi", mock.Mock()))

    def test_in_and_out(self):
        chiudi = mock.Mock()
        r = self.isolate(trova=lambda p: [77], chiudi=chiudi)
        chiudi.assert_called_once_with(77)
        self.assertFalse(self.exe.exists())
        magazzino = (self.d / "quarantine" / f"{r['id']}.wmmq").read_bytes()
        self.assertEqual(len(magazzino), len(self.dati))
        self.assertNotEqual(magazzino[:64], self.dati[:64])
        voce = quarantine.entries(self.d)[0]
        self.assertEqual((voce["name"], voce["sha256"], voce["why"]), ("spia.exe", self.sha, "Unsigned"))
        self.assertNotIn("key", voce)
        quarantine.restore(self.d, r["id"])
        self.assertEqual(self.exe.read_bytes(), self.dati)
        self.assertEqual((quarantine.entries(self.d), [f.name for f in (self.d / "quarantine").iterdir()]), ([], ["index.json"]))

    def test_undo_from_the_message(self):
        diario = undo.begin()
        try:
            self.isolate()
        finally:
            undo.end()
        modifiche = undo.finished(diario)
        self.assertEqual(len(modifiche), 1)
        self.assertIn("spia.exe", undo.describe(modifiche[0]))
        self.assertEqual(undo.restore(json.loads(json.dumps(modifiche))), (1, []))
        self.assertEqual(self.exe.read_bytes(), self.dati)
        self.assertEqual(undo.restore(modifiche)[0], 0)  # twice: it is no longer there

    def test_a_file_that_changed_is_left_alone(self):
        with self.assertRaises(quarantine.QuarantineError):
            self.isolate(sha="0" * 64)
        self.assertTrue(self.exe.exists())
        self.assertEqual((quarantine.entries(self.d), list((self.d / "quarantine").glob("*.wmmq"))), ([], []))

    def test_never_over_another_file_and_never_damaged(self):
        ident = self.isolate()["id"]
        self.exe.write_bytes(b"new")
        with self.assertRaises(quarantine.QuarantineError):
            quarantine.restore(self.d, ident)
        self.assertEqual(self.exe.read_bytes(), b"new")
        self.exe.unlink()
        f = self.d / "quarantine" / f"{ident}.wmmq"
        f.write_bytes(b"x" + f.read_bytes()[1:])
        with self.assertRaises(quarantine.QuarantineError):
            quarantine.restore(self.d, ident)
        self.assertFalse(self.exe.exists())
        quarantine.erase(self.d, ident)
        self.assertEqual(quarantine.entries(self.d), [])
        with self.assertRaises(quarantine.QuarantineError):
            quarantine.erase(self.d, ident)

    def test_the_permissions_come_back_on_this_file_only(self):
        acl.set_list(self.exe, acl.explicit(acl.sddl(self.exe)) + "(A;;0x1200a9;;;WD)")
        prima = acl.sddl(self.exe)
        ident = self.isolate()["id"]
        vere = acl.set_list_of

        def imposta(maniglia, testo):
            for prova in (lambda: self.exe.unlink(), lambda: self.exe.rename(self.d / "altrove.exe"), lambda: open(self.exe, "rb")):
                with self.assertRaises(OSError):  # until the permissions are on it nobody reaches it, not even who may write in the folder
                    prova()
            vere(maniglia, testo)
        with mock.patch.object(acl, "set_list_of", imposta):
            quarantine.restore(self.d, ident)
        self.assertEqual((acl.sddl(self.exe), self.exe.read_bytes()), (prima, self.dati))

    def test_a_file_that_appears_meanwhile_is_not_deleted(self):
        ident = self.isolate()["id"]
        with mock.patch.object(quarantine.os.path, "lexists", side_effect=lambda p: bool(self.exe.write_bytes(b"other") and False)), self.assertRaises(OSError):
            quarantine.restore(self.d, ident)
        self.assertEqual((self.exe.read_bytes(), len(quarantine.entries(self.d))), (b"other", 1))
        self.exe.unlink()
        with mock.patch.object(acl, "set_list_of", side_effect=OSError("no")), self.assertRaises(OSError):
            quarantine.restore(self.d, ident)
        self.assertEqual((self.exe.exists(), len(quarantine.entries(self.d))), (False, 1))

    def test_a_folder_that_became_a_link_is_refused(self):
        casa, altrove = self.d / "app" / "bin", self.d / "altrove"
        (altrove / "bin").mkdir(parents=True)
        casa.mkdir(parents=True)
        self.exe = Path(shutil.move(str(self.exe), str(casa / "spia.exe")))
        ident = self.isolate()["id"]
        shutil.rmtree(casa.parent)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(casa.parent), str(altrove)], check=True, capture_output=True)
        try:
            with self.assertRaisesRegex(quarantine.QuarantineError, "link"):
                quarantine.restore(self.d, ident)
            with self.assertRaisesRegex(quarantine.QuarantineError, "link"), quarantine._new_file(self.exe):  # swapped after the check
                self.fail("written through the link")
        finally:
            os.rmdir(casa.parent)
        self.assertEqual((list((altrove / "bin").iterdir()), len(quarantine.entries(self.d))), ([], 1))

    def test_a_file_in_use_stays(self):
        with open(self.exe, "r+b"), self.assertRaises((quarantine.QuarantineError, OSError)):  # someone is writing in it
            self.isolate()
        self.assertTrue(self.exe.exists())
        self.assertEqual(quarantine.entries(self.d), [])

    def test_what_cannot_be_taken(self):
        for p in (os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe"), sys.executable, str(Path(quarantine.__file__)), str(self.d / "missing.exe"), "spia.exe", "\\\\server\\x\\y.exe",
                  str(self.d) + "\\..\\x.exe", ""):
            with self.assertRaises(quarantine.QuarantineError, msg=p):
                quarantine.check(p)
        self.assertEqual(quarantine.check(str(self.exe)), str(self.exe))

    def test_a_second_name_is_refused(self):
        os.link(self.exe, self.d / "altro.exe")
        with self.assertRaises(quarantine.QuarantineError):
            self.isolate()

    def test_running(self):
        copia = self.d / "wmm-prova.exe"
        shutil.copyfile(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), copia)
        p = subprocess.Popen([str(copia), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.assertTrue(wait_for(lambda: quarantine.running(str(copia)) == [p.pid]))
        finally:
            p.kill()
            p.wait()

    @unittest.skipUnless(is_admin(), "needs an administrator (the CI is one)")
    def test_the_folder_is_closed(self):
        self.isolate()
        self.assertFalse(acl.open_to_others(self.d / "quarantine"))


class QueueTests(unittest.TestCase):
    def test_one_after_the_other(self):
        via, finiti = [], []

        def lavora(voce, coda):
            via.append(voce["id"])
            if voce["id"] == "b":
                raise KeyError("no")  # not foreseen by anyone: the list goes on
            return ("done", "") if voce["id"] == "a" else ("kept", "still there")
        q = bulk.Queue(lavora)
        q.start([{"id": x, "name": x.upper()} for x in "abc"], on_done=finiti.append)
        self.assertTrue(wait_for(lambda: finiti and not q.active))
        self.assertEqual([(v["id"], v["state"], v["text"]) for v in q.status()["items"]], [("a", "done", ""), ("b", "failed", "'no'"), ("c", "kept", "still there")])
        self.assertEqual(via, ["a", "b", "c"])

    def test_stop_and_a_second_list(self):
        dentro, avanti = threading.Event(), threading.Event()

        def lavora(voce, coda):
            dentro.set()
            avanti.wait(10)
            return "done", ""
        q = bulk.Queue(lavora)
        q.start([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}])
        dentro.wait(10)
        with self.assertRaises(bulk.BulkError):
            q.start([{"id": "c", "name": "C"}])
        self.assertTrue(q.stop()["stopping"])
        avanti.set()
        self.assertTrue(wait_for(lambda: not q.active))
        self.assertEqual([v["state"] for v in q.status()["items"]], ["done", "skipped"])
        for sbagliata in ([], [{"id": str(i), "name": ""} for i in range(bulk.MAX_ITEMS + 1)]):
            with self.assertRaises(bulk.BulkError):
                q.start(sbagliata)

    def remove(self, processi, installato, salta=lambda n: False):
        """`processi(n)` and `installato(n)` say how things are at the second n."""
        ora = [0]

        def aspetta(s):
            ora[0] += 1
        lavora = bulk.remover(run=lambda app: {"pid": 100}, installed=lambda i: installato(ora[0]), parents=lambda: processi(ora[0]), wait=aspetta, clock=lambda: float(ora[0]))
        coda = SimpleNamespace(skipped=lambda: salta(ora[0]))
        return lavora({"id": "x", "app": {}}, coda), ora[0]

    def test_an_uninstaller_that_hands_over_to_a_copy(self):
        # 100 starts 101 and ends; 101 works until second 30; the entry goes away at 25
        esito, quando = self.remove(lambda n: {101: 100, 1: 0} if n < 30 else {1: 0}, lambda n: n < 25)
        self.assertEqual((esito, quando), (("done", ""), 30))

    def test_closed_without_removing(self):
        (stato, _), quando = self.remove(lambda n: {100: 1} if n < 5 else {}, lambda n: True)
        self.assertEqual((stato, quando < 30), ("kept", True))

    def test_the_page_it_opens_at_the_end_does_not_block(self):
        (stato, _), quando = self.remove(lambda n: {200: 100}, lambda n: n < 10)
        self.assertEqual((stato, quando < 120), ("done", True))

    def test_go_on_and_too_long(self):
        self.assertEqual(self.remove(lambda n: {100: 1}, lambda n: True, lambda n: n > 3)[0][0], "kept")
        self.assertIn("30 minutes", self.remove(lambda n: {100: 1}, lambda n: True)[0][1])

    def test_install(self):
        lavora = bulk.installer(lambda op, i: {"ok": i == "A.B", "output": "one\n\nNo package found", "code": 1})
        self.assertEqual((lavora({"id": "A.B"}, None), lavora({"id": "C.D"}, None)), (("done", ""), ("failed", "No package found")))

    def test_packs(self):
        ids = [p["id"] for k in bulk.packs() for p in k["programs"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse([i for i in ids if not deploy.valid_id(i)])
        self.assertEqual(bulk.choose(["Notepad++.Notepad++", "Some.Thing", "Some.Thing"]), [{"id": "Notepad++.Notepad++", "name": "Notepad++"}, {"id": "Some.Thing", "name": "Some.Thing"}])
        for x in (["--all"], "A.B", None, ["A.B & calc"], [1]):
            with self.assertRaises(bulk.BulkError):
                bulk.choose(x)


class MoveTests(unittest.TestCase):
    RETE = {"ssid": "Casa & <mia>", "kind": "wpa2psk", "hidden": True, "key": "pa&<ss>1234"}

    def test_the_file(self):
        lettori = {"programs": lambda: ["Mozilla.Firefox", "bad id"], "wifi": lambda: [self.RETE], "printers": mock.Mock(side_effect=OSError("no spooler")), "drives": lambda: [{"letter": "Z", "path": "\\\\nas\\foto"}],
                   "preferences": lambda: {"extensions": 0, "taskbar_side": 9, "unknown": 1}}
        d, mancano = pcmove.collect(list(pcmove.PARTS), lambda: {"format": "wmm-config/1", "app_settings": {}}, lettori)
        self.assertEqual(mancano, ["printers: no spooler"])
        self.assertEqual((d["programs"], d["preferences"]), (["Mozilla.Firefox"], {"extensions": 0}))
        blob = pcmove.seal(d, "una frase lunga")
        self.assertNotIn(b"pa&<ss>1234", blob)
        self.assertEqual(pcmove.unseal(blob, "una frase lunga"), d)
        mostrato = pcmove.summary(d)
        self.assertNotIn("pa&<ss>1234", str(mostrato))
        self.assertEqual((mostrato["wifi"], mostrato["console"]), ([{"ssid": "Casa & <mia>", "security": "WPA2"}], True))
        with self.assertRaises(centralmove.MoveError):
            pcmove.unseal(blob, "un'altra frase")
        for sbagliato in (b"", b"PK\x03\x04", centralmove.seal("una frase lunga", b"{}")):
            with self.assertRaises(pcmove.MoveError):
                pcmove.unseal(sbagliato, "una frase lunga")
        with self.assertRaises(pcmove.MoveError):
            pcmove.collect(["passwords"], dict, lettori)

    def test_a_file_written_by_someone_else(self):
        d = pcmove.clean({"format": "wmm-pc/1", "pc": 7, "programs": ["--help", "A.B", 3, "x.y;calc"], "wifi": [dict(self.RETE, kind="wpa2"), dict(self.RETE, key="short"), dict(self.RETE, ssid="a" * 40), "x", dict(self.RETE, ssid="a\nb")],
                          "printers": ["/x", "\\\\srv", "\\\\srv\\hp\\more", "\\\\srv\\hp"], "drives": [{"letter": "C", "path": "\\\\n\\s"}, {"letter": "Z:", "path": "\\\\n\\s"}, {"letter": "Z", "path": "C:\\Windows"}, {"letter": "Y", "path": "\\\\n\\s"}],
                          "preferences": {"extensions": True, "hidden": 2, "seconds": "1"}, "console": {"format": "other"}, "run": "calc.exe"})
        self.assertEqual({k: v for k, v in d.items() if k not in ("format", "date", "pc")},
                         {"programs": ["A.B"], "wifi": [], "printers": ["\\\\srv\\hp"], "drives": [{"letter": "Y", "path": "\\\\n\\s"}], "preferences": {"hidden": 2}})
        for x in (None, [], {"format": "x"}, {"format": "wmm-pc/1", "programs": 5}):
            if isinstance(x, dict) and x["format"] == "wmm-pc/1":
                self.assertEqual(pcmove.clean(x)["programs"], [])
            else:
                with self.assertRaises(pcmove.MoveError):
                    pcmove.clean(x)

    def test_wifi_as_windows_wants_it(self):
        letta = wifiqr.parse(pcmove.wifi_xml(self.RETE).split("?>", 1)[1])
        self.assertEqual({k: letta[k] for k in ("ssid", "kind", "hidden", "key", "protected")}, dict(self.RETE, protected=False))
        self.assertIn("<connectionMode>manual</connectionMode>", pcmove.wifi_xml({"ssid": "Bar", "kind": "open", "hidden": False, "key": ""}))  # an open network is never joined by itself

    def test_choose_and_apply(self):
        d = pcmove.clean({"format": "wmm-pc/1", "programs": ["A.B", "C.D"], "wifi": [self.RETE], "printers": ["\\\\srv\\hp"], "drives": [{"letter": "Z", "path": "\\\\nas\\foto"}], "preferences": {"hidden": 1, "seconds": 1}})
        scelti = pcmove.choose(d, {"programs": ["C.D", "E.F"], "wifi": [self.RETE["ssid"]], "drives": ["Z"], "preferences": ["seconds"], "console": True})
        self.assertEqual((scelti["programs"], scelti["printers"], scelti["preferences"], "console" in scelti), (["C.D"], [], {"seconds": 1}, False))
        wifi, pref = mock.Mock(), mock.Mock()
        r = pcmove.apply(scelti, wifi, mock.Mock(), mock.Mock(side_effect=OSError("password needed")), pref)
        self.assertEqual(r, {"done": 2, "errors": ["Z: \\\\nas\\foto: password needed"]})
        wifi.assert_called_once_with(self.RETE)
        pref.assert_called_once_with("seconds", 1)
        for x in (None, {}, {"programs": "all"}, {"programs": ["Z.Z"]}):
            with self.assertRaises(pcmove.MoveError):
                pcmove.choose(d, x)

    def test_what_winget_exports(self):
        testo = json.dumps({"Sources": [{"SourceDetails": {"Name": "winget"}, "Packages": [{"PackageIdentifier": "b.B"}, {"PackageIdentifier": "A.a"}, {"PackageIdentifier": "no"}]},
                                        {"SourceDetails": {"Name": "msstore"}, "Packages": [{"PackageIdentifier": "9NBLGGH4NNS1"}]}]})
        self.assertEqual(pcmove.parse_export(testo), ["A.a", "b.B"])

    def test_preferences_can_be_undone(self):
        with mock.patch.object(pcmove.winreg, "CreateKeyEx") as chiave, mock.patch.object(pcmove.winreg, "SetValueEx") as scrivi, mock.patch.object(undo, "before_write") as prima:
            pcmove.set_preference("extensions", 0)
            with self.assertRaises(pcmove.MoveError):
                pcmove.set_preference("extensions", 5)
        prima.assert_called_once_with(undo.HKCU, pcmove._ADV, "HideFileExt")
        self.assertEqual((scrivi.call_count, chiave.call_args[0][1]), (1, pcmove._ADV))


class UpdatesTests(unittest.TestCase):
    PACCHETTO = "Package_for_RollupFix~31bf3856ad364e35~amd64~~26100.4061.1.9"

    def test_the_list(self):
        d = {"fixes": [{"kb": "KB5054156", "kind": "Update", "date": "2025-10-10T00:00:00"}, {"kb": "KB5143899", "kind": "Update", "date": "2026-12-16T00:00:00"}, {"kb": "File 1", "kind": "", "date": ""}],
             "titles": {"KB5143899": "2026-12 Update (KB5143899)"},
             "packages": [{"name": self.PACCHETTO, "date": "2026-12-16T03:00:00", "url": "https://support.microsoft.com/help/5143899", "kind": "SecurityUpdate"},
                          {"name": "Package_for_KB5054156~31bf3856ad364e35~amd64~~26100.1.1.1", "date": "", "url": "", "kind": "Update"},
                          {"name": "Package_for_ServicingStack_4060~31bf3856ad364e35~amd64~~26100.4060.1.0", "date": "", "url": "", "kind": ""}, {"name": "evil /online", "date": "", "url": "", "kind": ""}]}
        righe = winupdates.installed(True, lambda admin: "noise\n" + json.dumps(d))
        self.assertEqual([(r["kb"], r["title"], bool(r["package"])) for r in righe], [("KB5143899", "2026-12 Update (KB5143899)", True), ("KB5054156", "", True)])
        with self.assertRaises(winupdates.UpdatesError):
            winupdates.installed(True, lambda admin: "Access denied")

    def test_remove(self):
        def dism(codice, testo=""):
            return mock.Mock(return_value=SimpleNamespace(returncode=codice, stdout=testo, stderr=""))
        self.assertEqual(winupdates.remove(self.PACCHETTO, dism(3010)), {"restart": True})
        self.assertEqual(winupdates.remove(self.PACCHETTO, dism(0)), {"restart": False})
        with self.assertRaisesRegex(winupdates.UpdatesError, "permanent"):
            winupdates.remove(self.PACCHETTO, dism(0x800F0825 - (1 << 32)))
        with self.assertRaisesRegex(winupdates.UpdatesError, "Something else"):
            winupdates.remove(self.PACCHETTO, dism(5, "Error\n\nSomething else\n"))
        for x in ("Package_for_ServicingStack_4060~31bf3856ad364e35~amd64~~26100.4060.1.0", "x", self.PACCHETTO + " /quiet", None):
            corri = dism(0)
            with self.assertRaises(winupdates.UpdatesError):
                winupdates.remove(x, corri)
            corri.assert_not_called()

    def test_pause(self):
        r, ora = Registry(), datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)
        with mock.patch.object(undo, "before_write") as prima:
            self.assertEqual(winupdates.pause(14, r.write, ora), {"until": "2027-01-09T10:00:00Z"})
            with self.assertRaises(winupdates.UpdatesError):
                winupdates.pause(365, r.write, ora)
        self.assertEqual((len(r.v), prima.call_count, r.v["PauseUpdatesExpiryTime"]), (6, 6, "2027-01-09T10:00:00Z"))


INF = """; a driver
[Version]
Signature = "$WINDOWS NT$"
Class     = Net
Provider  = %Maker%   ; who
DriverVer = 09/14/2025,22.20.0.1
[Strings]
Maker = "Intel; Corporation"
"""


class DriversTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(os.path.realpath(tempfile.mkdtemp(prefix="wmm-test-")))
        self.addCleanup(shutil.rmtree, self.d, True)
        if not is_admin():
            p = mock.patch.object(acl, "new_folder", lambda p, altri="": Path(p).mkdir())
            p.start()
            self.addCleanup(p.stop)
        self.comandi, self.codice = [], 0

    def pnputil(self, argomenti):
        self.comandi.append(argomenti)
        if argomenti[0] == "/export-driver":
            for nome in ("net.inf", "audio.inf"):
                c = Path(argomenti[2]) / f"{nome}_amd64_1234"
                c.mkdir()
                (c / nome).write_text(INF, encoding="utf-16")
                (c / "x.sys").write_bytes(b"x" * 100)
        return SimpleNamespace(returncode=self.codice, stdout="line\nThe reason\n", stderr="")

    def test_inf(self):
        self.assertEqual(driverstore.parse_inf(INF.encode()), {"maker": "Intel; Corporation", "class": "Net", "kind": "Network", "version": "22.20.0.1", "date": "2025-09-14"})
        self.assertEqual(driverstore.parse_inf(b"\x00\xff garbage")["maker"], "")

    def test_copy_and_back(self):
        r = driverstore.export(self.d, "here", self.pnputil, list)
        self.assertEqual(r["drivers"], 2)
        b = driverstore.backups(self.d, list)[0]
        self.assertEqual((len(b["drivers"]), b["drivers"][0]["kind"], b["id"].split("/")[0]), (2, "Network", "here"))
        scelto = b["drivers"][1]["id"]
        self.assertEqual(driverstore.restore(self.d, b["id"], [scelto, "..\\evil.inf"], self.pnputil, list), {"done": 1, "errors": [], "restart": False})
        self.assertEqual(self.comandi[-1], ["/add-driver", str(Path(b["path"]) / scelto.replace("/", "\\")), "/install"])
        self.codice = 3010
        self.assertEqual(driverstore.restore(self.d, b["id"], None, self.pnputil, list), {"done": 2, "errors": [], "restart": True})
        self.codice = 5
        with self.assertRaisesRegex(driverstore.DriversError, "The reason"):
            driverstore.restore(self.d, b["id"], None, self.pnputil, list)
        with self.assertRaises(driverstore.DriversError):
            driverstore.restore(self.d, b["id"], ["other"], self.pnputil, list)
        driverstore.erase(self.d, b["id"], list)
        self.assertEqual(driverstore.backups(self.d, list), [])

    def test_nothing_copied_leaves_nothing(self):
        with self.assertRaises(driverstore.DriversError):
            driverstore.export(self.d, "here", lambda a: SimpleNamespace(returncode=5, stdout="Access denied", stderr=""), list)
        self.assertEqual(list((self.d / "drivers").iterdir()), [])

    def test_wrong_names(self):
        (self.d / "elsewhere").mkdir()
        (self.d / "elsewhere" / driverstore.NOTE).write_text("{}", encoding="utf-8")
        (self.d / "drivers").mkdir()
        for x in ("", "here", "here/", "here/..", "here/../elsewhere", "here/..\\elsewhere", "Q/x", "here/missing", None):
            with self.assertRaises(driverstore.DriversError, msg=str(x)):
                driverstore.erase(self.d, x, list)
        self.assertTrue((self.d / "elsewhere").exists())
        self.assertEqual([p["id"] for p in driverstore.places(self.d, lambda: [Path("C:\\")])], ["here", "C"])


class RoutesTests(unittest.TestCase):
    admin = True
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request

    def ask(self, metodo, percorso, corpo=None, **k):
        stato, dati, _ = self.request(metodo, "/api/v1" + percorso, corpo, **k)
        return stato, dati

    def last_run(self):
        return self.ask("GET", "/history?limit=3")[1]["runs"][0]

    def patch(self, oggetto, nome, valore):
        p = mock.patch.object(oggetto, nome, valore)
        p.start()
        self.addCleanup(p.stop)

    def test_password_check(self):
        chiesti = []
        self.patch(pwned, "ending", lambda x: chiesti.append(x) or {"A" * 35: 5})
        self.assertEqual(self.ask("POST", "/privacy/password", {"start": "ABCDE"}), (200, {"found": {"A" * 35: 5}}))
        self.assertEqual(self.ask("POST", "/privacy/password", {"start": "ABCDEF"})[0], 400)  # never more than five
        self.assertEqual(self.ask("PUT", "/app-settings", {"offline": True})[0], 200)
        self.assertEqual(self.ask("POST", "/privacy/password", {"start": "ABCDE"})[0], 409)
        self.assertEqual(chiesti, ["ABCDE"])

    def test_block_a_permission(self):
        fatti = []
        self.patch(consent, "block", lambda *a: fatti.append(a) or {})
        app = "Microsoft.WindowsCamera_8wekyb3d8bbwe"
        self.assertEqual(self.ask("POST", "/privacy/block", {"app": app, "permission": "webcam", "on": True})[0], 400)
        self.assertEqual(self.ask("POST", "/privacy/block", {"app": app, "permission": "webcam", "on": True, "confirmed": True})[0], 200)
        self.assertEqual(self.ask("POST", "/privacy/block", {"app": app, "permission": "webcam", "on": False})[0], 200)
        self.assertEqual([f[2] for f in fatti], [True, False])
        self.assertEqual(self.last_run()["action_id"], "security.app_permission")
        self.assertEqual(self.ask("POST", "/privacy/settings", {"permission": "calc.exe"})[0], 409)

    def test_quarantine_only_what_was_checked(self):
        riga = {"path": "C:\\Temp\\spia.exe", "name": "spia.exe", "sha256": "ab", "reasons": ["Unsigned"]}
        self.patch(suspicious, "last", lambda d: {"rows": [riga]})
        self.patch(quarantine, "check", lambda p: p)
        fatti = []
        self.patch(quarantine, "isolate", lambda *a: fatti.append(a[1:]) or {"id": "0" * 12})
        self.assertEqual(self.ask("POST", "/security/quarantine", {"path": riga["path"]})[0], 400)
        self.assertEqual(self.ask("POST", "/security/quarantine", {"path": "C:\\Other\\x.exe", "confirmed": True})[0], 404)
        self.assertEqual(self.ask("POST", "/security/quarantine", {"path": riga["path"], "confirmed": True})[0], 200)
        self.assertEqual(fatti, [(riga["path"], "ab", "Unsigned")])
        self.assertEqual(self.ask("GET", "/security/quarantine"), (200, {"files": []}))
        for x in ("restore", "delete"):
            self.assertEqual(self.ask("POST", f"/security/quarantine/{x}", {"id": "../x", "confirmed": True})[0], 404)

    def test_uninstall_several(self):
        tutti = [{"id": c * 16, "name": n, "uninstall": "x.exe", "broken": n == "Rotto", "folder": "", "version": ""} for c, n in (("a", "Uno"), ("b", "Due"), ("c", "Rotto"))]
        rimasti = list(tutti)
        self.patch(self.agent, "_installed", lambda i: next(a for a in tutti if a["id"] == i))
        self.patch(apps, "read_installed", lambda: rimasti)
        self.patch(apps, "leftovers", lambda a, altri: [{"id": "0" * 12, "kind": "folder", "path": "C:\\Shared", "size_mb": 1.0}, {"id": a["id"][:12], "kind": "folder", "path": "C:\\" + a["name"], "size_mb": 1.0}])

        def togli(voce, coda):
            if voce["name"] == "Due":
                return "kept", "Its uninstaller closed without removing it."
            rimasti.remove(voce["app"])
            return "done", ""
        self.agent.removals._work = togli
        self.assertEqual(self.ask("POST", "/apps/bulk", {"ids": ["a" * 16]})[0], 400)
        self.assertEqual(self.ask("POST", "/apps/bulk", {"ids": ["c" * 16], "confirmed": True, "no_restore_point": True})[0], 409)
        self.assertEqual(self.ask("POST", "/apps/bulk", {"ids": [], "confirmed": True})[0], 400)
        with mock.patch("wmm.server.routes222.restore.ensure_point", side_effect=OSError("off")):
            self.assertEqual(self.ask("POST", "/apps/bulk", {"ids": ["a" * 16], "confirmed": True})[0], 412)
        with mock.patch("wmm.server.routes222.restore.ensure_point", return_value={"seq": 7}) as punto:
            codice, r = self.ask("POST", "/apps/bulk", {"ids": ["a" * 16, "b" * 16, "a" * 16], "confirmed": True})
        self.assertEqual((codice, r["restore_point"], punto.call_count, len(r["items"])), (202, 7, 1, 2))
        self.assertTrue(wait_for(lambda: not self.ask("GET", "/apps/bulk")[1]["active"]))
        d = self.ask("GET", "/apps/bulk")[1]
        self.assertEqual([v["state"] for v in d["items"]], ["done", "kept"])
        self.assertEqual([(l["path"], l["program"]) for l in d["leftovers"]], [("C:\\Shared", "Uno"), ("C:\\Uno", "Uno")])
        riga = self.last_run()
        self.assertEqual((riga["status"], "1 of 2 done" in riga["note"], "Due: Its uninstaller" in riga["note"]), ("warning", True, True))
        with mock.patch.object(apps, "recycle") as via:
            self.assertEqual(self.ask("POST", "/apps/bulk/leftovers", {"ids": ["a" * 12]})[1]["removed"], ["C:\\Uno"])
        via.assert_called_once_with("C:\\Uno")
        self.assertEqual(self.ask("POST", "/apps/bulk/leftovers", {"ids": ["f" * 12]})[0], 400)
        self.ask("POST", "/apps/bulk/stop")
        self.assertEqual(self.ask("GET", "/apps/bulk")[1]["leftovers"], [])

    def test_install_a_pack(self):
        self.agent.installs._work = lambda voce, coda: ("done", "")
        self.assertEqual(self.ask("POST", "/apps/packs", {"ids": ["Git.Git", "calc"], "confirmed": True})[0], 409)
        self.assertEqual(self.ask("POST", "/apps/packs", {"ids": ["Git.Git"], "confirmed": True})[0], 202)
        self.assertTrue(wait_for(lambda: self.last_run()["status"] == "ok"))
        self.assertEqual(self.ask("GET", "/apps/packs")[1]["state"]["items"][0]["name"], "Git")

    def test_the_new_pc(self):
        rete = {"ssid": "Casa", "kind": "wpa2psk", "hidden": False, "key": "segreta99"}
        self.patch(pcmove, "READERS", {})
        self.patch(pcmove, "collect", lambda parti, console: (pcmove.clean({"format": "wmm-pc/1", "pc": "VECCHIO", "programs": ["Git.Git"], "wifi": [rete], "console": console()}), []))
        self.assertEqual(self.ask("POST", "/pc-move/export", {"parts": ["wifi"], "password": "short"})[0], 400)
        codice, r = self.ask("POST", "/pc-move/export", {"parts": ["wifi", "console"], "password": "una frase lunga"})
        self.assertEqual((codice, r["name"].endswith(".wmmpc")), (200, True))
        self.assertNotIn("segreta99", str(r["summary"]) + str(base64.b64decode(r["file"])))
        corpo = {"file": r["file"], "password": "una frase lunga"}
        self.assertEqual(self.ask("POST", "/pc-move/inspect", dict(corpo, password="un'altra frase"))[0], 403)
        self.assertEqual(self.ask("POST", "/pc-move/inspect", dict(corpo, file="$$"))[0], 400)
        self.assertEqual(self.ask("POST", "/pc-move/inspect", corpo)[1]["pc"], "VECCHIO")
        scelte = {"wifi": ["Casa"], "programs": ["Git.Git"], "console": True}
        self.assertEqual(self.ask("POST", "/pc-move/apply", dict(corpo, choices=scelte))[0], 400)
        self.agent.installs._work = lambda voce, coda: ("done", "")
        with mock.patch.object(pcmove, "apply", side_effect=lambda d: {"done": len(d["wifi"]), "errors": []}) as fai:
            codice, r = self.ask("POST", "/pc-move/apply", dict(corpo, choices=scelte, confirmed=True))
        self.assertEqual((codice, r["done"], r["errors"], r["installs"]["items"][0]["id"]), (200, 2, [], "Git.Git"))
        self.assertEqual(fai.call_args[0][0]["wifi"], [rete])
        tutto = str([self.ask("GET", f"/history/runs/{v['id']}/log")[1] for v in self.ask("GET", "/history?limit=9")[1]["runs"]]) + str(self.agent.accounts.audit_list()["entries"])
        self.assertNotIn("segreta99", tutto)

    def test_the_console_goes_only_with_who_may_back_it_up(self):
        admin = {"X-WMM-Session": self.ask("POST", "/auth/setup", {"username": "admin", "password": "Adm1n!Move2026"})[1]["token"]}
        self.agent.accounts.create_user({"username": "tina", "role_id": "technician", "password": "T3chnic!Move2026"})
        tina = {"X-WMM-Session": self.ask("POST", "/auth/login", {"username": "tina", "password": "T3chnic!Move2026"})[1]["token"]}
        self.patch(pcmove, "collect", lambda parti, console: (pcmove.clean({"format": "wmm-pc/1", "pc": "VECCHIO", "programs": ["Git.Git"], "console": console() if "console" in parti else None}), []))
        self.patch(pcmove, "apply", lambda d: {"done": 0, "errors": []})
        password = "una frase lunga"
        self.assertEqual(self.ask("POST", "/pc-move/export", {"parts": ["programs", "console"], "password": password}, headers=tina)[0], 403)
        self.assertEqual(self.ask("POST", "/pc-move/export", {"parts": ["programs"], "password": password}, headers=tina)[0], 200)
        codice, r = self.ask("POST", "/pc-move/export", {"parts": ["programs", "console"], "password": password}, headers=admin)
        self.assertEqual(codice, 200)
        corpo = {"file": r["file"], "password": password, "choices": {"console": True}, "confirmed": True}
        with mock.patch.object(appsettings, "import_config", return_value={"skipped": []}) as importa:
            self.assertEqual(self.ask("POST", "/pc-move/apply", corpo, headers=tina)[0], 403)
            importa.assert_not_called()
            self.assertEqual(self.ask("POST", "/pc-move/apply", corpo, headers=admin)[0], 200)
            importa.assert_called_once()

    def test_updates_and_drivers(self):
        self.patch(winupdates, "installed", lambda admin: [])
        self.assertEqual(self.ask("GET", "/updates/installed")[1], {"updates": [], "admin": True, "pauses": [7, 14, 35]})
        self.assertEqual(self.ask("POST", "/updates/remove", {"package": "x", "confirmed": True})[0], 400)
        self.patch(winupdates, "remove", lambda p: {"restart": True})
        corpo = {"package": UpdatesTests.PACCHETTO, "kb": "KB5143899", "no_restore_point": True}
        self.assertEqual(self.ask("POST", "/updates/remove", corpo)[0], 400)
        self.assertEqual(self.ask("POST", "/updates/remove", dict(corpo, confirmed=True))[0], 202)
        self.assertTrue(wait_for(lambda: self.last_run()["status"] == "ok"))
        voce = self.ask("GET", "/updates/job")[1]["items"][0]
        self.assertEqual((voce["name"], voce["text"]), ("Remove the update KB5143899", "Restart the PC to finish."))
        self.assertEqual(self.ask("POST", "/updates/pause", {"days": 400, "confirmed": True})[0], 400)
        self.patch(driverstore, "restore", mock.Mock(side_effect=driverstore.DriversError("Windows accepted none of these drivers.")))
        self.assertEqual(self.ask("POST", "/drivers/restore", {"id": "here/x", "drivers": [], "confirmed": True})[0], 400)
        self.assertEqual(self.ask("POST", "/drivers/restore", {"id": "here/x", "drivers": ["a/b.inf"], "confirmed": True, "no_restore_point": True})[0], 202)
        self.assertTrue(wait_for(lambda: self.last_run()["status"] == "error"))
        self.assertIn("accepted none", self.last_run()["note"])
        self.assertEqual(self.ask("GET", "/drivers/backups")[1]["backups"], [])

    def test_nothing_starts_in_preview(self):
        self.agent.preview = True
        with mock.patch.object(bulk.Queue, "start", side_effect=AssertionError("started")):
            self.assertEqual(self.ask("POST", "/apps/packs", {"ids": ["Git.Git"], "confirmed": True}), (202, {"preview": True}))
            self.assertEqual(self.ask("POST", "/drivers/backups", {"confirmed": True}), (202, {"preview": True}))
        self.assertEqual(self.last_run()["status"], "preview")


if __name__ == "__main__":
    unittest.main()
