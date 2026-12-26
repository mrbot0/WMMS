"""Tests of 2.17: which running programs can be closed, the ten checks of Boost, their API and the live tables."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import ottimizza_pc as op
from tests import test_api
from tests.test_e2e import MODULES
from wmm.agent import actions, boost, process_audit, service_audit

ROOT = Path(__file__).resolve().parent.parent
PF = "C:\\Program Files\\"


def proc(pid, name, path=None, mb=50.0, cpu=0.0, uptime=5000, services=(), critical=False):
    return {"pid": pid, "name": name, "path": PF + "X\\" + name if path is None else path, "memory_mb": mb, "cpu": cpu, "uptime_s": uptime,
            "services": list(services), "critical": critical}


SHELL = proc(10, "explorer.exe", "C:\\Windows\\explorer.exe", uptime=90000)


def analizza(righe, genitori, finestre=(10,), bloccate=(), miei=()):
    a = process_audit.analyze([SHELL] + righe, genitori, set(finestre), set(bloccate), miei)
    return {f["id"]: f for f in a["findings"]}


class ProcessRules(unittest.TestCase):
    def test_only_extras_and_edge_without_a_window_have_a_low_impact(self):
        r = analizza([proc(20, "Widgets.exe", "C:\\Program Files\\WindowsApps\\MicrosoftWindows.Client\\Widgets.exe"),
                      proc(30, "msedge.exe", mb=100), proc(31, "msedge.exe", mb=60, uptime=4000)], {20: 10, 30: 10, 31: 30})
        self.assertEqual({k: (f["impact"], f["selected"]) for k, f in r.items()}, {"extra:widgets.exe": ("low", True), "preload:msedge.exe": ("low", True)})
        self.assertEqual((r["preload:msedge.exe"]["memory_mb"], r["preload:msedge.exe"]["count"], r["preload:msedge.exe"]["roots"]), (160, 2, [30]))

    def test_updaters_helpers_and_the_rest_need_a_confirmation(self):
        righe = [proc(20, "GoogleUpdate.exe"), proc(21, "FooHelper.exe"), proc(22, "RazerCortex.exe"), proc(23, "steam.exe"), proc(24, "Discord.exe"), proc(25, "chrome.exe")]
        r = analizza(righe, {p["pid"]: 10 for p in righe})
        self.assertEqual(sorted(r), ["background:chrome.exe", "background:discord.exe", "helper:foohelper.exe", "launcher:steam.exe", "updater:googleupdate.exe", "vendor:razercortex.exe"])
        self.assertTrue(all(f["impact"] == "high" and not f["selected"] and f["consequence"] for f in r.values()))

    def test_a_window_anywhere_in_the_family_protects_it(self):
        righe = [proc(20, "steam.exe"), proc(21, "game.exe", uptime=100)]
        self.assertEqual(analizza(righe, {20: 10, 21: 20}, finestre=(10, 21)), {})
        self.assertIn("launcher:steam.exe", analizza(righe, {20: 10, 21: 20}))

    def test_a_helper_of_a_running_program_is_left_alone(self):
        righe = [proc(20, "Editor.exe"), proc(21, "EditorHelper.exe", uptime=100)]
        self.assertEqual(analizza(righe, {20: 10, 21: 20}, finestre=(10, 20)), {})

    def test_windows_security_services_and_store_apps_are_never_proposed(self):
        righe = [proc(20, "MBAMTray.exe", PF + "Malwarebytes\\Anti-Malware\\MBAMTray.exe"), proc(21, "FooUpdate.exe", services=["FooSvc"]),
                 proc(22, "SomethingHelper.exe", "C:\\Windows\\System32\\SomethingHelper.exe"), proc(23, "RtkAudAgent.exe", PF + "Realtek\\Audio\\RtkAudAgent.exe"),
                 proc(24, "PhoneHelper.exe", PF + "WindowsApps\\Some.App\\PhoneHelper.exe"), proc(25, "dwm.exe", critical=True), proc(26, "FooHelper.exe", "")]
        self.assertEqual(analizza(righe, {p["pid"]: 10 for p in righe}), {})

    def test_left_behind_console_tools(self):
        vecchio = proc(20, "node.exe", mb=300)
        self.assertIn("orphan:node.exe", analizza([vecchio], {20: 999}))  # its parent is gone
        self.assertEqual(analizza([vecchio], {20: 10}), {})  # started by the user
        self.assertEqual(analizza([dict(vecchio, cpu=5.0)], {20: 999}), {})  # it is working
        self.assertEqual(analizza([dict(vecchio, uptime_s=60)], {20: 999}), {})  # just started
        # Process numbers are reused: a "parent" younger than its child is another program.
        self.assertIn("orphan:node.exe", analizza([vecchio, proc(30, "Editor.exe", uptime=100)], {20: 30, 30: 10}, finestre=(10, 30)))
        # The console of a program is closed with it, it does not protect it.
        r = analizza([proc(40, "cmd.exe", "C:\\Windows\\System32\\cmd.exe"), proc(41, "conhost.exe", critical=True, uptime=4000)], {40: 999, 41: 40})
        self.assertEqual(r["orphan:cmd.exe"]["count"], 2)

    def test_this_console_and_its_family_are_never_proposed(self):
        righe = [proc(20, "cmd.exe"), proc(21, "python.exe", uptime=4000), proc(22, "node.exe", uptime=3000)]
        self.assertTrue(analizza(righe, {20: 999, 21: 20, 22: 21}))
        self.assertEqual(analizza(righe, {20: 999, 21: 20, 22: 21}, miei=[21]), {})

    def test_a_program_that_does_not_respond(self):
        r = analizza([proc(20, "Editor.exe")], {20: 10}, finestre=(10, 20), bloccate=(20,))
        self.assertEqual((r["hung:editor.exe"]["impact"], r["hung:editor.exe"]["consequence"]), ("high", "Unsaved work in this program is lost."))

    def test_without_a_readable_desktop_nothing_is_judged(self):
        a = process_audit.analyze([SHELL, proc(20, "msedge.exe")], {20: 10}, set(), set())
        self.assertEqual((a["readable"], a["findings"]), (False, []))


class Closing(unittest.TestCase):
    def setUp(self):
        self.trovati = list(analizza([proc(20, "msedge.exe", mb=100), proc(30, "GoogleUpdate.exe", mb=20)], {20: 10, 30: 10}).values())
        self.uccisi = []

    def chiudi(self, *args, vivi=(10,)):
        return process_audit.end(self.trovati, *args, kill=lambda pid, albero: self.uccisi.append((pid, albero)) or "", alive=lambda: vivi)

    def test_by_default_only_the_low_impact_ones(self):
        r = self.chiudi()
        self.assertEqual((self.uccisi, r["closed"], r["processes"], r["freed_mb"]), ([(20, True)], ["msedge.exe"], 1, 100))

    def test_high_impact_needs_its_own_confirmation(self):
        with self.assertRaises(process_audit.ConfirmationNeeded):
            self.chiudi(["preload:msedge.exe", "updater:googleupdate.exe"], [])
        self.assertEqual(self.uccisi, [])  # nothing at all, not even the low-impact one
        self.chiudi(["updater:googleupdate.exe"], ["updater:googleupdate.exe"])
        self.assertEqual(self.uccisi, [(30, True)])

    def test_only_what_is_really_gone_counts(self):
        r = self.chiudi(vivi=(10, 20))
        self.assertEqual((r["closed"], r["failed"], r["freed_mb"]), ([], ["msedge.exe"], 0))

    def test_the_action_never_closes_high_impact_programs(self):
        analisi = {"readable": True, "findings": self.trovati}
        with mock.patch.object(process_audit, "collect", return_value=analisi), mock.patch.object(process_audit, "end") as fine:
            self.assertEqual(actions.CATALOG["performance.close_unused"].run(op.Contesto(anteprima=True)).stato, op.Stato.ANTEPRIMA)
            fine.assert_not_called()
            fine.return_value = {"failed": [], "processes": 1, "freed_mb": 100}
            actions.CATALOG["performance.close_unused"].run(op.Contesto(anteprima=False))
        self.assertEqual([f["id"] for f in fine.call_args.args[0]], ["preload:msedge.exe"])


STATO = {"memory_free_gb": 8.0, "memory_total_gb": 16.0, "laptop": False, "disk_free_gb": 200, "disk_free_pct": 40, "startup": ["A"], "startup_optional": [],
         "power_plan": "381b4222-f694-41f0-9685-ff5bb260df2e", "cpu_max_pct": None, "trim_off": 0, "game_dvr": 0, "game_capture": 0, "edge": True,
         "edge_preload": 0, "edge_background": 0, "delivery_policy": None, "delivery_choice": None, "delivery_mode": None, "pagefile": ["?:\\pagefile.sys"]}
NIENTE_P = {"readable": True, "findings": [], "processes": 100, "memory_mb": 4000}
NIENTE_S = {"services": 300, "findings": []}


def voci(processi=NIENTE_P, servizi=NIENTE_S, recuperabili=0, **stato):
    return {v["id"]: v for v in boost.items(dict(STATO, **stato), processi, servizi, recuperabili)}


class BoostChecks(unittest.TestCase):
    def test_ten_checks_and_nothing_to_do_on_a_tidy_pc(self):
        v = voci()
        self.assertEqual(len(v), 10)
        self.assertEqual({x["status"] for x in v.values()}, {"ok"})
        self.assertFalse([x for x in v.values() if x["actions"]])

    def test_each_check_sees_its_problem_and_proposes_a_real_action(self):
        basso, alto = {"impact": "low", "memory_mb": 100}, {"impact": "high", "memory_mb": 50}
        v = voci({"readable": True, "findings": [basso, alto]}, {"services": 300, "findings": [basso, alto, alto]}, 5 * boost.GB, startup_optional=["Chat"],
                 trim_off=1, power_plan=boost.POWER_SAVER, game_dvr=None, edge_preload=None, delivery_choice=3, pagefile=[])
        self.assertEqual({x["status"] for x in v.values()}, {"improve"})
        for voce in v.values():
            self.assertTrue(voce["actions"], voce["id"])
            for azione in voce["actions"]:
                self.assertIn(azione, actions.CATALOG)
        self.assertEqual((v["processes"]["to_confirm"], v["services"]["to_confirm"]), (1, 2))
        self.assertFalse(v["startup"]["selected"])  # it turns off chat and sync too: the user decides

    def test_only_high_impact_findings_never_run_from_boost(self):
        alto = {"impact": "high", "memory_mb": 50}
        v = voci({"readable": True, "findings": [alto]}, {"services": 300, "findings": [alto]})
        self.assertEqual((v["processes"]["actions"], v["services"]["actions"], v["processes"]["to_confirm"]), ([], [], 1))

    def test_what_cannot_be_read_is_unknown(self):
        v = voci(None, None, None, power_plan="", pagefile=None)
        self.assertEqual({k for k, x in v.items() if x["status"] == "unknown"}, {"processes", "services", "space", "power", "pagefile"})

    def test_details_of_single_checks(self):
        self.assertEqual(voci(recuperabili=None, disk_free_pct=6, disk_free_gb=29)["space"]["detail"], "Only 29 GB free (6%).")
        pieno = voci(recuperabili=0, disk_free_pct=6, disk_free_gb=29)["space"]  # nothing to clean: go and see what takes the space
        self.assertEqual((pieno["status"], pieno["actions"], pieno["page"], pieno["detail"]), ("improve", [], "storage", "Only 29 GB free (6%)."))
        self.assertEqual(voci(cpu_max_pct=80)["power"]["detail"], "The power plan stops the processor at 80% of its speed.")
        self.assertEqual(voci(cpu_max_pct=100)["power"]["status"], "ok")
        self.assertFalse(voci(power_plan=boost.POWER_SAVER, laptop=True)["power"]["selected"])  # on battery it may be wanted
        self.assertEqual(voci(pagefile="?:\\pagefile.sys")["pagefile"]["status"], "ok")
        self.assertEqual(voci(pagefile=["C:\\pagefile.sys 1024 1024"])["pagefile"]["status"], "improve")
        self.assertEqual(voci(delivery_policy=3)["uploads"]["actions"], [])  # a company policy: the action could not change it

    def test_the_state_of_this_pc_can_be_read(self):
        stato = boost.read_state()
        self.assertEqual(set(stato), set(STATO))
        self.assertGreater(stato["memory_total_gb"], 0)


class BoostApi(unittest.TestCase):
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request
    admin = True

    def test_analysis_and_closing(self):
        trovati = analizza([proc(20, "msedge.exe", mb=100), proc(30, "GoogleUpdate.exe")], {20: 10, 30: 10})
        analisi = {"readable": True, "findings": list(trovati.values()), "processes": 3, "memory_mb": 200}
        fine = "/api/v1/processes/audit/end"
        with mock.patch.object(self.agent.procs, "processes", return_value={"processes": []}), mock.patch.object(process_audit, "collect", return_value=analisi), \
                mock.patch.object(process_audit, "end", return_value={"closed": ["msedge.exe"], "failed": [], "processes": 1, "freed_mb": 100, "errors": []}) as chiudi:
            self.assertEqual(self.request("GET", "/api/v1/processes/audit")[1]["findings"][0]["id"], "preload:msedge.exe")
            stato, dati, _ = self.request("POST", fine, {"programs": ["updater:googleupdate.exe"]})
            self.assertEqual(stato, 409)
            self.assertIn("GoogleUpdate.exe", dati["error"])
            self.assertEqual(self.request("POST", fine, {"programs": ["x:winlogon.exe"], "confirmed": ["x:winlogon.exe"]})[0], 400)
            self.assertEqual(self.request("POST", fine, {"programs": []})[0], 400)
            chiudi.assert_not_called()
            self.assertEqual(self.request("POST", fine, {"programs": ["preload:msedge.exe"]})[1]["freed_mb"], 100)
            self.assertEqual(self.request("POST", fine, {"programs": ["updater:googleupdate.exe"], "confirmed": ["updater:googleupdate.exe"]})[0], 200)

    def test_boost_is_kept_until_something_changes(self):
        with mock.patch.object(self.agent.procs, "processes", return_value={"processes": []}), mock.patch.object(process_audit, "collect", return_value=NIENTE_P), \
                mock.patch.object(service_audit, "collect", side_effect=subprocess.TimeoutExpired("x", 1)) as servizi, mock.patch.object(boost, "read_state", return_value=dict(STATO)):
            stato, dati, _ = self.request("GET", "/api/v1/boost")
            self.assertEqual((stato, len(dati["items"]), dati["metrics"]["processes"]), (200, 10, 100))
            self.assertEqual(next(v for v in dati["items"] if v["id"] == "services")["status"], "unknown")  # one failed read does not lose the others
            self.request("GET", "/api/v1/boost")
            self.assertEqual(servizi.call_count, 1)
            self.request("GET", "/api/v1/boost?fresh=1")
            self.assertEqual(servizi.call_count, 2)
            self.agent.store.open_run(self.agent.machine_id, "cleanup.temp", "manual")
            self.request("GET", "/api/v1/boost")
            self.assertEqual(servizi.call_count, 3)


TABLE_TEST = r"""
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1200, height: 700 } });
  await p.setContent('<style>.table-wrap{overflow:auto;max-height:200px}</style><div id="t"></div>');
  await p.evaluate(() => { window.UI = { esc: (s) => String(s), icon: () => "", toast: () => {} }; });
  await p.addScriptTag({ path: process.env.TABLE_JS });
  const r = await p.evaluate(async () => {
    const rows = (n) => Array.from({ length: 60 }, (_, i) => ({ name: "p" + i, cpu: (i * 7 + n) % 13 }));
    const el = document.getElementById("t");
    const t = Components.dataTable(el, { rows: rows(0), pageSize: 50, sort: "cpu", desc: true, alwaysFoot: true, columns: [{ key: "name", title: "Name" }, { key: "cpu", title: "CPU" }] });
    const box = el.querySelector(".table-wrap"), search = el.querySelector("input[type=search]");
    box.scrollTop = 300;
    search.focus();
    await new Promise((x) => requestAnimationFrame(x));
    const before = el.querySelector("tbody").textContent;
    t.setRows(rows(5));
    await new Promise((x) => requestAnimationFrame(x));
    return { scroll: el.querySelector(".table-wrap").scrollTop, same: el.querySelector(".table-wrap") === box, focus: document.activeElement === search,
      changed: el.querySelector("tbody").textContent !== before, feet: el.querySelectorAll(".dt-foot").length };
  });
  console.log(JSON.stringify(r));
  await b.close();
})();
"""


@unittest.skipUnless(MODULES, "Node.js with Playwright is not installed")
class LiveTables(unittest.TestCase):
    def test_new_rows_keep_the_scroll_position_and_the_focus(self):
        risultato = subprocess.run(["node", "-e", TABLE_TEST], capture_output=True, text=True, encoding="utf-8", timeout=120,
                                   env=dict(os.environ, NODE_PATH=MODULES, TABLE_JS=str(ROOT / "wmm/web/js/components.js")))
        self.assertTrue(risultato.stdout, risultato.stderr[-800:])
        self.assertEqual(json.loads(risultato.stdout), {"scroll": 300, "same": True, "focus": True, "changed": True, "feet": 1})


if __name__ == "__main__":
    unittest.main()
