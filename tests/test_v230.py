"""Tests for 2.30: the agents that act alone on what can be put back exactly, the orchestrator that reads in parallel and looks again after
acting, the register with its undo, the recommended models downloaded from the page."""
import base64
import json
import re
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import wmm  # noqa: F401  (puts the suite folder on the path)
from tests import test_api, test_v227
from tests.test_v227 import ALONE, CLEAR, GB, MB, entry, fake_run, proposal
from wmm.agent import actions, appsettings, core, doh, exact, tools, undo, verify
from wmm.agent.agents import AGENTS, coordinator, gains, models, observe, playbook, pool, register, roster, rounds, state, supervisor
from wmm.agent.jobs import JobContext
from wmm.server import api, permissions

ROOT = Path(__file__).resolve().parent.parent
NOW = test_v227.NOW


class FakeWindows:
    """The settings of exact.py on a Windows that is not there: PS answers the scripts, and remembers what they write."""

    def __init__(self, **altro):
        self.preferences = {"PUAProtection": 0, "EnableNetworkProtection": 0, "EnableControlledFolderAccess": 0}
        self.profiles = {"Domain": "True", "Private": "False", "Public": "NotConfigured"}
        self.tcp, self.deaf, self.scripts = "Disabled", False, []
        self.__dict__.update(altro)

    def __call__(self, script):
        self.scripts.append(script)
        if m := re.search(r"Set-MpPreference -(\w+) (\w+)", script):
            if not self.deaf:
                self.preferences[m[1]] = {v: k for k, v in exact.PREFERENCES[m[1]].items()}[m[2]]
            return ""
        if m := re.search(r"Set-NetFirewallProfile -Name (\w+) -Enabled (\w+)", script):
            self.profiles[m[1]] = m[2]
            return ""
        if m := re.search(r"autotuninglevel=(\w+)", script):
            self.tcp = next(n for n in exact.TUNING if n.lower() == m[1])
            return ""
        if m := re.search(r"Get-MpPreference.*\$m\.(\w+)", script, re.S):
            return str(self.preferences[m[1]])
        if "Get-NetFirewallProfile" in script:
            return "\n".join(f"{k}={v}" for k, v in self.profiles.items())
        if "Get-NetTCPSetting" in script:
            return self.tcp
        if "Get-NetAdapter" in script:
            return "{B0020000-0000-0000-0000-000000000001}"
        raise AssertionError(script)


class ExactUndo(unittest.TestCase):
    """What the agents change alone is put back as it was, and looked at again to be sure."""

    def setUp(self):
        self.pc = FakeWindows()
        p = mock.patch.object(exact, "PS", self.pc)
        p.start()
        self.addCleanup(p.stop)

    def journal(self, action_id, change):
        giornale = undo.Journal()
        undo.declare(action_id, giornale)
        change()
        return undo.changed(giornale.with_current())

    def test_defender(self):
        for azione, nome in (("security.pua_protection", "PUAProtection"), ("security.network_protection", "EnableNetworkProtection"), ("security.ransomware_audit", "EnableControlledFolderAccess")):
            with self.subTest(azione):
                voci = self.journal(azione, lambda nome=nome: self.pc.preferences.update({nome: 1}))
                self.assertEqual([(v["kind"], v["name"], v["value"], v["after_value"]) for v in voci], [("defender", nome, 0, 1)])
                self.assertEqual((undo.restore(voci), undo.left(voci), self.pc.preferences[nome]), ((1, []), [], 0))
                self.assertIn("Defender", undo.describe(voci[0]))

    def test_firewall_profiles_one_by_one(self):
        voci = self.journal("security.firewall_on", lambda: self.pc.profiles.update(Private="True", Public="True"))
        self.assertEqual({v["name"]: v["value"] for v in voci}, {"Private": "False", "Public": "NotConfigured"})
        undo.restore(voci)
        self.assertEqual((self.pc.profiles, undo.left(voci)), ({"Domain": "True", "Private": "False", "Public": "NotConfigured"}, []))

    def test_tcp(self):
        voci = self.journal("network.autotuning_normal", lambda: setattr(self.pc, "tcp", "Normal"))
        undo.restore(voci)
        self.assertEqual((self.pc.tcp, undo.left(voci)), ("Disabled", []))

    def test_dns_of_every_adapter(self):
        ora = {False: {"servers": ["10.0.0.2"], "doh": {}}, True: {"servers": [], "doh": {}}}

        def scrive(guid, v6, voluto):
            ora[v6] = voluto
        with mock.patch.object(doh, "READ", lambda guid, v6: dict(ora[v6])), mock.patch.object(doh, "WRITE", scrive):
            voci = self.journal("network.dns_auto", lambda: ora.update({False: {"servers": [], "doh": {}}}))
            self.assertEqual([(v["kind"], v["v6"], v["value"]["servers"]) for v in voci], [("dns", False, ["10.0.0.2"])])
            undo.restore(voci)
            self.assertEqual((ora[False]["servers"], undo.left(voci)), (["10.0.0.2"], []))

    def test_an_undo_that_did_not_work_is_not_called_done(self):
        """Tamper protection of Defender refuses in silence: the value read again tells the truth."""
        voci = self.journal("security.pua_protection", lambda: self.pc.preferences.update(PUAProtection=1))
        self.pc.deaf = True
        undo.restore(voci)
        self.assertEqual(len(undo.left(voci)), 1)

    def test_registry_values_are_read_again_too(self):
        voce = {"root": undo.HKCU, "key": "k", "name": "n", "existed": True, "type": 4, "value": 1, "after_existed": True, "after_type": 4, "after_value": 0}
        assente = dict(voce, existed=False)
        self.assertEqual(undo.left([voce], lambda *a: (1, 4)), [])
        self.assertEqual(len(undo.left([voce], lambda *a: (0, 4))), 1)
        self.assertEqual(len(undo.left([voce], lambda *a: None)), 1)
        self.assertEqual((undo.left([assente], lambda *a: None), len(undo.left([assente], lambda *a: (0, 4)))), ([], 1))

    def test_nothing_strange_reaches_a_command(self):
        for voce in ({"kind": "defender", "name": "PUAProtection; calc", "value": 1}, {"kind": "defender", "name": "PUAProtection", "value": "1; calc"}, {"kind": "defender", "name": "PUAProtection", "value": 99},
                     {"kind": "firewall_profile", "name": "Public; calc", "value": "True"}, {"kind": "firewall_profile", "name": "Public", "value": "calc"}, {"kind": "autotuning", "value": "normal; calc"}):
            fatti, errori = undo.restore([voce])
            self.assertEqual((fatti, len(errori)), (0, 1), voce)
        self.assertEqual(self.pc.scripts, [])

    def test_ready_only_when_the_way_back_can_be_read(self):
        self.assertTrue(exact.ready("security.pua_protection"))
        self.assertTrue(exact.ready("performance.game_mode_on"))  # its helper writes in the journal by itself
        with mock.patch.object(exact, "PS", side_effect=OSError):
            self.assertFalse(exact.ready("security.pua_protection"))
        with mock.patch.object(exact, "PS", return_value=""):
            for azione in exact.DECLARERS:
                self.assertFalse(exact.ready(azione), azione)

    def test_every_setting_leaves_its_way_back(self):
        """Each one really runs, on a registry and a PowerShell that are not real: what it writes is in the journal."""
        with mock.patch.object(doh, "READ", lambda guid, v6: {"servers": ["10.0.0.2"], "doh": {}}), mock.patch.object(undo, "RUN", return_value="GUID: 381b4222-f694-41f0-9685-ff5bb260df2e"), \
                mock.patch.object(undo, "read_value", return_value=None), mock.patch("winreg.CreateKeyEx"), mock.patch("winreg.SetValueEx"), mock.patch("winreg.OpenKey"), mock.patch("winreg.DeleteValue"), \
                mock.patch.object(JobContext, "comando", return_value=wmm_ok()), mock.patch.object(JobContext, "powershell", return_value=""):
            for azione in sorted(supervisor.PUT_BACK):
                with self.subTest(azione):
                    giornale = undo.begin()
                    try:
                        undo.declare(azione, giornale)
                        actions.CATALOG[azione].run(JobContext(lambda t: None, False))
                    finally:
                        undo.end()
                    self.assertTrue(giornale.entries)


def wmm_ok():
    import ottimizza_pc as op
    return op.Esito(op.Stato.OK, "")


class Checks(unittest.TestCase):
    def test_registry_checks_do_not_start_powershell(self):
        """Half of the checks are one value of the registry: read directly, in a thousandth of a second."""
        diretti = [a for a, c in verify.CHECKS.items() if c.value]
        self.assertGreater(len(diretti), 15)
        with mock.patch.object(verify, "run_script", side_effect=AssertionError):
            for a in diretti:
                self.assertIsInstance(verify.read(verify.CHECKS[a]), str)

    def test_they_say_what_powershell_says(self):
        stesso = [a for a, c in verify.CHECKS.items() if c.value][:6]
        script = "; ".join(f"$({verify.CHECKS[a].script})" for a in stesso)
        import subprocess
        from wmm.agent.tools import powershell_command
        fuori = subprocess.run(powershell_command(script), capture_output=True, text=True, timeout=60).stdout.split()
        self.assertEqual([verify.read(verify.CHECKS[a]) for a in stesso], fuori)

    def test_the_same_question_is_asked_once(self):
        chieste = []
        ids = ["network.flush_dns", "network.ncsi_reset", "network.dns_auto", "services.restart_wu", "updates.bits_reset"]
        esito = observe.read_checks(ids, reader=lambda c: chieste.append(c.script) or "0 stuck transfers")
        self.assertEqual((len(chieste), set(esito)), (2, set(ids)))

    def test_the_last_optimization_of_the_disk(self):
        ok = verify.CHECKS["integrity.trim"].ok
        ieri, vecchia = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"), (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
        self.assertEqual([ok(v) for v in (f"optimized {ieri}", f"optimized {vecchia}", "never", "refused: the drive must be checked", "optimized soon")], [True, False, False, False, False])


class Levels(unittest.TestCase):
    def fine(self, **altro):
        return supervisor.Situation(**dict({"mode": "reversible", "admin": True, "conditions": dict(CLEAR)}, **altro))

    def test_what_the_new_level_adds(self):
        """Whatever a playbook says: the two lists written by hand, and nothing else of the catalog."""
        prima = {a for a in actions.CATALOG if not supervisor.refusals(entry(a), self.fine(mode="safe"))}
        dopo = {a for a in actions.CATALOG if not supervisor.refusals(entry(a), self.fine())}
        self.assertEqual(dopo - prima, supervisor.PUT_BACK | supervisor.MADE_AGAIN)
        self.assertEqual({a for x in AGENTS for a in supervisor.alone(x, "reversible")}, ALONE | supervisor.PUT_BACK | supervisor.MADE_AGAIN)

    def test_the_two_lists_hold_nothing_dangerous(self):
        for a in supervisor.PUT_BACK | supervisor.MADE_AGAIN:
            voce, c = playbook.load(playbook.owner(a)).entries[a], actions.CATALOG[a]
            self.assertIn(c.risk, ("safe", "moderate"), a)
            self.assertNotIn(c.area, supervisor.ALWAYS_ASK_AREAS)
            self.assertIn(voce.impact, supervisor.ALONE_IMPACTS)
            self.assertLessEqual(c.minutes, 1, a)
        self.assertFalse((supervisor.PUT_BACK | supervisor.MADE_AGAIN) & (supervisor.OUTSIDE | supervisor.NOTHING_TO_UNDO))
        self.assertLessEqual(supervisor.MADE_AGAIN, verify.SPACE_FIXES)

    def test_updates_services_and_what_leaves_the_pc_always_ask(self):
        for a, c in actions.CATALOG.items():
            if c.area in supervisor.ALWAYS_ASK_AREAS or c.risk == "high" or a in supervisor.OUTSIDE:
                self.assertTrue(supervisor.by_nature(a, "reversible"), a)
        self.assertIn("outside", supervisor.by_nature("network.dns_cloudflare", "reversible"))

    def test_the_level_and_the_rules_around_it(self):
        voce = playbook.load("antivirus").entries["security.pua_protection"]
        self.assertEqual(supervisor.refusals(voce, self.fine()), [])
        for caso, motivo in (({"mode": "safe"}, "level"), ({"admin": False}, "not_admin"), ({"ask": {voce.action_id}}, "asked"), ({"approval_levels": [actions.CATALOG[voce.action_id].risk]}, "approval"), ({"reason": True}, "reason"),
                             ({"conditions": dict(CLEAR, company=True)}, "company"), ({"conditions": dict(CLEAR, company=None)}, "company")):
            self.assertEqual(supervisor.refusals(voce, self.fine(**caso)), [motivo], caso)
        self.assertTrue({"level", "outside", "reason", "no_way_back", "no_restore_point"} <= set(supervisor.REASONS))

    def test_the_choice_is_remembered_and_the_old_one_does_not_grow(self):
        with tempfile.TemporaryDirectory() as t:
            state.set_mode(Path(t), "cleanup", "reversible")
            state.set_mode(Path(t), "speed", "safe")
            modi = state.load(Path(t))["modes"]
        self.assertEqual((modi["cleanup"], modi["speed"]), ("reversible", "safe"))


class Choices(unittest.TestCase):
    """dati/agents.json is read by the page, by a round and by the background agent while somebody writes it."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        state.set_mode(self.dir, "space", "safe")

    def test_a_file_that_somebody_is_reading(self):
        aperto = open(self.dir / state.FILE, encoding="utf-8")  # Windows refuses to replace it meanwhile
        threading.Timer(0.4, aperto.close).start()
        state.set_mode(self.dir, "disks", "propose")
        self.assertEqual([state.load(self.dir)["modes"][a] for a in ("space", "disks")], ["safe", "propose"])
        self.assertEqual([f.name for f in self.dir.iterdir()], [state.FILE])

    def test_a_file_that_cannot_be_read_is_not_an_empty_one(self):
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("in use")), mock.patch.object(state, "PATIENCE", 0.2):
            with self.assertRaises(OSError):
                state.set_mode(self.dir, "disks", "propose")
            self.assertEqual(state.load(self.dir)["modes"]["space"], "off")  # to look, nothing is allowed until it can be read
        self.assertEqual(state.load(self.dir)["modes"]["space"], "safe")


class NeverLower(unittest.TestCase):
    """A protection that is already stricter than what a fix writes is left as it is, whoever starts it."""

    def test_the_checks_call_it_fine(self):
        for azione, severi, deboli in (("security.ransomware_audit", ("1", "2", "3"), ("0", "4")), ("security.smartscreen_on", ("Warn", "RequireAdmin", "Block"), ("Off", "absent")),
                                       ("security.reduce_telemetry", ("0", "1"), ("2", "3", "absent"))):
            ok = verify.CHECKS[azione].ok
            self.assertEqual(([ok(v) for v in severi], [ok(v) for v in deboli]), ([True] * len(severi), [False] * len(deboli)), azione)

    def test_the_fixes_leave_it(self):
        for azione, prima, scritti in (("security.smartscreen_on", ("RequireAdmin", 1), 0), ("security.smartscreen_on", ("Off", 1), 1), ("security.smartscreen_on", None, 1),
                                       ("security.reduce_telemetry", (0, 4), 0), ("security.reduce_telemetry", (3, 4), 1), ("security.reduce_telemetry", None, 1)):
            with mock.patch.object(undo, "read_value", return_value=prima), mock.patch.object(tools, "write_string") as testo, mock.patch.object(tools, "write_dword") as numero:
                esito = actions.CATALOG[azione].run(mock.Mock(anteprima=False, modifica=lambda d: True))
            self.assertEqual((testo.call_count + numero.call_count, esito.stato.name), (scritti, "OK"), (azione, prima))

    def test_controlled_folder_access_is_read_first(self):
        ctx = mock.Mock(anteprima=False)
        actions.CATALOG["security.ransomware_audit"].run(ctx)
        script = base64.b64decode(ctx.comando.call_args.args[0][-1]).decode("utf-16-le")
        self.assertLess(script.index("-in 1, 3"), script.index("Set-MpPreference"))


class Privilege(unittest.TestCase):
    """2.30.1: "Free standby memory" had never worked, for anybody: the quick maintenance of noon ended with an error every day."""

    def test_windows_gives_what_the_program_has(self):
        self.assertTrue(tools._enable_privilege("SeChangeNotifyPrivilege"))  # every program has it
        self.assertFalse(tools._enable_privilege("SeCreateTokenPrivilege"))  # nobody has it, not even an administrator
        self.assertFalse(tools._enable_privilege("SeDoesNotExistPrivilege"))

    @unittest.skipUnless(core.is_admin(), "only an administrator has this privilege")
    def test_an_administrator_may_empty_the_memory(self):
        self.assertTrue(tools._enable_privilege("SeProfileSingleProcessPrivilege"))

    def test_the_step_says_what_happened(self):
        ctx = mock.Mock(modifica=lambda d: True)
        for permesso, risposta, stato in ((True, 0, "OK"), (True, -1073741727, "ERRORE"), (False, 0, "ERRORE")):
            with mock.patch.object(tools, "_enable_privilege", return_value=permesso), mock.patch.object(tools, "_purge_standby", return_value=risposta) as svuota:
                esito = tools.free_standby_memory(ctx)
            self.assertEqual((esito.stato.name, svuota.call_count), (stato, int(permesso)))


class Gains(unittest.TestCase):
    def corsa(self, verdetto=None, byte=0, status="ok", undone=None, action_id="a"):
        return {"action_id": action_id, "status": status, "verify": {"verdict": verdetto} if verdetto else None, "bytes_freed": byte, "undone": undone}

    def test_only_what_was_measured(self):
        corse = [self.corsa("freed", 5 * MB), self.corsa("fixed", 9 * MB), self.corsa("applied"), self.corsa("already_ok"), self.corsa("nothing_freed", 0), self.corsa("freed", GB, undone="x"), self.corsa(status="error"), self.corsa()]
        self.assertEqual(gains.summary(corse), {"fixed": 1, "freed": 1, "improved": 1, "nothing": 3, "taken_back": 1, "failed": 1, "actions": 8, "bytes": 5 * MB})

    def test_what_brings_nothing_rests_longer(self):
        vuota, buona = self.corsa("nothing_freed"), self.corsa("freed", MB)
        self.assertEqual([gains.rest(x) for x in ([vuota], [vuota] * 2, [vuota] * 9, [vuota, vuota, buona, vuota], [buona, vuota, vuota])], [{}, {"a": 2}, {"a": 4}, {"a": 2}, {}])

    def test_the_plan_begins_with_what_helps_most(self):
        tre, porta = [proposal("storage.thumbnails"), proposal("storage.wer"), proposal("cleanup.temp")], {"storage.wer": 5.0, "cleanup.temp": 9.0}
        tenute, _ = coordinator.arrange(tre, {}, NOW, gain=lambda a: porta.get(a, 0.0))
        self.assertEqual([p.action_id for p in tenute], ["cleanup.temp", "storage.wer", "storage.thumbnails"])

    def test_a_round_does_not_contradict_itself(self):
        _, fuori = coordinator.arrange([proposal("network.dns_cloudflare")], {}, NOW, done=["network.dns_auto"])
        self.assertEqual([(p.action_id, x, y) for p, x, y in fuori], [("network.dns_cloudflare", "contrary", "network.dns_auto")])


class Orchestra(test_v227.Rounds):
    """Whole rounds with the new orchestrator, at the new level."""

    def setUp(self):
        super().setUp()
        self.checks, self.asked = {}, []
        observe.read_checks.side_effect = self.answer  # already replaced by Rounds
        p = mock.patch.object(exact, "ready", return_value=True)
        self.ready = p.start()
        self.addCleanup(p.stop)

    def answer(self, ids):
        chieste = list(ids)
        self.asked.append(chieste)
        return {a: self.checks[a] for a in chieste if a in self.checks}

    def run_sync(self, ids, origin, confirmed):
        self.assertEqual(confirmed, any(actions.CATALOG[a].risk != "safe" for a in ids))
        self.ran += ids
        return fake_run(self.jobs, ids, origin, self.results)

    def test_caches_too(self):
        self.on(cleanup="reversible")
        self.rounds.look("manual")
        self.assertEqual((sorted(self.ran), self.states()), (["storage.browser_cache", "storage.wer"], {"storage.wer": "done", "storage.browser_cache": "done"}))

    def names_not_found(self):
        self.dirty["network"] = {"adapters": [{"status": "Up"}], "dns_ok": False, "targets": [{"name": "Cloudflare", "sent": 4, "lost": 0}]}
        self.on(internet="reversible")

    def test_the_next_step_does_not_wait_for_tomorrow(self):
        """The names are not found: the cache is emptied, the network is read again, and the servers go back to automatic in the same round."""
        self.names_not_found()
        self.results = {"network.flush_dns": {"verdict": "not_fixed"}, "network.dns_auto": {"verdict": "fixed", "undo": [{"kind": "dns"}]}}
        esito = self.rounds.look("manual")
        self.assertEqual((self.ran, self.scanned[:2]), (["network.flush_dns", "network.dns_auto"], ["network", "network"]))
        self.assertGreater(esito["looks"], 1)

    def test_a_change_that_did_not_help_goes_back(self):
        self.names_not_found()
        self.results = {"network.flush_dns": {"verdict": "not_fixed"}, "network.dns_auto": {"verdict": "not_fixed", "undo": [{"kind": "dns", "guid": "x", "v6": False}]}}
        with mock.patch.object(undo, "restore", return_value=(1, [])) as rimesso, mock.patch.object(undo, "left", return_value=[]):
            esito = self.rounds.look("manual")
        rimesso.assert_called_once()
        self.assertEqual([(d["action_id"], d["undone"]) for d in esito["done"]], [("network.flush_dns", False), ("network.dns_auto", True)])
        self.assertEqual(state.load(self.dir)["worse"], [])  # it did no harm: it only did not help
        voce = self.rounds.register()["actions"][0]
        self.assertEqual((voce["action_id"], voce["gain"], voce["taken"]), ("network.dns_auto", "taken_back", "agent"))
        self.assertIn("network.dns_auto", self.rounds.silent(self.rounds._runs(), datetime.now()))

    def test_what_is_fine_right_now_is_not_changed_alone(self):
        self.names_not_found()
        self.checks = {"network.dns_auto": True}  # meanwhile the names are found again: the DNS of the person stays
        self.rounds.look("manual")
        self.assertEqual(self.ran, ["network.flush_dns"])
        self.assertEqual([p["held"] for p in self.rounds.view()["waiting"] if p["action_id"] == "network.dns_auto"], [["not_wrong"]])

    def test_no_way_back_no_change(self):
        self.ready.return_value = False
        self.on(cleanup="reversible")
        self.rounds.look("manual")
        self.assertEqual((self.ran, {p["held"][0] for p in self.rounds.view()["waiting"]}), ([], {"no_way_back"}))

    def test_without_a_restore_point_nothing_changes_and_nothing_is_called_done(self):
        self.on(cleanup="reversible")
        self.results = {"storage.browser_cache": {"status": "skipped", "verdict": "unknown"}}
        esito = self.rounds.look("manual")
        self.assertEqual([d["action_id"] for d in esito["done"]], ["storage.wer"])
        p = next(p for p in self.rounds.view()["waiting"] if p["action_id"] == "storage.browser_cache")
        self.assertEqual((p["held"], p["decided_by"]), (["no_restore_point"], ""))

    def test_the_rule_of_the_written_reason(self):
        appsettings.save(self.dir, {"require_reason": True})
        self.on(cleanup="reversible")
        self.rounds.look("manual")
        self.assertEqual((self.ran, {tuple(p["held"]) for p in self.rounds.view()["waiting"]}), ([], {("reason",)}))

    def test_areas_are_read_together(self):
        """Three areas that wait for each other: read one after the other they would never end."""
        insieme, vero = threading.Barrier(3, timeout=10), self.scan

        def legge(area):
            insieme.wait()
            return vero(area)
        self.rounds.scan = legge
        self.on(internet="propose", antivirus="propose", cleanup="propose")
        with mock.patch.object(rounds, "LONGEST_FIRST", ("network", "security", "storage")):
            esito = self.rounds.look("manual")
        self.assertEqual((esito["unread"], sorted(self.scanned)), ({}, ["network", "security", "storage"]))

    def test_every_area_of_the_team_is_read(self):
        from wmm.agent.agents.roster import TEAM
        self.assertEqual(set(rounds.LONGEST_FIRST), {a for m in TEAM.values() for a in m.areas})

    def test_all_the_checks_at_once(self):
        self.dirty["integrity"] = {}
        self.on(internet="propose", antivirus="propose", disks="propose")
        self.rounds.look("manual")
        self.assertEqual(len(self.asked), 1)
        self.assertTrue({"network.autotuning_normal", "integrity.trim", "security.network_protection"} <= set(self.asked[0]))

    def test_the_slow_search_of_updates_does_not_hold_back_the_others(self):
        libera, vero = threading.Event(), self.scan
        self.dirty.update(updates={}, startup={})

        def lenta(area):
            if area == "updates":
                self.assertTrue(libera.wait(10))
            return vero(area)

        def corre(ids, origin, confirmed):
            libera.set()  # the action of another agent runs while the search goes on
            return self.run_sync(ids, origin, confirmed)
        self.rounds.scan = lenta
        self.jobs.run_sync.side_effect = corre
        self.on(cleanup="safe", apps="propose")
        esito = self.rounds.look("manual")
        self.assertEqual((self.ran, esito["unread"]), (["storage.wer"], {}))

    def test_a_search_of_a_few_hours_ago_is_still_good(self):
        self.dirty.update(updates={}, startup={})
        self.on(apps="propose")
        self.rounds.look("daily")
        self.scanned.clear()
        self.assertEqual((self.rounds.look("daily")["reused"], self.scanned), (["updates"], ["startup"]))
        self.broken = {"updates": ["Windows Update: timed out"]}
        self.scan("updates")
        self.scanned.clear()
        self.broken = {}
        self.assertEqual((self.rounds.look("daily")["reused"], sorted(self.scanned)), ([], ["startup", "updates"]))  # the last one had failed

    def test_the_limits_are_of_the_whole_round(self):
        self.names_not_found()
        self.results = {"network.flush_dns": {"verdict": "not_fixed"}}
        with mock.patch.object(coordinator, "MAX_ACTIONS", 1):
            self.rounds.look("manual")
        self.assertEqual((self.ran, self.states()["network.dns_auto"]), (["network.flush_dns"], "postponed"))

    def test_only_who_was_put_off_tries_again(self):
        self.on(cleanup="safe", internet="safe")
        state.change(self.dir, lambda d: d.update(last_daily=(datetime.now() - timedelta(hours=5)).isoformat()))
        self.rounds.ledger.put(proposal("storage.wer"), "postponed", ["in_use"], 1)
        with mock.patch.object(self.rounds, "start") as avviato:
            self.assertEqual(self.rounds.tick(), "retry")
            state.change(self.dir, lambda d: d.update(last_retry=datetime.now().isoformat()))
            self.assertIsNone(self.rounds.tick())
        self.assertEqual(avviato.call_args.args, ("retry", ["cleanup"]))

    def test_the_register(self):
        self.on(cleanup="reversible")
        voce = {"root": undo.HKCU, "key": "k", "name": "n", "existed": True, "type": 4, "value": 1, "after_existed": True, "after_type": 4, "after_value": 0}
        self.results = {"storage.browser_cache": {"undo": [voce]}}
        self.rounds.look("manual")
        r = self.rounds.register()
        self.assertEqual((r["summary"]["freed"], r["summary"]["bytes"], len(r["rounds"])), (2, 10 * MB, 1))
        cache = next(v for v in r["actions"] if v["action_id"] == "storage.browser_cache")
        self.assertEqual((cache["name"], cache["decided_by"], cache["gain"], cache["changes"], cache["can_undo"], cache["round_id"]), ("Lindo", "agent", "freed", [undo.describe(voce)], True, r["rounds"][0]["id"]))
        self.assertTrue(cache["why"] and cache["verify"])
        self.assertEqual((r["rounds"][0]["actions"], r["rounds"][0]["can_undo"]), (2, 1))
        self.assertEqual([x["id"] for x in self.rounds.to_take_back(r["rounds"][0]["id"])], [cache["run_id"]])
        with self.assertRaises(KeyError):
            self.rounds.to_take_back(999)
        self.assertEqual(self.rounds.register(see=lambda area: area != "storage")["actions"], [])

    def test_the_register_in_a_spreadsheet(self):
        self.on()
        self.rounds.look("manual")
        voci = self.rounds.register()["actions"]
        voci[0]["why"] = '=cmd|"/c calc"'
        righe = register.csv(voci).splitlines()
        self.assertEqual(len(righe), 2)
        self.assertIn('"\'=cmd|""/c calc"""', righe[1])


class FakeOllama(BaseHTTPRequestHandler):
    """What Ollama answers: its version, its models, a download told line by line, a conversation."""

    def _send(self, corpo, stato=200):
        dati = json.dumps(corpo).encode()
        self.send_response(stato)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def do_GET(self):
        s = self.server
        self._send({"version": s.version} if self.path == "/api/version" else {"data": [{"id": m} for m in s.here]} if self.path == "/v1/models" else {"models": [{"name": m, "model": m} for m in s.here]})

    def do_POST(self):
        s, corpo = self.server, json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.seen.append((self.path, corpo))
        if self.path == "/api/chat":
            return self._send({"message": {"role": "assistant", "content": '{"move":"answer","text":"ok"}'}, "done": True}) if s.native else self._send({"error": "not found"}, 404)
        if self.path == "/v1/chat/completions":
            return self._send({"choices": [{"message": {"content": "ok"}}]})
        if s.refuse:
            return self._send({"error": s.refuse}, 412)
        self.send_response(200)
        self.end_headers()
        try:
            for riga in s.lines:
                if riga == "wait":
                    s.go.wait(10)
                    continue
                self.wfile.write(json.dumps(riga).encode() + b"\n")
                self.wfile.flush()
            if {"status": "success"} in s.lines:
                s.here.append(corpo["model"])
        except OSError:
            s.left.set()  # the console closed the connection: it stopped the download

    def log_message(self, *a):
        pass


def fake_ollama(test, **altro):
    s = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    s.version, s.here, s.lines, s.seen, s.refuse, s.native, s.go, s.left = "0.40.26", ["llama3.2:latest"], [], [], "", True, threading.Event(), threading.Event()
    s.__dict__.update(altro)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    test.addCleanup(s.server_close)
    test.addCleanup(s.shutdown)
    test.addCleanup(s.go.set)
    p = mock.patch.object(models, "PROVIDERS", {"ollama": models.Provider("ollama", "Ollama", f"http://127.0.0.1:{s.server_port}/v1", True), "custom": models.PROVIDERS["custom"]})
    p.start()
    test.addCleanup(p.stop)
    models.forget_lists()
    test.addCleanup(models.forget_lists)
    return s


def layer(digest, total, completed=None):
    return dict({"status": f"pulling {digest}", "digest": digest, "total": total}, **({} if completed is None else {"completed": completed}))


class Pool(unittest.TestCase):
    MODEL = "granite4.2:3b"

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.pulls = pool.Pulls(self.dir)
        for p in (mock.patch.object(pool, "memory_gb", return_value=15.8), mock.patch.object(pool, "_free", return_value=100 * pool.GB)):
            p.start()
            self.addCleanup(p.stop)

    def end(self, status):
        for _ in range(400):
            if self.pulls.state()["status"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(self.pulls.state()["status"], status, self.pulls.state())
        return self.pulls.state()

    def test_the_list(self):
        for m in pool.RECOMMENDED:
            self.assertRegex(m["id"], r"^[a-z0-9.\-]+:\d+b$")
            self.assertTrue(m["about"] and m["licence"] and m["context_k"] >= 32)
            self.assertLess(m["bytes"] / pool.GB + 3, m["memory_gb"], m["id"])  # the model, its context and Windows
            self.assertFalse(models.NOT_CHAT.search(m["id"]) or models.CLOUD.search(m["id"]))  # it would not be seen, or would not stay on the PC
        self.assertEqual([m["memory_gb"] for m in pool.RECOMMENDED], sorted(m["memory_gb"] for m in pool.RECOMMENDED))
        self.assertEqual([pool.best(x) for x in (3.9, 7.8, 15.8, 31.9)], ["", "granite4.2:3b", "granite4.2:8b", "granite4.2:8b"])

    def test_what_the_page_shows(self):
        fake_ollama(self, version="0.12.9", here=["granite4.2:3b", "gemma4:12b"])
        v = pool.view(self.pulls, models.find(self.dir))
        per = {m["id"]: m for m in v["models"]}
        self.assertEqual((v["ollama"], v["best"], v["pull"]), ("0.12.9", "granite4.2:8b", None))
        self.assertEqual({i for i, m in per.items() if m["installed"]}, {"granite4.2:3b", "gemma4:12b"})
        self.assertEqual((per["granite4.2:8b"]["fits"], per["gpt-oss:20b"]["fits"]), (True, False))
        self.assertEqual({i for i, m in per.items() if m["old"]}, {"ministral-3:8b", "ministral-3:14b"})  # they want 0.13.1

    def test_a_download(self):
        s = fake_ollama(self, lines=[{"status": "pulling manifest"}, layer("sha256:a", 2_000_000_000), layer("sha256:a", 2_000_000_000, 500_000_000), layer("sha256:b", 300_000_000, 300_000_000), "wait",
                                     {"status": "verifying sha256 digest"}, {"status": "writing manifest"}, {"status": "success"}])
        self.assertEqual(self.pulls.start(self.MODEL)["status"], "running")
        for _ in range(200):
            if self.pulls.state()["done"] == 800_000_000:
                break
            time.sleep(0.02)
        a_meta = self.pulls.state()
        self.assertEqual((a_meta["done"], a_meta["total"], a_meta["step"]), (800_000_000, 2_300_000_000, "download"))
        with self.assertRaisesRegex(models.ModelError, "Another model"):
            self.pulls.start("granite4.2:8b")
        self.assertNotIn(f"ollama/{self.MODEL}", [m["id"] for m in models.find(self.dir)[0]["models"]])
        s.go.set()
        fine = self.end("done")
        self.assertEqual((fine["done"], fine["total"], fine["error"]), (2244023965, 2244023965, ""))
        self.assertEqual(s.seen, [("/api/pull", {"model": self.MODEL, "stream": True})])
        self.assertIn(f"ollama/{self.MODEL}", [m["id"] for m in models.find(self.dir)[0]["models"]])  # the list is asked for again

    def test_stop(self):
        s = fake_ollama(self, lines=[layer("sha256:a", 2_000_000_000, 5)] * 3 + ["wait"] + [layer("sha256:a", 2_000_000_000, 6)] * 20000)
        self.pulls.start(self.MODEL)
        while self.pulls.state()["step"] != "download":
            time.sleep(0.01)
        self.pulls.stop()
        s.go.set()
        self.assertEqual(self.end("stopped")["error"], "")
        self.assertTrue(s.left.wait(10))  # Ollama hears it, because the connection is closed
        self.assertEqual(self.pulls.start(self.MODEL)["status"], "running")  # and it can start again
        self.pulls.stop()

    def test_when_it_goes_wrong(self):
        s = fake_ollama(self)
        for righe, rifiuto, testo in (([{"status": "pulling manifest"}, {"error": "pull model manifest: file does not exist"}], "", "Ollama: pull model manifest: file does not exist"),
                                      ([], "this model requires a newer version", "Ollama: this model requires a newer version"), ([layer("sha256:a", 9, 1)], "", "goes on from where it was"), ([[1]], "", "no longer answers")):
            s.lines, s.refuse = righe, rifiuto
            self.pulls.start(self.MODEL)
            self.assertIn(testo, self.end("error")["error"])

    def test_what_is_refused_before_asking_ollama(self):
        s = fake_ollama(self)
        for nome in ("", "llama3.2:3b", "granite4.2:3b/../x", "https://example.com/x", "gpt-oss:120b-cloud"):
            with self.assertRaisesRegex(models.ModelError, "not in the list"):
                self.pulls.start(nome)
        with mock.patch.object(pool, "_free", return_value=3 * pool.GB), self.assertRaisesRegex(models.ModelError, "it needs 4 GB free"):
            self.pulls.start(self.MODEL)
        appsettings.save(self.dir, {"offline": True})
        with self.assertRaisesRegex(models.ModelError, "Offline"):
            self.pulls.start(self.MODEL)
        appsettings.save(self.dir, {"offline": False})
        self.assertEqual((s.seen, self.pulls.state()), ([], None))
        with mock.patch.object(models, "OPEN", side_effect=OSError), self.assertRaisesRegex(models.ModelError, "open it"):
            self.pulls.start(self.MODEL)

    def test_the_preview_only_pretends(self):
        s = fake_ollama(self)
        self.pulls = pool.Pulls(self.dir, preview=True)
        self.pulls.start(self.MODEL)
        self.assertTrue(self.end("done")["preview"])
        self.assertEqual(s.seen, [])

    def test_the_whole_context(self):
        """In the dialect of OpenAI Ollama keeps 4096 tokens: the instructions of an agent and its readings do not fit."""
        s = fake_ollama(self)
        self.assertTrue(models.try_it(self.dir, "ollama/llama3.2:latest")["understood"])
        percorso, corpo = s.seen[-1]
        self.assertEqual((percorso, corpo["options"]["num_ctx"], corpo["options"]["num_predict"], corpo["stream"]), ("/api/chat", models.context(), models.MAX_TOKENS, False))
        for memoria, contesto in ((7.8, models.CONTEXT_SMALL), (15.8, models.CONTEXT)):
            with mock.patch.object(models.inventory, "memory_status", return_value={"total_gb": memoria}):
                self.assertEqual(models.context(), contesto)
        s.native = False  # another program on the same port
        self.assertEqual(models.complete(self.dir, "ollama/llama3.2:latest", "s", [{"role": "user", "content": "x"}]), "ok")


class Api(unittest.TestCase):
    """The register, the way back of a round and the download, from the page."""
    admin = True
    request = test_api.ApiTests.request
    setUp = test_v227.Api.setUp
    tearDown = test_v227.Api.tearDown
    call = test_v227.Api.call
    look = test_v227.Api.look

    def did(self):
        """A round that changed two values, as if they were real."""
        chiave = {"root": undo.HKCU, "key": r"Software\WMM-test", "existed": True, "type": 4, "value": 1, "after_existed": True, "after_type": 4, "after_value": 0}
        esiti = {"storage.wer": {"undo": [dict(chiave, name="a")]}, "storage.browser_cache": {"undo": [dict(chiave, name="b")]}}
        p = mock.patch.object(self.agent.jobs, "run_sync", side_effect=lambda ids, origin, confirmed: fake_run(self.agent.jobs, ids, origin, esiti))
        p.start()
        self.addCleanup(p.stop)
        self.call("PUT", "", {"on": True, "modes": {"cleanup": "reversible"}})
        self.look()
        return self.call("GET", "/register")

    def test_the_register(self):
        r = self.did()
        self.assertEqual((r["days"], r["summary"]["actions"], r["rounds"][0]["can_undo"]), (30, 2, 2))
        stato, corpo, testate = self.request("GET", "/api/v1/agents/register?format=csv&days=7")
        self.assertEqual(stato, 200)
        self.assertIn("text/csv", testate.headers["Content-Type"])
        self.call("GET", "/register?days=x", expect=400)
        self.call("GET", "/register", expect=403, token=False)

    def test_a_whole_round_goes_back(self):
        r = self.did()
        giro, rimesse = r["rounds"][0]["id"], []
        with mock.patch.object(undo, "restore", side_effect=lambda voci: rimesse.append(voci[0]["name"]) or (1, [])), mock.patch.object(undo, "left", return_value=[]):
            esito = self.call("POST", f"/rounds/{giro}/undo", {})
        fatte = [v["action_id"] for v in r["actions"]]  # the newest first
        self.assertEqual((esito["undone"], esito["errors"]), (fatte, []))
        self.assertEqual(len(rimesse), 2)
        dopo = self.call("GET", "/register")
        self.assertEqual(([v["taken"] for v in dopo["actions"]], dopo["summary"]["taken_back"], dopo["rounds"][0]["can_undo"]), (["local", "local"], 2, 0))
        self.call("POST", f"/rounds/{giro}/undo", {}, 409)
        self.call("POST", "/rounds/999/undo", {}, 404)
        self.assertEqual(self.look()["waiting"], [])  # taking back is a no: they are not proposed again

    def test_one_action_goes_back(self):
        numero = self.did()["actions"][0]["run_id"]
        with mock.patch.object(undo, "restore", return_value=(1, [])), mock.patch.object(undo, "left", return_value=[]):
            stato, dati, _ = self.request("POST", f"/api/v1/history/runs/{numero}/undo", {})
        self.assertEqual(stato, 200, dati)
        voce = next(v for v in self.call("GET", "/register")["actions"] if v["run_id"] == numero)
        self.assertEqual((voce["gain"], voce["taken"], voce["can_undo"]), ("taken_back", "local", False))

    def test_a_role_undoes_only_what_it_may_do(self):
        giro = self.did()["rounds"][0]["id"]
        tizio = {"username": "t", "permissions": ["view.agents", "history.undo", "agents.manage", "run.storage.safe", "run.cleanup.safe"]}

        def entra(gestione, funzione, gruppi):
            gestione.user = tizio
        with mock.patch.object(api.Handler, "_authorize", entra), mock.patch.object(undo, "restore") as rimesso:
            self.call("POST", f"/rounds/{giro}/undo", {}, 403)
            self.call("PUT", "", {"modes": {"cleanup": "reversible"}}, 403)  # browser_cache is not a "safe" action
            self.call("PUT", "", {"modes": {"cleanup": "safe"}})
        rimesso.assert_not_called()

    def test_the_levels(self):
        v = self.call("GET", "")
        for a in v["agents"]:
            self.assertFalse({x["id"] for x in a["alone"]} & {x["id"] for x in a["reversible"]})
        self.assertEqual({x["id"] for a in v["agents"] for x in a["reversible"]}, supervisor.PUT_BACK | supervisor.MADE_AGAIN)
        libro = {x["action_id"]: x for x in self.call("GET", "/playbook/cleanup")["entries"]}
        self.assertEqual([(libro[a]["alone"], libro[a]["reversible"]) for a in ("storage.wer", "storage.browser_cache")], [(True, True), (False, True)])

    def test_the_download_from_the_page(self):
        s = fake_ollama(self, lines=[layer("sha256:a", 2_000_000_000, 5), {"status": "success"}])
        with mock.patch.object(pool, "_free", return_value=None):
            v = self.call("GET", "/models")["pool"]
            self.assertEqual((v["ollama"], len(v["models"])), ("0.40.26", len(pool.RECOMMENDED)))
            self.call("POST", "/models/pull", {"model": "llama3.2:3b"}, 409)
            self.call("POST", "/models/pull", {"model": ["granite4.2:3b"]}, 409)
            self.call("POST", "/models/pull", {"model": "granite4.2:3b"}, 202)
            for _ in range(200):
                stato = self.call("GET", "/models/pull")["pull"]
                if stato["status"] != "running":
                    break
                time.sleep(0.02)
        self.assertEqual((stato["status"], [c["model"] for _, c in s.seen]), ("done", ["granite4.2:3b"]))
        self.call("POST", "/models/pull/stop", {}, 202)

    def test_permissions(self):
        self.assertEqual({n: permissions.RULES[n] for n in ("agents_register", "agents_round_undo", "agents_pull", "agents_pull_start", "agents_pull_stop")},
                         {"agents_register": "view.agents", "agents_round_undo": ("view.agents", "history.undo"), "agents_pull": "view.agents", "agents_pull_start": ("view.agents", "agents.manage"), "agents_pull_stop": ("view.agents", "agents.manage")})


class Readme(unittest.TestCase):
    """The README says how many tools there are, what the agents do alone and which models to download: the numbers are the ones of the program."""

    def setUp(self):
        self.text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())

    def test_the_numbers(self):
        letture = sum(a.kind == "report" for a in actions.CATALOG.values())
        sicure = {x for a in AGENTS for x in supervisor.alone(a)}
        altre = {x for a in AGENTS for x in supervisor.alone(a, "reversible")} - sicure
        for frase in (f"### {len(actions.CATALOG)} tools", f"**{len(actions.CATALOG) - letture} fixes**", f"**{letture} reports**", f"does alone the {len(sicure)} actions", f"does alone {len(altre)} more",
                      f"at most {coordinator.MAX_ACTIONS} actions in {coordinator.MAX_MINUTES} minutes", f"limit of {models.DAILY_LIMIT} requests a day"):
            self.assertIn(frase, self.text)

    def test_the_agents_and_the_models(self):
        for a in roster.TEAM.values():
            self.assertIn(a.name, self.text)
        for m in pool.RECOMMENDED:
            self.assertIn(f"| `{m['id']}` | {m['bytes'] / 1e9:.1f} GB | {m['memory_gb']} GB |", self.text)


class Italian(unittest.TestCase):
    def test_every_text_has_its_italian(self):
        noti = test_v227.italian()
        testi = {m["about"] for m in pool.RECOMMENDED} | set(supervisor.REASONS.values())
        self.assertEqual(sorted(t for t in testi if json.dumps(t, ensure_ascii=False) not in noti), [])


if __name__ == "__main__":
    unittest.main()
