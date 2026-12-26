"""Tests for 2.19: the one thing to do now, undo of the changes made by hand, what changed since the last visit, and the
texts of the glossary. The registry test writes one value under HKCU\\Software\\WMM-Test-219 and removes the key."""
import json
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from tests import test_api
from wmm.agent import nextstep, processes, undo

WEB = Path(__file__).resolve().parent.parent / "wmm" / "web"
NOW = datetime(2026, 12, 26, 12, 0)
OK = {"restart": False, "free_gb": 200.0, "total_gb": 500.0}
FRESH = {"system": "2026-12-25T10:00:00", "cleanup": "2026-12-24T10:00:00"}


def ids(**k):
    dati = dict({"live": OK, "sec": {"defender": True, "firewall_off": []}, "scans": FRESH, "recs": []}, **k)
    return [s["id"] for s in nextstep.steps(dati["live"], dati["sec"], dati["scans"], dati["recs"], NOW)]


class NextStep(unittest.TestCase):
    def test_nothing_to_do(self):
        self.assertEqual(ids(), [])

    def test_order_of_importance(self):
        recs = [{"area": "startup", "title": "Many programs", "reason": "x", "impact": "medium", "action_id": "startup.report"},
                {"area": "cleanup", "title": "Clean", "reason": "y", "impact": "high", "action_id": "cleanup.temp"},
                {"area": "security", "title": "Check by hand", "reason": "z", "impact": "high"}]
        fuori = ids(live={"restart": True, "free_gb": 12.0, "total_gb": 500.0}, sec={"defender": False, "firewall_off": ["Public"]},
                    scans={"system": "2026-11-01T10:00:00", "cleanup": None}, recs=recs)
        self.assertEqual(fuori[:5], ["restart", "space", "defender", "firewall", "scan"])
        self.assertEqual(fuori[5:7], ["rec:cleanup.temp", "rec:startup.report"])
        self.assertTrue(fuori[7].startswith("rec:security:"))

    def test_space_by_size_and_by_share(self):
        self.assertEqual(ids(live={"restart": False, "free_gb": 60.0, "total_gb": 120.0}), [])
        self.assertEqual(ids(live={"restart": False, "free_gb": 39.0, "total_gb": 465.0}), ["space"])
        self.assertEqual(ids(live={"restart": False, "free_gb": 14.0, "total_gb": 64.0}), ["space"])
        self.assertEqual(ids(live={"restart": False, "free_gb": None, "total_gb": None}), [])

    def test_a_new_pc_is_not_told_to_scan_again(self):
        self.assertEqual(ids(scans={"system": None, "cleanup": None}), [])
        self.assertEqual(ids(scans={"system": "2026-12-25T10:00:00", "cleanup": None}), ["scan"])

    def test_live_reads_this_pc(self):
        letto = nextstep.live()
        self.assertIsInstance(letto["restart"], bool)
        self.assertGreater(letto["total_gb"], letto["free_gb"])


class Changes(test_api.ApiTests):
    """The API of the other tests, with the routes of 2.19."""

    KEY = "HKCU\\Software\\WMM-Test-219"

    def _registry(self, azione, corpo):
        stato, dati = self.request("POST", "/api/v1/registry/" + azione, corpo)[:2]
        self.assertEqual(stato, 200, dati)
        return dati

    def test_dashboard_has_the_next_step(self):
        with mock.patch.object(nextstep, "live", return_value={"restart": True, "free_gb": 100.0, "total_gb": 200.0}):
            stato, dati = self.request("GET", "/api/v1/dashboard")[:2]
        self.assertEqual(stato, 200)
        self.assertEqual(dati["next"][0]["id"], "restart")
        self.assertEqual(dati["live"]["free_gb"], 100.0)

    def test_a_registry_change_can_be_undone(self):
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\WMM-Test-219") as chiave:
            winreg.SetValueEx(chiave, "Prova", 0, winreg.REG_DWORD, 1)
        try:
            esito = self._registry("set", {"path": self.KEY, "name": "Prova", "type": "REG_DWORD", "data": "5"})
            self.assertEqual(esito["undo_count"], 1)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\WMM-Test-219") as chiave:
                self.assertEqual(winreg.QueryValueEx(chiave, "Prova")[0], 5)
            stato, dati = self.request("POST", f"/api/v1/history/runs/{esito['run_id']}/undo", {})[:2]
            self.assertEqual((stato, dati["restored"], dati["errors"]), (200, 1, []))
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\WMM-Test-219") as chiave:
                self.assertEqual(winreg.QueryValueEx(chiave, "Prova")[0], 1)
            uguale = self._registry("set", {"path": self.KEY, "name": "Prova", "type": "REG_DWORD", "data": "1"})
            self.assertEqual(uguale["undo_count"], 0)  # the same value: nothing to undo
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, "Software\\WMM-Test-219")

    def test_changes_since_the_last_visit(self):
        macchina = self.agent.machine_id
        for azione, stato_fine, liberi in (("cleanup.temp", "ok", 5_000_000), ("network.flush_dns", "error", 0)):
            numero = self.agent.store.open_run(macchina, azione, "schedule")
            self.agent.store.close_run(numero, stato_fine, "note", liberi, "")
        ieri = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
        oggi = datetime.now().date().isoformat()
        programmi = [{"name": "New one", "installed": oggi}, {"name": "Old one", "installed": "2020-01-01"}, {"name": "No date"}]
        with mock.patch("wmm.server.routes212.apps.read_installed", return_value=programmi):
            stato, dati = self.request("GET", "/api/v1/plus/changes?since=" + ieri)[:2]
        self.assertEqual(stato, 200)
        self.assertEqual((dati["runs"], dati["scheduled"], dati["freed"]), (2, 2, 5_000_000))
        self.assertEqual([f["action_id"] for f in dati["failed"]], ["network.flush_dns"])
        self.assertEqual(dati["programs"], ["New one"])
        self.assertEqual(self.request("GET", "/api/v1/plus/changes?since=yesterday")[0], 400)
        self.assertNotIn("runs_", self.request("GET", "/api/v1/plus/changes")[1])


    def test_undo_needs_the_permission_of_the_change(self):
        """With accounts on, "undo" alone does not give back what a role may not do: registry, services, tools."""
        admin = {"X-WMM-Session": self.request("POST", "/api/v1/auth/setup", {"username": "admin", "password": "Adm1n!Undo2026"})[1]["token"]}
        conti, macchina, voce = self.agent.accounts, self.agent.machine_id, [{"root": undo.HKCU, "key": "Software\\WMM-Test-219", "name": "x", "existed": False}]
        ruolo = conti.create_role({"name": "Undo only", "permissions": ["view.dashboard", "history.undo"]})
        conti.create_user({"username": "luca", "role_id": ruolo["id"], "password": "H3lpdesk!Undo2026"})
        luca = {"X-WMM-Session": self.request("POST", "/api/v1/auth/login", {"username": "luca", "password": "H3lpdesk!Undo2026"})[1]["token"]}
        with mock.patch.object(undo, "restore", return_value=(1, [])) as rimetti:
            for azione in ("integrity.registry", "services.audit", "performance.free_memory", "something.new"):
                numero = self.agent.store.open_run(macchina, azione, "manual")
                self.agent.store.close_run(numero, "ok", "", 0, "", undo=voce)
                self.assertEqual(self.request("POST", f"/api/v1/history/runs/{numero}/undo", {}, headers=luca)[0], 403, azione)
            rimetti.assert_not_called()
            self.assertEqual(self.request("POST", f"/api/v1/history/runs/{numero}/undo", {}, headers=admin)[0], 200)
        # ...and the news on the dashboard say nothing of the pages this role cannot open.
        errore = self.agent.store.open_run(macchina, "network.flush_dns", "schedule")
        self.agent.store.close_run(errore, "error", "secret note", 0, "")
        with mock.patch("wmm.server.routes212.apps.read_installed", return_value=[{"name": "New one", "installed": "2099-01-01"}]):
            for dopo in ("?since=2020-01-01", ""):
                visto = self.request("GET", "/api/v1/plus/changes" + dopo, headers=luca)[1]
                self.assertEqual((visto["runs"], visto["failed"], visto.get("programs", [])), (0, [], []))
            self.assertEqual(self.request("GET", "/api/v1/plus/changes?since=2020-01-01", headers=admin)[1]["programs"], ["New one"])


# Only the tests written here: the ones inherited from ApiTests already run in tests/test_api.py.
for _nome in [n for n in dir(test_api.ApiTests) if n.startswith("test_") and n not in Changes.__dict__]:
    setattr(Changes, _nome, None)


class Journal(unittest.TestCase):
    def test_services_are_recorded_before_the_change(self):
        letti = iter(["2", "2", "4", "2"])
        with mock.patch.object(undo, "read_service", side_effect=lambda i: next(letti)), \
                mock.patch.dict(undo.OTHER_READERS, {"service": lambda i: next(letti)}):
            giornale = undo.begin()
            try:
                undo.before_services(["Foo", "Bar"])
            finally:
                undo.end()
            cambiati = undo.finished(giornale)
        self.assertEqual([(v["name"], v["value"], v["after_value"]) for v in cambiati], [("Foo", "2", "4")])
        undo.before_services(["Foo"])  # without a journal nothing is read

    def test_a_failed_reading_only_means_no_undo(self):
        giornale = mock.Mock()
        giornale.with_current.side_effect = OSError("no")
        self.assertEqual(undo.finished(giornale), [])

    def test_priority_before_the_change(self):
        with mock.patch.object(processes, "_powershell", return_value=mock.Mock(stdout=b"AboveNormal\r\n")):
            self.assertEqual(processes.priority_name(10), "above_normal")
        with mock.patch.object(processes, "_powershell", return_value=mock.Mock(stdout=b"RealTime\r\n")):
            self.assertEqual(processes.priority_name(10), "")


class Pages(unittest.TestCase):
    def test_dates_follow_the_language_of_the_console(self):
        colpevoli = [f"{f.name}: {m}" for f in (WEB / "js").rglob("*.js") for m in
                     re.findall(r"\.toLocale(?:Date|Time)?String\((?:undefined|\[\])?[,)]", f.read_text(encoding="utf-8"))]
        self.assertEqual(colpevoli, [])

    def test_glossary_has_both_languages(self):
        testo = (WEB / "js" / "clarity.js").read_text(encoding="utf-8")
        blocco = testo.split("var TERMS = [", 1)[1].split("\n  ];", 1)[0]
        voci = re.findall(r'^\s+\[\[("[^\]]+")\], ("(?:[^"\\]|\\.)+"), ("(?:[^"\\]|\\.)+")\],?$', blocco, re.M)
        self.assertGreaterEqual(len(voci), 40)
        self.assertEqual(len(voci), len([r for r in blocco.splitlines() if r.strip().startswith("[[")]))
        parole = [p for v in voci for p in re.findall(r'"([^"]+)"', v[0])]
        self.assertEqual(len(parole), len(set(parole)))
        self.assertTrue(all(v[1] != v[2] for v in voci))

    def test_the_news_of_this_version_are_in_italian(self):
        from wmm.changelog import CHANGELOG
        italiano = json.loads((WEB / "js" / "i18n_pages.js").read_text(encoding="utf-8").split("window.I18N_PAGES = ", 1)[1].strip().rstrip(";"))
        voce = CHANGELOG[0]
        self.assertEqual([t for t in [voce["title"], *voce["highlights"], *voce["changes"]] if t not in italiano], [])

    def test_new_files_are_in_the_page(self):
        pagina = (WEB / "index.html").read_text(encoding="utf-8")
        for file in ("/static/js/clarity.js", "/static/css/v219.css"):
            self.assertIn(file, pagina)
        self.assertLess(pagina.index("js/components.js"), pagina.index("js/clarity.js"))


if __name__ == "__main__":
    unittest.main()
