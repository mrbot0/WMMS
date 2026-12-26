"""Tests for 2.25: simple names of the tools, the console from the phone with a page for each area, readable colors.
The pages are tried in a real browser by tests/e2e/everyone_check.js (tests/test_e2e.py)."""
import json
import re
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import wmm  # noqa: F401  (puts the suite folder on the path)
from tests import test_api
from tests.test_v28 import sign_phone
from wmm.agent import actions, advisor, appsettings, fleet, phone

WEB = Path(wmm.__file__).parent / "web"
ENTRY = re.compile(r'^    ("(?:[^"\\]|\\.)*"): \[("(?:[^"\\]|\\.)*"), ("(?:[^"\\]|\\.)*")\],?$', re.M)
SCORES = {"performance": 78, "cleanup": 82, "storage": 91, "startup": 74, "services": 100, "integrity": 55, "security": 85, "updates": 68, "network": 100}
IMPROVEMENTS = [
    {"id": "integrity.dism", "area": "integrity", "title": "Repair the Windows image", "reason": "", "impact": "medium", "risk": "safe", "action_id": "integrity.dism"},
    {"id": "security.admins", "area": "security", "title": "Too many administrators", "reason": "3 accounts are local administrators: Anna, Bruno, Carla.", "impact": "medium",
     "risk": "safe", "action_id": None}]
RUNS = [{"action_id": "cleanup.temp", "status": "ok", "started": "2026-12-20T10:00:00", "bytes_freed": 734003200}, {"action_id": "integrity.sfc", "status": "warning", "started": "2026-12-19T09:00:00"}]


def tables():
    """The two tables of words225.js: { technical title: (English, Italian) }."""
    testo = (WEB / "js" / "words225.js").read_text(encoding="utf-8")
    primo, secondo = testo.split("var PAGES = {")
    leggi = lambda t: [tuple(json.loads(x) for x in m) for m in ENTRY.findall(t)]  # noqa: E731
    return leggi(primo), leggi(secondo.split("\n  };")[0])


def phone_console(test):
    """The phone console with a pretend PC, its pairing code and the list of what it was asked to run."""
    cartella = tempfile.TemporaryDirectory()
    test.addCleanup(cartella.cleanup)
    telefoni = phone.for_data_dir(Path(cartella.name))
    telefoni.configure(True, 8767)
    corse = []

    def avvia(ids, motivo=""):
        if not motivo:
            raise phone.ReasonNeeded("Write the reason or ticket number for these changes (Settings › Runs).")
        corse.append((ids, motivo))
        return "ab" * 16

    def pagina(area):
        return phone.clean_page({"area": area, "score": SCORES[area], "created": "2026-12-20T09:30:00", "runs": RUNS,
                                 "recommendations": [m for m in IMPROVEMENTS if m["area"] == area]}) if area in SCORES else None
    server = phone.phone_server(
        telefoni, 0, lambda: {"hostname": "PC-UFFICIO", "version": "2.25.0", "overall": 81, "open_issues": 2, "scores": SCORES, "c_free_gb": 78.5, "c_total_gb": 464.8, "last_scan": "2026-12-20T09:30:00"},
        lambda: IMPROVEMENTS, avvia, lambda job: {"id": job, "active": False, "results": [{"action_id": "x", "status": "ok", "note": ""}]}, pagina,
        lambda: {"job": {"title": "Repair system files (SFC)", "done": 1, "total": 3, "percent": 41.0, "left": 200}, "task": None, "runs": phone.clean_history(RUNS, 25)}, lambda area: None)
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return server, telefoni.new_code(), corse


class Words(unittest.TestCase):
    def test_every_plain_name_belongs_to_a_tool(self):
        nomi, _ = tables()
        titoli = {a.title for a in actions.CATALOG.values()}
        self.assertGreater(len(nomi), 170)
        self.assertEqual([n[0] for n in nomi if n[0] not in titoli], [])

    def test_the_words_of_the_pages_are_still_there(self):
        _, frasi = tables()
        fonti = Path(advisor.__file__).read_text(encoding="utf-8") + (WEB / "js" / "hubs.js").read_text(encoding="utf-8")
        self.assertGreater(len(frasi), 20)
        self.assertEqual([f[0] for f in frasi if f[0] not in fonti], [])

    def test_two_tools_never_share_a_name(self):
        nomi, frasi = tables()
        tecnici = {a.title for a in actions.CATALOG.values()}
        for lingua in (1, 2):
            tutti = [v[lingua] for v in nomi + frasi]
            self.assertEqual(sorted({x for x in tutti if tutti.count(x) > 1}), [])
            self.assertEqual([x for x in tutti if x in tecnici], [])  # nor the technical name of another one

    def test_plain_means_plain(self):
        """No acronym and no command in a simple name; short enough for a button."""
        nomi, _ = tables()
        ammessi = {"SSD", "USB", "PC"}
        for _, inglese, italiano in nomi:
            for nome in (inglese, italiano):
                self.assertLessEqual(len(nome), 70, nome)
                self.assertEqual([p for p in re.findall(r"\b[A-Z0-9]{3,}\b", nome) if p not in ammessi], [], nome)

    def test_the_most_technical_tools_have_one(self):
        nomi = {n[0] for n in tables()[0]}
        gergo = re.compile(r"\b(DISM|SFC|WMI|TRIM|DNS|ARP|TCP|IP|DHCP|SMB|SMBv1|LLMNR|LSA|NLA|VBS|TPM|BITS|VSS|MPO|IFEO|WHEA|SMART|IPv4|IPv6|UPnP|Winsock|WinHTTP|NetBIOS|SysMain|spooler|dirty bit|winget)\b")
        self.assertEqual([a.title for a in actions.CATALOG.values() if gergo.search(a.title) and a.title not in nomi], [])


class Phone(unittest.TestCase):
    def setUp(self):
        self.server, codice, self.runs = phone_console(self)
        self.key = phone.normalize(codice)

    def call(self, method, path, body=None, key=None):
        dati = json.dumps(body).encode() if body is not None else b""
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}", data=dati if body is not None else None, method=method,
                                     headers=dict(sign_phone(key or self.key, method, path, dati), **{"Content-Type": "application/json"}))
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_the_scripts_of_the_page_and_nothing_else(self):
        base = f"http://127.0.0.1:{self.server.server_address[1]}"
        with urllib.request.urlopen(base + "/", timeout=10) as r:
            chiesti = re.findall(r'src="(/[^"]+)"', r.read().decode("utf-8"))
        self.assertEqual(sorted(chiesti), sorted(phone.SCRIPTS))
        for nome in chiesti:
            with urllib.request.urlopen(base + nome, timeout=10) as r:
                self.assertIn("javascript", r.headers["Content-Type"])
        for altro in ("/app.js", "/../agent/phone.py", "/i18n.js/../app.js"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + altro, timeout=10)

    def test_the_new_pages_ask_for_the_signature(self):
        for metodo, percorso, corpo in (("GET", "/phone/v1/area/security", None), ("GET", "/phone/v1/activity", None), ("POST", "/phone/v1/scan", {"area": "storage"})):
            self.assertEqual(self.call(metodo, percorso, corpo, key="WRONGCODEWRONG12")[0], 403, percorso)

    def test_a_page_for_each_area(self):
        for area in actions.AREAS:
            stato, d = self.call("GET", "/phone/v1/area/" + area)
            self.assertEqual((stato, d["area"], d["score"]), (200, area, SCORES[area]))
        self.assertEqual(self.call("GET", "/phone/v1/area/nothing")[0], 404)
        dism = self.call("GET", "/phone/v1/area/integrity")[1]["improvements"][0]
        self.assertEqual(dism["action"], "integrity.dism" if fleet.allowed("safe", actions.CATALOG["integrity.dism"]) else None)

    def test_the_names_of_the_accounts_stay_on_the_pc(self):
        testo = json.dumps(self.call("GET", "/phone/v1/area/security")[1])
        self.assertIn("3 accounts are local administrators.", testo)
        self.assertNotIn("Anna", testo)

    def test_no_address_of_this_pc_in_the_reasons(self):
        motivi = [("network.proxy", "Traffic goes through http://anna:segreta@10.0.0.9:8080. Check it is expected (malware often sets one)."),
                  ("network.hosts", "2 custom entries, e.g. 10.0.0.7 nas.casa.")]
        d = phone.clean_page({"area": "network", "recommendations": [{"id": i, "title": "x", "reason": m} for i, m in motivi]})
        self.assertEqual([m["reason"] for m in d["improvements"]], ["Traffic goes through a proxy. Check it is expected (malware often sets one).", "2 custom entries."])

    def test_scan_and_reason(self):
        self.assertEqual(self.call("POST", "/phone/v1/scan", {"area": "storage"})[0], 202)
        self.assertEqual(self.call("POST", "/phone/v1/scan", {"area": "../x"})[0], 404)
        self.assertEqual(self.call("POST", "/phone/v1/scan", [1])[0], 400)
        stato, d = self.call("POST", "/phone/v1/runs", {"actions": ["network.flush_dns"]})
        self.assertEqual((stato, d["code"]), (409, "reason"))
        self.assertEqual(self.call("POST", "/phone/v1/runs", {"actions": ["network.flush_dns"], "reason": "ticket 12"})[0], 202)
        self.assertEqual(self.runs, [(["network.flush_dns"], "ticket 12")])
        self.assertEqual(self.call("POST", "/phone/v1/runs", {"actions": ["network.reset"], "reason": "ticket 12"})[0], 403)  # not a safe tool


class PhoneOnTheAgent(test_api.ApiTests):
    """What the agent gives to the phone, with its own data."""
    def test_the_rule_of_the_reason(self):
        with mock.patch.object(self.agent.jobs, "start", return_value="x") as avvio, mock.patch.object(self.agent, "admin", True):
            self.assertEqual(self.agent._phone_start(["cleanup.temp"]), "x")
            regole = dict(appsettings.load(self.agent.data_dir), require_reason=True)
            with mock.patch.object(appsettings, "load", return_value=regole), mock.patch.object(self.agent.accounts, "audit") as registro:
                self.assertRaises(phone.ReasonNeeded, self.agent._phone_start, ["cleanup.temp"])
                self.assertEqual(self.agent._phone_start(["cleanup.temp"], "ticket 12"), "x")
                self.assertEqual(registro.call_args.args, ("phone", "run.reason", "cleanup.temp", "ticket 12"))
                self.assertEqual(self.agent._phone_start(["network.open_ports"]), "x")  # a report changes nothing
            self.assertEqual(avvio.call_count, 3)

    def test_another_console_follows_the_rule_of_the_reason_too(self):
        regole = dict(appsettings.load(self.agent.data_dir), require_reason=True)
        with mock.patch.object(self.agent.jobs, "start", return_value="x"), mock.patch.object(self.agent, "admin", True):
            self.assertEqual(self.agent._fleet_start(["cleanup.temp"]), "x")
            with mock.patch.object(appsettings, "load", return_value=regole):
                self.assertRaises(RuntimeError, self.agent._fleet_start, ["cleanup.temp"])
                self.assertEqual(self.agent._fleet_start(["network.open_ports"]), "x")

    def test_a_page_starts_no_scan(self):
        with mock.patch.object(self.agent, "scan") as scansione:
            self.assertEqual(self.agent._phone_page("storage")["score"], None)
            self.assertIsNone(self.agent._phone_page("nothing"))
            self.assertEqual(self.agent._phone_activity()["runs"], [])
            self.assertFalse(scansione.called)
            self.agent._phone_scan("storage")
            for _ in range(50):
                if scansione.called:
                    break
                time.sleep(0.02)
            scansione.assert_called_once_with("storage")

    def test_one_scan_at_a_time(self):
        compito = self.agent.tasks.start("scan", "Scan · Storage", 1)
        self.assertRaises(RuntimeError, self.agent._phone_scan, "storage")
        self.assertEqual(self.agent._phone_activity()["task"]["title"], "Scan · Storage")
        self.agent.tasks.finish(compito, "ok")


# Only the tests written here: the ones of the parent class already run in tests/test_api.py.
for _nome in dir(test_api.ApiTests):
    if _nome.startswith("test_") and _nome not in vars(PhoneOnTheAgent):
        setattr(PhoneOnTheAgent, _nome, None)


def load_tests(loader, standard, pattern):
    insieme = unittest.TestSuite()
    for classe in (Words, Phone, PhoneOnTheAgent):
        insieme.addTests(classe(n) for n in sorted(vars(classe)) if n.startswith("test_") and vars(classe)[n])
    return insieme


if __name__ == "__main__":
    unittest.main()
