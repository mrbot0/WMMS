"""Tests for 2.27: the agents with their playbooks, the coordinator and the supervisor above them (since 2.28 a team of twenty, test_v228)."""
import ast
import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import wmm  # noqa: F401  (puts the suite folder on the path)
from tests import test_api, test_v226
from wmm import setup
from wmm.agent import accounts, actions, advisor, appsettings, notify, plus212, scheduler, service, undo, verify
from wmm.agent.agents import AGENTS, coordinator, ledger, observe, playbook, rounds, state, supervisor
from wmm.agent.agents.roster import TEAM
from wmm.agent.jobs import JobManager
from wmm.agent.store import Store
from wmm.server import api, permissions

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "wmm" / "web"
NOW = datetime(2026, 12, 27, 15, 0)
ALONE = {"storage.delivery_optimization", "storage.wer", "storage.thumbnails", "storage.windows_logs", "storage.clear_ie_cache",
         "cleanup.temp", "network.flush_dns", "security.update_signatures", "security.quick_scan", "security.restore_point", "integrity.time_sync",
         "network.autotuning_normal", "integrity.trim", "integrity.disk_scan"}  # the last three since 2.30: a check for the disks, an exact undo for TCP
CLEAR = {c: False for c in playbook.CONDITIONS}
MB, GB = 1024 ** 2, 1024 ** 3


def italian() -> set:
    return set(re.findall(r'^\s*("(?:[^"\\]|\\.)*"):', (WEB / "js" / "i18n_pages.js").read_text(encoding="utf-8"), re.M))


def run(action_id, hours=1.0, origin="manual", status="ok", **altro):
    quando = (NOW - timedelta(hours=hours)).isoformat(timespec="seconds")
    return {action_id: dict({"id": 1, "action_id": action_id, "origin": origin, "status": status, "started": quando, "finished": quando, "undone": None}, **altro)}


def entry(action_id, **altro):
    base = {"agent": playbook.owner(action_id) or "cleanup", "goal": "g", "step": "clean", "when": (), "because": "b", "benefit": "b", "impact": "none", "consequence": "c",
            "avoid": (), "uses": (), "back": "b", "every_hours": 1}
    return playbook.Entry(action_id, **dict(base, **altro))


def proposal(action_id, **altro):
    voce = entry(action_id, **altro)
    return observe.Proposal(action_id, voce.agent, voce, "because")


class Playbooks(unittest.TestCase):
    def test_every_text_has_its_italian(self):
        noti = italian()
        testi = [t for agente in AGENTS for t in playbook.load(agente).texts()] + list(supervisor.REASONS.values())
        self.assertEqual(sorted({t for t in testi if json.dumps(t, ensure_ascii=False) not in noti}), [])

    def test_the_advice_it_follows_exists(self):
        """A recommendation renamed in advisor.py would silence an entry for ever."""
        fonte = Path(advisor.__file__).read_text(encoding="utf-8")
        for agente in AGENTS:
            for voce in playbook.load(agente).entries.values():
                if voce.advice:
                    self.assertIn(f'"{voce.advice}"', fonte)

    def test_a_wrong_playbook_is_refused_whole(self):
        buono = json.loads((playbook.FOLDER / "internet.json").read_text(encoding="utf-8"))
        self.assertEqual(playbook.problems("internet", buono), [])

        def rovina(fai):
            dati = json.loads(json.dumps(buono))
            fai(dati["entries"])
            with self.assertRaises(playbook.PlaybookError) as errore:
                playbook.read("internet", dati)
            return str(errore.exception)
        self.assertIn("not a fix of the catalog", rovina(lambda v: v.update({"network.speed_test": v["network.flush_dns"]})))
        self.assertIn("not a fix of the catalog", rovina(lambda v: v.update({"network.magic": v["network.flush_dns"]})))
        self.assertIn("only on request", rovina(lambda v: v.update({"network.reset": v["network.flush_dns"]})))
        self.assertIn("does not read", rovina(lambda v: v["network.flush_dns"].update(when=[{"advice": "storage.wer"}])))
        self.assertIn("unknown impact", rovina(lambda v: v["network.flush_dns"].update(impact="harmless")))
        self.assertIn("unknown avoid", rovina(lambda v: v["network.flush_dns"].update(avoid=["rain"])))
        self.assertIn("unknown fact speed", rovina(lambda v: v["network.flush_dns"].update(when=[{"fact": "speed", "is": True}])))
        self.assertIn("wrong value", rovina(lambda v: v["network.flush_dns"].update(when=[{"fact": "dns_ok", "is": 1}])))
        self.assertIn("unknown condition", rovina(lambda v: v["network.flush_dns"].update(when=[{"always": True}])))
        self.assertIn("say when", rovina(lambda v: v["network.flush_dns"].update(when=[])))
        self.assertIn("wrong fields", rovina(lambda v: v["network.flush_dns"].update(safe=True)))
        self.assertIn("unknown fact x in the reason", rovina(lambda v: v["network.renew_ip"].update(because="{x}")))
        self.assertIn("not a playbook", "".join(playbook.problems("internet", [])))

    def test_it_travels_with_the_program(self):
        """The package and the setup take every file under wmm, and the playbooks are there."""
        self.assertIn('rglob("*")', (ROOT / "tools" / "build_release.py").read_text(encoding="utf-8"))
        self.assertTrue(playbook.FOLDER.is_relative_to(ROOT / "wmm"))
        self.assertEqual({f.stem for f in playbook.FOLDER.glob("*.json")}, set(AGENTS))


class Readings(unittest.TestCase):
    """What the agents propose on simulated PCs, one area at a time."""

    def propose(self, area, data, extra=None, checks=None, runs=None, admin=True, personal=True):
        """The proposals about that area, of all the agents that read it."""
        dati = dict(data)
        consigli = {r.id: r.reason for r in advisor.assess(area, dati)[1]}
        fatti = observe.facts(area, dati, extra or {}, admin)
        self.assertEqual(set(fatti), set(playbook.FACTS[area]))
        return {p.action_id: p for agente in AGENTS if area in TEAM[agente].areas for p in observe.proposals(playbook.load(agente), fatti, consigli, checks or {}, runs or {}, NOW, personal)
                if p.action_id.startswith(area + ".")}

    @staticmethod
    def entries(area):
        return {a for agente in AGENTS for a in playbook.load(agente).entries if a.startswith(area + ".")}

    def storage(self, free=300, total=500, media="SSD", **altro):
        return dict({"categories": [], "volumes": [{"letter": "C", "free_gb": free, "total_gb": total}], "disks": [{"media": media}], "shadow": [], "storage_sense": True,
                     "windows_old_bytes": 0, "checks": {"storage.optimize_all": {"status": "ok", "finished": datetime.now().isoformat()}}}, **altro)

    HEALTHY = {"delivery_mb": 10, "windows_logs_mb": 5, "ie_cache_mb": 3, "hiberfile_gb": 6.0}

    def test_a_healthy_pc_has_nothing_to_do(self):
        bene = {"storage.pagefile_auto": True, "storage.trim_enable": True}
        self.assertEqual(self.propose("storage", self.storage(), self.HEALTHY, bene), {})
        self.assertEqual(self.propose("network", self.network(), checks={"network.autotuning_normal": True, "network.ncsi_reset": True}), {})
        self.assertEqual(self.propose("security", self.security(), self.QUIET, {a: True for a in verify.CHECKS}), {})

    def test_what_cannot_be_read_is_never_proposed(self):
        for agente in AGENTS:
            fatti = {k: v for area in TEAM[agente].areas for k, v in observe.facts(area, {}, {}, True).items()}
            self.assertTrue(all(v is None for v in fatti.values()), fatti)
            self.assertEqual(observe.proposals(playbook.load(agente), fatti, {}, {a: None for a in verify.CHECKS}, {}, NOW), [])

    def test_storage(self):
        pieno = self.storage(free=20, total=250, windows_old_bytes=12 * GB, storage_sense=False, shadow=[{"volume": "C:", "used_gb": 25}], checks={},
                             categories=[{"id": "browser_cache", "bytes": 900 * MB}, {"id": "wer", "bytes": 150 * MB}, {"id": "thumbnails", "bytes": 300 * MB}])
        p = self.propose("storage", pieno, {"delivery_mb": 1500, "windows_logs_mb": 120, "ie_cache_mb": 240, "hiberfile_gb": 12.8},
                         {"storage.pagefile_auto": False, "storage.trim_enable": False})
        self.assertEqual(set(p), self.entries("storage"))
        self.assertEqual(p["storage.delivery_optimization"].why, "Windows keeps 1.5 GB of update files to share with other PCs.")
        self.assertEqual(p["storage.compact_os"].why, "The disk is small (250 GB) and only 8% is free.")
        self.assertEqual(p["storage.wer"].template, "")
        self.assertIn("Windows Error Reporting keeps", p["storage.wer"].why)
        self.assertNotIn("storage.trim_enable", self.propose("storage", self.storage(media="HDD"), self.HEALTHY, {"storage.trim_enable": False}))
        self.assertNotIn("storage.compact_os", self.propose("storage", self.storage(free=20, total=2000), self.HEALTHY))

    def test_the_background_agent_leaves_the_settings_of_people_alone(self):
        pieno = self.storage(storage_sense=False, categories=[{"id": "browser_cache", "bytes": GB}, {"id": "wer", "bytes": GB}])
        self.assertEqual(set(self.propose("storage", pieno, self.HEALTHY, personal=False)), {"storage.wer"})

    def network(self, internet=True, dns=True, router=True, up=True, ms=20):
        def prova(nome, risponde):
            return {"name": nome, "sent": 4, "lost": 0 if risponde else 4, "avg": 9 if risponde else None, "jitter": 1}
        return {"adapters": [{"name": "Ethernet", "status": "Up" if up else "Disconnected", "speed_mbps": 1000}], "dns_ok": dns, "dns_ms": ms, "hosts_entries": [], "proxy": {},
                "targets": [prova("Router", router), prova("Cloudflare", internet), prova("Google", internet)]}

    def test_the_network_goes_one_step_at_a_time(self):
        guasta = self.network(internet=False, dns=False, router=True)
        passi = [("network.flush_dns", {}), ("network.renew_ip", run("network.flush_dns")), ("network.restart_adapters", run("network.renew_ip")),
                 ("network.winsock_reset", run("network.restart_adapters")), ("network.reset_tcpip", run("network.winsock_reset"))]
        for atteso, fatto in passi:
            with self.subTest(atteso):
                self.assertEqual(set(self.propose("network", guasta, runs=fatto)) - {"network.flush_dns"}, {atteso} - {"network.flush_dns"})
        self.assertIn("network.flush_dns", self.propose("network", guasta))
        self.assertNotIn("network.flush_dns", self.propose("network", guasta, runs=run("network.flush_dns", 23)))
        self.assertIn("network.flush_dns", self.propose("network", guasta, runs=run("network.flush_dns", 25)))
        self.assertNotIn("network.renew_ip", self.propose("network", guasta, runs=run("network.flush_dns", 80)))
        self.assertNotIn("network.renew_ip", self.propose("network", guasta, runs=run("network.flush_dns", undone=NOW.isoformat())))

    def test_the_network_when_nobody_knows(self):
        self.assertEqual(self.propose("network", self.network(up=False, internet=False, dns=False, router=False), runs=run("network.flush_dns")), {})
        # A network that blocks the ping: the names are found, so nothing is broken.
        self.assertEqual(self.propose("network", self.network(internet=False), runs=run("network.flush_dns"), checks={"network.ncsi_reset": False}), {})
        self.assertIn("network.flush_dns", self.propose("network", self.network(internet=False, dns=False, router=False)))
        self.assertIn("network.dns_auto", self.propose("network", self.network(dns=False), runs=run("network.flush_dns")))
        self.assertIn("network.ncsi_reset", self.propose("network", self.network(), checks={"network.ncsi_reset": False}))
        self.assertEqual(set(self.propose("network", self.network(ms=300))), {"network.dns_cloudflare"})

    QUIET = {"remote_help_on": False, "no_password_first": False}

    def security(self, defender=None, **altro):
        difesa = {"realtime": True, "antivirus": True, "mode": "Normal", "signature_age_days": 0, "quick_scan_age_days": 1, "full_scan_age_days": 20}
        ieri = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
        return dict({"defender": dict(difesa, **(defender or {})), "firewall": [{"name": "Public", "enabled": True}], "uac": {"enabled": True}, "smartscreen": "On", "rdp_enabled": False,
                     "smb1": False, "pua_protection": True, "guest_enabled": False, "restore_enabled": True, "restore_points": [{"created": ieri}], "autorun_disabled": True,
                     "smb_insecure_guest": False, "lsa_protection": True, "llmnr_disabled": True, "telemetry_level": 1, "advertising_id": False, "recent_items": 3}, **altro)

    def test_security(self):
        aperto = self.security({"signature_age_days": 9, "quick_scan_age_days": None, "full_scan_age_days": None}, firewall=[{"name": "Public", "enabled": False}], uac={"enabled": False},
                               smartscreen="Off", rdp_enabled=True, smb1=True, pua_protection=False, guest_enabled=True, restore_points=[], autorun_disabled=False,
                               smb_insecure_guest=True, lsa_protection=False, llmnr_disabled=False, telemetry_level=3, advertising_id=True, recent_items=900)
        tutto = self.propose("security", aperto, {k: True for k in self.QUIET}, {a: False for a in verify.CHECKS})
        self.assertEqual(self.entries("security") - set(tutto), {"security.enable_restore", "security.show_extensions"})
        spento = self.propose("security", dict(aperto, restore_enabled=False), self.QUIET)
        self.assertIn("security.enable_restore", spento)
        self.assertNotIn("security.restore_point", spento)  # it would fail: first the restore must be on
        self.assertNotIn("security.restore_point", self.propose("security", aperto, self.QUIET, admin=False))  # without rights the points cannot be read

    def test_another_antivirus(self):
        """With Defender off, its scans and its settings are not proposed: they would only fail."""
        controlli = {a: False for a in verify.CHECKS}
        for difesa in ({"antivirus": False}, {"mode": "Passive Mode"}, {"mode": "EDR Block Mode"}):
            p = self.propose("security", self.security(dict({"signature_age_days": 30, "quick_scan_age_days": None, "full_scan_age_days": 400}, **difesa), pua_protection=False), self.QUIET, controlli)
            self.assertEqual(set(p), {"security.wdigest_off"}, difesa)

    def test_checks_that_do_not_answer(self):
        risposte = {"storage.trim_enable": "1", "network.autotuning_normal": None, "security.defender_cloud_on": "Defender unavailable", "security.wdigest_off": "absent"}
        testi = {id(verify.CHECKS[a]): v for a, v in risposte.items()}
        esito = observe.read_checks(list(risposte) + ["network.ipv4_unknown"], reader=lambda c: testi[id(c)])
        self.assertEqual(esito, {"storage.trim_enable": False, "network.autotuning_normal": None, "security.defender_cloud_on": None, "security.wdigest_off": True})

    def test_conditions_that_cannot_be_read(self):
        with mock.patch.dict(observe.READINGS, {"call": mock.Mock(side_effect=OSError), "battery": lambda: True, **{c: (lambda: False) for c in ("full_screen", "in_use", "offline", "windows_update", "company", "remote")}}):
            esito = observe.conditions()
        self.assertEqual((esito["call"], esito["battery"], esito["company"]), (None, True, False))
        self.assertEqual(set(observe.READINGS), set(playbook.CONDITIONS))

    def test_the_real_readings_answer(self):
        """On this Windows, whatever it is: nothing breaks, everything is a yes, a no or unknown."""
        self.assertTrue(all(v in (True, False, None) for v in observe.conditions().values()))
        self.assertGreaterEqual(observe.idle_minutes(), 0)
        for area in actions.AREAS:
            self.assertIsInstance(observe.measure(area), dict)


class Plan(unittest.TestCase):
    def arrange(self, *proposte, runs=None, alone=lambda p: False):
        tenute, fuori = coordinator.arrange(proposte, runs or {}, NOW, alone)
        return [p.action_id for p in tenute], [(p.action_id, perche, altra) for p, perche, altra in fuori]

    def test_order(self):
        nomi, _ = self.arrange(proposal("storage.wer"), proposal("network.dns_cloudflare", step="tune"), proposal("network.renew_ip", step="repair", impact="interrupts"),
                               proposal("network.flush_dns", step="repair"), proposal("security.firewall_on", step="protect", impact="noticeable"), proposal("storage.wer"))
        self.assertEqual(nomi, ["security.firewall_on", "network.flush_dns", "network.renew_ip", "storage.wer", "network.dns_cloudflare"])

    def test_opposites(self):
        nomi, fuori = self.arrange(proposal("network.dns_auto", step="repair"), proposal("network.dns_cloudflare", step="tune"))
        self.assertEqual((nomi, fuori), (["network.dns_auto"], [("network.dns_cloudflare", "contrary", "network.dns_auto")]))
        # What a person chose last week is not contradicted; what an agent did is no choice of a person.
        nomi, fuori = self.arrange(proposal("network.dns_cloudflare"), runs=run("network.dns_quad9", 24 * 7))
        self.assertEqual((nomi, fuori), ([], [("network.dns_cloudflare", "your_choice", "network.dns_quad9")]))
        self.assertEqual(self.arrange(proposal("network.dns_cloudflare"), runs=run("network.dns_quad9", 24 * 40))[0], ["network.dns_cloudflare"])
        self.assertEqual(self.arrange(proposal("network.dns_cloudflare"), runs=run("network.dns_quad9", 24, origin="agent"))[0], ["network.dns_cloudflare"])

    def test_duplicates(self):
        due = proposal("security.quick_scan", step="protect"), proposal("security.full_scan", step="protect")
        self.assertEqual(self.arrange(*due), (["security.full_scan"], [("security.quick_scan", "covered", "security.full_scan")]))
        # The long one only asks: the short one, which can start now, is not lost while waiting for an answer.
        self.assertEqual(self.arrange(*due, alone=lambda p: p.action_id == "security.quick_scan")[1], [])

    def test_between_areas(self):
        nomi, fuori = self.arrange(proposal("storage.delete_oldest_restore_point", impact="removes"), proposal("security.restore_point", step="protect"))
        self.assertEqual((nomi, fuori[0][1]), (["security.restore_point"], "contrary"))

    def test_limits(self):
        sette = [proposal(f"storage.{n}") for n in "abcdefg"]
        ora, dopo = coordinator.limit(sette, lambda a: 1)
        self.assertEqual((len(ora), len(dopo)), (7, 0))
        self.assertEqual([len(x) for x in coordinator.limit(sette, lambda a: 1, done=9)], [3, 4])  # the round had already done nine
        self.assertEqual([len(x) for x in coordinator.limit(sette, lambda a: 1, spent=18.0)], [2, 5])
        ora, dopo = coordinator.limit(sette[:4], {"storage.a": 12, "storage.b": 9, "storage.c": 8, "storage.d": 0.1}.get)
        self.assertEqual([p.action_id for p in ora], ["storage.a", "storage.c"])
        self.assertEqual((coordinator.MAX_ACTIONS, coordinator.MAX_MINUTES), (12, 20))

    def test_the_names_exist(self):
        nomi = {a for g in coordinator.CONTRARY for a in g} | set(coordinator.COVERS) | {a for g in coordinator.COVERS.values() for a in g} | supervisor.NOTHING_TO_UNDO | observe.PERSONAL
        self.assertEqual(sorted(nomi - set(actions.CATALOG)), [])


class Supervision(unittest.TestCase):
    """The rules hold whatever a playbook says."""

    def fine(self, **altro):
        return supervisor.Situation(**dict({"mode": "safe", "admin": True, "conditions": dict(CLEAR)}, **altro))

    def test_every_fix_of_the_catalog_with_a_playbook_that_calls_it_harmless(self):
        passate = {a for a in actions.CATALOG if not supervisor.refusals(entry(a), self.fine())}
        self.assertEqual(passate, ALONE | {"network.clear_arp"})  # clear_arp is part of flush_dns: it is done only on request
        for a in ALONE:
            self.assertEqual(actions.CATALOG[a].risk, "safe")
            self.assertTrue(a in verify.CHECKS or a in verify.SPACE_FIXES)
        self.assertEqual({a for agente in AGENTS for a in supervisor.alone(agente)}, ALONE)

    def test_programs_of_others_and_updates_always_ask(self):
        for a, v in actions.CATALOG.items():
            if v.area in ("services", "startup", "updates") or a.startswith("custom."):
                self.assertIn("others", supervisor.by_nature(a))

    def test_each_rule_alone_is_enough(self):
        voce = playbook.load("antivirus").entries["security.quick_scan"]
        self.assertEqual(supervisor.refusals(voce, self.fine()), [])
        casi = {"off": {"mode": "off"}, "mode": {"mode": "propose"}, "not_admin": {"admin": False}, "stopped": {"stopped": True}, "asked": {"ask": {voce.action_id}},
                "worse_before": {"worse": {voce.action_id}}, "approval": {"approval_levels": ["safe"]}, "window": {"window_open": False}, "busy": {"busy": {"disk"}},
                "in_use": {"conditions": dict(CLEAR, in_use=True)}, "battery": {"conditions": dict(CLEAR, battery=None)}}
        for motivo, caso in casi.items():
            with self.subTest(motivo):
                self.assertEqual(supervisor.refusals(voce, self.fine(**caso)), [motivo])
        self.assertEqual(supervisor.refusals(entry("storage.wer", impact="removes"), self.fine()), ["impact"])
        self.assertEqual(supervisor.refusals(entry("storage.wer", impact="interrupts"), self.fine()), ["impact"])
        self.assertIn("too_long", supervisor.refusals(playbook.load("antivirus").entries["security.full_scan"], self.fine()))
        self.assertEqual(supervisor.refusals(playbook.load("internet").entries["network.autotuning_normal"], self.fine()), [])
        self.assertIn("undo", supervisor.refusals(playbook.load("backup").entries["security.enable_restore"], self.fine()))
        self.assertTrue(set(casi) <= set(supervisor.REASONS))
        self.assertTrue(supervisor.TEMPORARY <= set(supervisor.REASONS))
        self.assertTrue(set(playbook.CONDITIONS) <= set(supervisor.REASONS))

    def test_outcomes(self):
        for stato, giudizio, atteso in (("ok", "freed", "good"), ("ok", "fixed", "good"), ("ok", "worse", "bad"), ("error", None, "bad"), ("ok", "not_fixed", "same"),
                                        ("ok", "nothing_freed", "same"), ("preview", None, "same"), ("ok", "unknown", "same")):
            self.assertEqual(supervisor.outcome({"status": stato, "verify": {"verdict": giudizio} if giudizio else None}), atteso)


class Choices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_everything_is_off_until_somebody_turns_it_on(self):
        d = state.load(self.dir)
        self.assertEqual((d["on"], set(d["modes"].values())), (False, {"off"}))

    def test_a_broken_file_is_not_a_yes(self):
        for testo in ("", "{", "[]", '{"on": 1, "modes": {"cleanup": "everything"}, "entries": {"x": "auto"}, "worse": 3}'):
            (self.dir / state.FILE).write_text(testo, encoding="utf-8")
            d = state.load(self.dir)
            self.assertEqual((d["on"], d["modes"]["cleanup"], d["entries"], d["worse"]), (False, "off", {}, []))

    def test_what_can_be_chosen(self):
        with self.assertRaises(state.StateError):
            state.set_mode(self.dir, "cleanup", "everything")
        with self.assertRaises(state.StateError):
            state.set_mode(self.dir, "storage", "safe")
        with self.assertRaises(state.StateError):
            state.set_entry(self.dir, "storage.wer", "alone")
        state.set_mode(self.dir, "cleanup", "safe")
        state.set_on(self.dir, True)
        self.assertEqual(state.set_on(self.dir, False)["modes"]["cleanup"], "safe")  # kept for the next time

    def test_alerts_wake_only_their_agent(self):
        state.wake(self.dir, "disk_low")
        self.assertFalse((self.dir / state.FILE).exists())
        state.set_mode(self.dir, "space", "propose")
        state.wake(self.dir, "disk_low")
        self.assertEqual(state.load(self.dir)["wake"], {})  # still off
        state.set_on(self.dir, True)
        for evento in ("disk_low", "connection_down", "goal_missed"):
            state.wake(self.dir, evento)
        self.assertEqual(state.load(self.dir)["wake"], {"space": "disk_low"})
        self.assertTrue(set(state.ALERTS) <= set(notify.EVENTS))


def fake_run(manager, ids, origin, results):
    """What JobManager.run_sync does, without touching the PC: the record in History and the result."""
    fuori = []
    for a in ids:
        esito = dict({"status": "ok", "verdict": "freed", "undo": [], "bytes": 5 * MB}, **results.get(a, {}))
        numero = manager.store.open_run(manager.machine_id, a, origin)
        verifica = {"label": "x", "before": "1", "after": "2", "verdict": esito["verdict"]}
        manager.store.close_run(numero, esito["status"], "", esito["bytes"], "", verifica, esito["undo"])
        fuori.append({"action_id": a, "status": esito["status"], "note": "", "seconds": 0.1, "bytes_freed": esito["bytes"], "run_id": numero, "verify": verifica, "undo_count": len(esito["undo"])})
    return {"id": "x", "results": fuori}


class Rounds(unittest.TestCase):
    """What whole rounds need: readings and actions that are not real."""
    admin = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.store = Store(self.dir / "wmm.db")
        self.jobs = JobManager(self.store, "pc")
        self.results, self.ran, self.scanned, self.broken, self.now = {}, [], [], {}, dict(CLEAR)
        self.dirty = {"cleanup": {}, "storage": {"categories": [{"id": "wer", "bytes": 300 * MB}, {"id": "browser_cache", "bytes": GB}], "checks": {"storage.optimize_all": {"status": "ok", "finished": datetime.now().isoformat()}}},
                      "network": {"adapters": [{"status": "Up"}], "targets": [], "dns_ok": True}, "security": {"defender": {}, "restore_points": [{"created": datetime.now().isoformat()}]}}
        finto = mock.patch.object(self.jobs, "run_sync", side_effect=self.run_sync)
        finto.start()
        self.addCleanup(finto.stop)
        for nome, valore in (("measure", lambda area: {}), ("read_checks", lambda ids: {}), ("conditions", lambda: dict(self.now)), ("as_system", lambda: False), ("idle_minutes", lambda: 30.0)):
            p = mock.patch.object(observe, nome, side_effect=valore)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(observe.READINGS, {"battery": lambda: False})
        p.start()
        self.addCleanup(p.stop)
        self.rounds = self.make()

    def make(self):
        return rounds.Rounds(self.dir, self.store, "pc", self.jobs, self.scan, admin=self.admin)

    def scan(self, area):
        self.scanned.append(area)
        if area in self.broken and isinstance(self.broken[area], Exception):
            raise self.broken[area]
        dati = json.loads(json.dumps(self.dirty[area]))
        punti, consigli = advisor.assess(area, dati)
        dati["recommendations"], dati["errors"] = [r.as_dict() for r in consigli], self.broken.get(area, [])
        self.store.save_scan("pc", area, punti, dati)
        return self.store.last_scan("pc", area)

    def run_sync(self, ids, origin, confirmed):
        self.assertFalse(confirmed)  # alone it never confirms: JobManager refuses what is not safe
        self.ran += ids
        return fake_run(self.jobs, ids, origin, self.results)

    def on(self, **modi):
        for agente, modo in (modi or {"cleanup": "safe"}).items():
            state.set_mode(self.dir, agente, modo)
        state.set_on(self.dir, True)

    def states(self):
        return {p["action_id"]: p["state"] for p in self.rounds.ledger.items(ledger.STATES)}


class Round(Rounds):
    def test_off_means_off(self):
        with self.assertRaises(rounds.AgentsError):
            self.rounds.look("manual")
        state.set_on(self.dir, True)
        with self.assertRaises(rounds.AgentsError):
            self.rounds.look("manual")
        self.assertIsNone(self.rounds.tick())
        self.assertEqual(self.scanned, [])

    def test_only_proposes(self):
        self.on(cleanup="propose")
        esito = self.rounds.look("manual")
        self.assertEqual((self.ran, esito["waiting"], sorted(self.scanned)), ([], 2, ["cleanup", "storage"]))
        v = self.rounds.view()
        self.assertEqual({p["action_id"]: p["held"] for p in v["waiting"]}, {"storage.wer": ["mode"], "storage.browser_cache": ["mode", "level"]})
        self.assertTrue(all(p["goal"] and p["benefit"] and p["back"] and p["title"] for p in v["waiting"]))

    def test_does_the_safe_things_and_asks_for_the_rest(self):
        self.on()
        esito = self.rounds.look("manual")
        self.assertEqual(self.ran, ["storage.wer"])
        self.assertEqual([d["action_id"] for d in esito["done"]], ["storage.wer"])
        self.assertEqual(self.states(), {"storage.wer": "done", "storage.browser_cache": "waiting"})
        v = self.rounds.view()
        self.assertEqual([p["action_id"] for p in v["today"]], ["storage.wer"])
        self.assertEqual(self.store.runs("pc")[0]["origin"], "agent")
        self.assertEqual((v["last"]["status"], v["last"]["origin"], v["running"]), ("ok", "manual", None))
        # Again: nothing twice, neither the action (once a week) nor the proposal.
        self.rounds.look("manual")
        self.assertEqual((self.ran, len(self.rounds.ledger.items(ledger.STATES))), (["storage.wer"], 2))

    def test_the_answer_of_the_person_comes_first(self):
        """A no, or "never propose it", given while the round is already going on: the action does not start."""
        numero = lambda: next(p["id"] for p in self.rounds.ledger.items(ledger.OPEN) if p["action_id"] == "storage.wer")
        for risposta, stato in ((lambda: self.rounds.refuse(numero(), "marco"), "refused"), (lambda: state.set_entry(self.dir, "storage.wer", "off"), "expired")):
            with self.subTest(stato):
                self.on()
                volte = []

                def adesso():
                    volte.append(1)
                    if stato == "refused" and len(volte) == 2:  # the second look at the moment is the one right before the action
                        risposta()
                    return dict(self.now)
                piano = coordinator.limit

                def limite(proposte, minuti, *fatto):
                    fuori = piano(proposte, minuti, *fatto)
                    if stato == "expired":
                        risposta()
                    return fuori
                with mock.patch.object(observe, "conditions", side_effect=adesso), mock.patch.object(coordinator, "limit", side_effect=limite):
                    self.rounds.look("manual")
                self.assertEqual((self.ran, self.states()["storage.wer"]), ([], stato))
                with self.store._db() as db:
                    db.execute("DELETE FROM agent_proposals")
        self.assertFalse(self.rounds.ledger.claim(999, "approved"))

    def test_a_choice_made_while_the_moment_is_read(self):
        for scelta in ("ask", "off"):
            with self.subTest(scelta):
                self.on()
                volte = []

                def adesso():
                    volte.append(1)
                    if len(volte) == 2:
                        state.set_entry(self.dir, "storage.wer", scelta)
                    return dict(self.now)
                with mock.patch.object(observe, "conditions", side_effect=adesso):
                    self.rounds.look("manual")
                self.assertEqual((self.ran, self.states()["storage.wer"]), ([], "waiting" if scelta == "ask" else "expired"))
                state.set_entry(self.dir, "storage.wer", "auto")

    def test_an_answer_given_while_the_plan_is_written(self):
        """The refusal of an older proposal, and a yes that is already running, are not written over by the new plan."""
        self.on(cleanup="propose")
        self.rounds.look("manual")
        prime = {p["action_id"]: p["id"] for p in self.rounds.ledger.items(ledger.OPEN)}
        self.on()
        self.rounds.ledger.claim(prime["storage.browser_cache"], "approved", by="marco")
        piano = coordinator.arrange

        def ordina(*a, **k):
            fuori = piano(*a, **k)
            self.rounds.ledger.claim(prime["storage.wer"], "refused", by="marco")
            return fuori
        with mock.patch.object(coordinator, "arrange", side_effect=ordina), mock.patch.object(self.rounds, "settle"):
            self.rounds.look("manual")
            self.assertEqual(self.ran, [])
            self.assertEqual({i: self.rounds.ledger.get(i)["state"] for i in prime.values()}, {prime["storage.browser_cache"]: "approved", prime["storage.wer"]: "refused"})

    def test_worse_is_taken_back_and_asks_from_now_on(self):
        self.on()
        self.results = {"storage.wer": {"verdict": "worse", "undo": [{"kind": "registry"}]}}
        with mock.patch.object(undo, "restore", return_value=(1, [])) as rimesso:
            esito = self.rounds.look("manual")
        rimesso.assert_called_once()
        self.assertEqual((esito["failed"][0]["undone"], self.states()["storage.wer"]), (True, "failed"))
        self.assertEqual(state.load(self.dir)["worse"], ["storage.wer"])
        self.rounds.look("manual")
        self.assertEqual(self.ran, ["storage.wer"])
        attesa = {p["action_id"]: p["held"] for p in self.rounds.view()["waiting"]}
        self.assertEqual(attesa["storage.wer"], ["worse_before"])
        state.set_entry(self.dir, "storage.wer", "auto")  # the person trusts it again
        self.assertEqual(state.load(self.dir)["worse"], [])

    def test_two_bad_results_stop_the_agent(self):
        self.dirty["storage"]["categories"].append({"id": "thumbnails", "bytes": GB})
        self.results = {a: {"status": "error", "verdict": "unknown"} for a in ALONE}
        self.on()
        with mock.patch.object(notify, "safe_event") as avviso:
            self.rounds.look("manual")
        self.assertEqual(len(self.ran), 2)
        self.assertEqual(avviso.call_args.args[1], "agent_stopped")
        self.assertIn("agent_stopped", notify.EVENTS)
        fermo = lambda: next(a["stopped"] for a in self.rounds.view()["agents"] if a["id"] == "cleanup")
        self.assertTrue(fermo())
        with self.assertRaises(rounds.AgentsError):
            self.rounds.look("manual")
        state.set_mode(self.dir, "cleanup", "safe")
        self.assertIsNone(fermo())

    def test_a_stopped_agent_does_not_do_the_rest_of_its_plan(self):
        self.dirty["storage"]["categories"].append({"id": "thumbnails", "bytes": GB})
        self.results = {a: {"status": "error", "verdict": "unknown"} for a in ALONE}
        with mock.patch.object(observe, "measure", side_effect=lambda area: {"ie_cache_mb": 900}):
            self.on()
            self.rounds.look("manual")
        self.assertEqual(len(self.ran), 2)
        self.assertEqual(sorted(self.states().values()), ["failed", "failed", "waiting", "waiting"])

    def test_stop_in_the_middle(self):
        """The action that is running ends, the next one does not start."""
        self.dirty["storage"]["categories"].append({"id": "thumbnails", "bytes": GB})
        self.on()

        def ferma(ids, origin, confirmed):
            self.rounds.stop()
            return self.run_sync(ids, origin, confirmed)
        self.jobs.run_sync.side_effect = ferma
        esito = self.rounds.look("manual")
        self.assertEqual((len(self.ran), esito["status"], self.rounds.view()["on"]), (1, "stopped", False))
        self.assertEqual(sorted(self.states().values()), ["done", "waiting", "waiting"])

    def test_a_person_in_a_call_is_left_alone(self):
        self.dirty["security"] = {"defender": {"antivirus": True, "quick_scan_age_days": 30}, "restore_points": [{"created": datetime.now().isoformat()}]}
        self.now["in_use"] = True
        self.on(antivirus="safe")
        esito = self.rounds.look("manual")
        self.assertEqual((self.ran, esito["postponed"]), ([], 1))
        self.assertEqual(self.rounds.view()["postponed"][0]["held"], ["in_use"])
        self.now["in_use"] = False
        self.rounds.look("daily")
        self.assertEqual(self.ran, ["security.quick_scan"])

    def test_the_moment_is_looked_at_again_before_each_action(self):
        self.dirty["network"].update(dns_ok=False)
        self.on(internet="safe")
        momenti = iter([dict(CLEAR), dict(CLEAR, windows_update=True)])
        with mock.patch.object(observe, "conditions", side_effect=lambda: next(momenti)):
            self.rounds.look("manual")
        self.assertEqual((self.ran, self.rounds.view()["postponed"][0]["held"]), ([], ["busy", "windows_update"]))

    def test_an_area_that_cannot_be_read(self):
        """The others go on, the page says which one, and its old proposals stay."""
        self.dirty["network"].update(dns_ok=False)
        self.on(cleanup="propose", internet="propose", antivirus="propose")
        self.rounds.look("manual")
        self.assertEqual(self.states()["network.flush_dns"], "waiting")
        self.broken = {"network": OSError("no PowerShell")}
        self.dirty["storage"]["categories"] = []
        esito = self.rounds.look("manual")
        self.assertEqual((esito["unread"], esito["status"]), ({"network": "no PowerShell"}, "ok"))
        self.assertEqual(self.states(), {"network.flush_dns": "waiting", "storage.wer": "expired", "storage.browser_cache": "expired"})
        self.broken = {"network": ["Network test: timed out"]}  # read only in part
        self.dirty["network"].update(dns_ok=True)
        self.rounds.look("manual")
        self.assertEqual(self.states()["network.flush_dns"], "waiting")
        self.broken = {}
        self.rounds.look("manual")
        self.assertEqual(self.states()["network.flush_dns"], "expired")

    def test_no_is_no_for_thirty_days(self):
        self.on(cleanup="propose")
        self.rounds.look("manual")
        no = next(p for p in self.rounds.view()["waiting"] if p["action_id"] == "storage.wer")
        self.rounds.refuse(no["id"], "marco")
        self.rounds.look("manual")
        v = self.rounds.view()
        self.assertEqual(([p["action_id"] for p in v["waiting"]], [p["action_id"] for p in v["refused"]]), (["storage.browser_cache"], ["storage.wer"]))
        with self.assertRaises(rounds.AgentsError):
            self.rounds.refuse(no["id"], "marco")
        self.assertEqual(self.rounds.ledger.refused(datetime.now() + timedelta(days=31)), {})
        self.rounds.ask_again(no["id"])
        self.rounds.look("manual")
        self.assertEqual(len(self.rounds.view()["waiting"]), 2)

    def test_taking_back_an_action_is_a_no(self):
        self.on()
        self.rounds.look("manual")
        self.store.mark_undone(self.store.runs("pc")[0]["id"])
        self.rounds.look("manual")
        self.assertEqual(self.ran, ["storage.wer"])
        self.assertNotIn("storage.wer", [p["action_id"] for p in self.rounds.view()["waiting"]])

    def test_a_yes_goes_through_the_console(self):
        self.on(cleanup="propose")
        self.rounds.look("manual")
        ident = next(p["id"] for p in self.rounds.view()["waiting"] if p["action_id"] == "storage.browser_cache")
        with self.assertRaises(ZeroDivisionError):
            self.rounds.approve(ident, lambda a: 1 / 0, "marco")
        self.assertEqual(self.rounds.ledger.get(ident)["state"], "waiting")
        avviate = []
        self.assertEqual(self.rounds.approve(ident, lambda a: avviate.append(a) or "job", "marco"), "job")
        self.assertEqual((avviate, self.rounds.ledger.get(ident)["state"]), (["storage.browser_cache"], "approved"))
        fake_run(self.jobs, avviate, "agent", {})
        p = next(p for p in self.rounds.view()["today"])
        self.assertEqual((p["action_id"], p["decided_by"], p["run"]["status"]), ("storage.browser_cache", "marco", "ok"))
        with self.assertRaises(KeyError):
            self.rounds.approve(999, lambda a: "", "marco")

    def test_what_a_person_ran_by_hand_is_no_longer_proposed(self):
        self.on(cleanup="propose")
        self.rounds.look("manual")
        fake_run(self.jobs, ["storage.wer"], "manual", {})
        self.assertEqual([p["action_id"] for p in self.rounds.view()["waiting"]], ["storage.browser_cache"])
        self.assertEqual(self.rounds.ledger.items(("done",))[0]["decided_by"], ledger.BY_HAND)

    def test_a_console_closed_in_the_middle(self):
        self.on()
        self.rounds.look("manual")
        self.rounds.ledger.open_round("daily", ["cleanup"])
        ident = self.rounds.ledger.items(("waiting",))[0]["id"]
        self.rounds.ledger.mark(ident, "approved", by="agent")
        nuovo = self.make()
        self.assertEqual(nuovo.view()["last"]["status"], "interrupted")
        with mock.patch.object(ledger, "GRACE_SECONDS", -5):
            self.assertEqual([p["state"] for p in nuovo.view()["waiting"]], ["waiting"])
        self.assertIsNone(nuovo.running)
        nuovo.look("manual")  # and it can look again

    def test_one_round_at_a_time(self):
        self.on()
        fermo, via = threading.Event(), threading.Event()
        vero = self.scan

        def lento(area):
            via.set()
            fermo.wait(5)
            return vero(area)
        self.rounds.scan = lento
        self.rounds.start("manual")
        self.assertTrue(via.wait(5))
        self.assertEqual(self.rounds.view()["running"]["step"], "read")
        for altro in (self.rounds, self.make()):  # the same console, and the background agent
            with self.assertRaises(rounds.AgentsError):
                altro.look("manual")
        fermo.set()
        for _ in range(100):
            if self.rounds.running is None:
                break
            time.sleep(0.05)
        self.assertIsNone(self.rounds.running)

    def test_once_a_day_and_only_when_nobody_is_there(self):
        self.on()
        partiti = []
        with mock.patch.object(self.rounds, "start", side_effect=lambda origine, aree: partiti.append((origine, aree))):
            with mock.patch.object(observe, "idle_minutes", return_value=3.0):
                self.assertIsNone(self.rounds.tick())
            with mock.patch.dict(observe.READINGS, {"battery": lambda: True}):
                self.assertIsNone(self.rounds.tick())
            self.assertEqual(self.rounds.tick(), "daily")
            state.change(self.dir, lambda d: d.update(last_daily=(datetime.now() - timedelta(hours=2)).isoformat()))
            self.assertIsNone(self.rounds.tick())
            # Something was put off: it is tried again within the hours of the maintenance window.
            self.rounds.ledger.put(proposal("storage.wer"), "postponed", ["in_use"], 1)
            self.assertEqual(self.rounds.tick(), "retry")
            with mock.patch.object(appsettings, "in_window", return_value=False):
                self.assertIsNone(self.rounds.tick())
        self.assertEqual(partiti, [("daily", ["cleanup"]), ("retry", ["cleanup"])])

    def test_an_alert_wakes_its_agent(self):
        self.on(cleanup="safe", internet="propose")
        state.change(self.dir, lambda d: d.update(last_daily=datetime.now().isoformat()))
        plus212.enqueue(self.dir, "connection_down")
        with mock.patch.object(self.rounds, "start") as avviato:
            self.assertEqual(self.rounds.tick(), "alert")
        self.assertEqual(avviato.call_args.args, ("alert", ["internet"]))
        self.rounds.look("alert", ["internet"])
        self.assertEqual(state.load(self.dir)["wake"], {})
        self.assertIsNone(self.rounds.tick())

    def test_held_back_by_the_person(self):
        self.on()
        state.set_entry(self.dir, "storage.wer", "ask")
        state.set_entry(self.dir, "storage.browser_cache", "off")
        self.rounds.look("manual")
        self.assertEqual((self.ran, self.states()), ([], {"storage.wer": "waiting"}))
        self.assertEqual(self.rounds.view()["waiting"][0]["held"], ["asked"])
        libro = {v["action_id"]: v for v in self.rounds.book("cleanup")["entries"]}
        self.assertEqual((libro["storage.wer"]["choice"], libro["storage.browser_cache"]["choice"], libro["storage.thumbnails"]["choice"]), ("ask", "off", "auto"))


class RoundWithoutRights(Round):
    """The console opened without administrator rights: it proposes, says why it does not act, and runs nothing."""
    admin = False

    def test_does_the_safe_things_and_asks_for_the_rest(self):
        self.on()
        self.rounds.look("manual")
        self.assertEqual(self.ran, [])
        self.assertEqual({p["action_id"]: p["held"] for p in self.rounds.view()["waiting"]}["storage.wer"], ["not_admin"])


for _nome in [n for n in dir(Round) if n.startswith("test_") and n != "test_does_the_safe_things_and_asks_for_the_rest"]:
    setattr(RoundWithoutRights, _nome, None)  # only its own test


class Api(unittest.TestCase):
    admin = True
    request = test_api.ApiTests.request

    def setUp(self):
        test_api.ApiTests.setUp(self)
        dati = {"categories": [{"id": "wer", "bytes": 300 * MB}, {"id": "browser_cache", "bytes": GB}], "volumes": [], "errors": []}
        for p in (mock.patch.object(test_api.inventory, "collect_storage", return_value=dati), mock.patch.object(test_api.collectors, "collect_cleanup", return_value={"errors": []}), mock.patch.object(observe, "conditions", return_value=dict(CLEAR)),
                  mock.patch.object(observe, "measure", return_value={}), mock.patch.object(observe, "read_checks", return_value={}), mock.patch.object(observe, "as_system", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    tearDown = test_api.ApiTests.tearDown

    def call(self, method, path, body=None, expect=200, **altro):
        stato, dati, _ = self.request(method, "/api/v1/agents" + path, body, **altro)
        self.assertEqual(stato, expect, dati)
        return dati

    def look(self):
        self.call("POST", "/look", {}, 202)
        for _ in range(200):
            dati = self.call("GET", "")
            if not dati["running"]:
                return dati
            time.sleep(0.05)
        self.fail("the round did not end")

    def proposed(self):
        self.call("PUT", "", {"on": True, "modes": {"cleanup": "propose"}})
        return {p["action_id"]: p for p in self.look()["waiting"]}

    def test_off_at_the_start(self):
        v = self.call("GET", "")
        self.assertEqual((v["on"], [a["id"] for a in v["agents"]], v["waiting"], v["last"]), (False, list(AGENTS), [], None))
        self.assertEqual({x["id"] for a in v["agents"] for x in a["alone"]}, ALONE)
        self.assertIn("off", self.call("POST", "/look", {}, 409)["error"])
        self.assertIsNone(self.agent.agents_tick())

    def test_what_tells_about_people_needs_the_key(self):
        self.call("GET", "", expect=403, token=False)
        self.call("GET", "/playbook/cleanup", token=False)

    def test_wrong_requests_change_nothing(self):
        for corpo in ({"modes": {"cleanup": "safe", "storage": "safe"}}, {"modes": {"cleanup": "all"}}, {"modes": []}, {"on": "yes"}, {"entry": {"action_id": "storage.wer", "choice": "alone"}}):
            self.call("PUT", "", corpo, 400)
        self.call("PUT", "", {"entry": {"action_id": "updates.sfc", "choice": "off"}}, 404)
        self.assertFalse((self.agent.data_dir / state.FILE).exists())
        self.call("GET", "/playbook/storage", expect=404)
        self.call("POST", "/proposals/7/refuse", {}, 404)
        self.call("GET", "/proposals/7", expect=404)

    def test_yes(self):
        p = self.proposed()
        ident = p["storage.browser_cache"]["id"]
        with mock.patch.object(observe, "conditions", return_value=dict(CLEAR, in_use=True, battery=True)), mock.patch("wmm.server.routes227.conditions", return_value=dict(CLEAR, in_use=True, battery=True)):
            self.assertEqual(self.call("GET", f"/proposals/{ident}")["now"], ["in_use"])
        self.call("POST", f"/proposals/{ident}/approve", {}, 400)  # not a safe action: it must be confirmed
        self.assertEqual({x["state"] for x in self.call("GET", "")["waiting"]}, {"waiting"})
        with mock.patch.object(self.agent.jobs, "start", side_effect=lambda ids, origine, ok: fake_run(self.agent.jobs, ids, origine, {})["id"]):
            self.assertEqual(self.call("POST", f"/proposals/{ident}/approve", {"confirmed": True}, 202)["id"], "x")
        self.assertEqual([x["action_id"] for x in self.call("GET", "")["today"]], ["storage.browser_cache"])
        riga = self.request("GET", "/api/v1/history")[1]["runs"][0]
        self.assertEqual((riga["origin"], riga["agent"]["agent"], riga["agent"]["decided_by"]), ("agent", "cleanup", "local"))
        self.assertIn("Browser caches", riga["agent"]["why"])
        self.call("POST", f"/proposals/{ident}/approve", {"confirmed": True}, 409)

    def test_the_rules_of_the_runs_hold(self):
        ident = self.proposed()["storage.wer"]["id"]
        appsettings.save(self.agent.data_dir, {"require_reason": True})
        self.assertIn("reason", self.call("POST", f"/proposals/{ident}/approve", {}, 400)["error"])

    def test_no_and_ask_me_again(self):
        ident = self.proposed()["storage.wer"]["id"]
        v = self.call("POST", f"/proposals/{ident}/refuse", {})
        self.assertEqual([p["action_id"] for p in v["refused"]], ["storage.wer"])
        self.assertEqual(self.call("POST", f"/proposals/{ident}/again", {})["refused"], [])
        self.call("POST", f"/proposals/{ident}/again", {}, 409)

    def test_stop(self):
        self.call("PUT", "", {"on": True, "modes": {"cleanup": "safe"}})
        v = self.call("POST", "/stop", {})
        self.assertEqual((v["on"], [a["mode"] for a in v["agents"] if a["id"] == "cleanup"]), (False, ["safe"]))

    def test_the_playbook(self):
        self.call("PUT", "", {"entry": {"action_id": "storage.wer", "choice": "ask"}})
        libro = self.call("GET", "/playbook/cleanup")
        voci = {v["action_id"]: v for v in libro["entries"]}
        self.assertEqual((voci["storage.wer"]["choice"], voci["storage.wer"]["alone"], voci["storage.browser_cache"]["alone"]), ("ask", True, False))
        self.assertTrue(libro["on_request"] and libro["reports"] and all(x["why"] for x in libro["on_request"]))

    def test_every_minute(self):
        self.call("PUT", "", {"on": True, "modes": {"cleanup": "safe"}})
        with mock.patch.object(observe, "idle_minutes", return_value=30), mock.patch.dict(observe.READINGS, {"battery": lambda: False}), \
                mock.patch.object(self.agent.agents, "start") as avviato, mock.patch.object(self.agent, "speed_tick"):
            self.agent.plus_tick()
        self.assertEqual(avviato.call_args.args, ("daily", ["cleanup"]))

    def test_permissions(self):
        self.assertEqual(permissions.required("agents_put", "PUT", ()), ["view.agents", "agents.manage"])
        self.assertEqual(permissions.required("agents_stop", "POST", ()), ["view.agents", "agents.manage"])
        self.assertTrue({"agents_get", "agents_proposal"} <= permissions.PERSONAL)
        ruoli = {k: set(v["permissions"]) for k, v in accounts.BUILTIN.items()}
        self.assertTrue({"view.agents", "agents.manage"} <= ruoli["technician"])
        self.assertTrue("view.agents" in ruoli["operator"] and "agents.manage" not in ruoli["operator"])
        self.assertNotIn("view.agents", ruoli["viewer"])

    def test_a_role_that_does_not_see_an_area_reads_nothing_of_it(self):
        p = self.proposed()
        wer, cache = p["storage.wer"]["id"], p["storage.browser_cache"]["id"]
        aperte = [x["id"] for x in self.call("POST", f"/proposals/{cache}/refuse", {})["waiting"]]
        self.assertIn(wer, aperte)
        tutto = {"run.storage.safe", "run.storage.moderate", "agents.manage", "scan.run", "view.agents", "view.dashboard"}
        chi = {"username": "g", "permissions": sorted(tutto)}
        finto = {"origin": "daily", "agents": "storage", "started": "2026-01-01T00:00:00", "finished": "2026-01-01T00:01:00", "status": "ok", "id": 1,
                 "summary": {"done": [{"action_id": "storage.wer"}], "failed": [], "unread": {"storage": "secret"}, "waiting": 3, "dropped": [{"action_id": "network.flush_dns", "why": "covered", "other": "storage.wer"}]}}

        def entra(gestione, funzione, gruppi):
            gestione.user = chi
        with mock.patch.object(api.Handler, "_authorize", entra), mock.patch.object(self.agent.agents.ledger, "last_round", side_effect=lambda: dict(finto)):
            for vede in (False, True):
                chi["permissions"] = sorted(tutto | {"view.network"} | ({f"view.{a}" for a in actions.AREAS} if vede else set()))
                v = self.call("GET", "")
                self.assertEqual(([x["id"] for x in v["waiting"]], len(v["refused"]), v["partial"]), (aperte, 1, False) if vede else ([], 0, True))
                self.assertEqual("storage.wer" in json.dumps({k: v[k] for k in ("waiting", "postponed", "today", "recent", "refused", "last", "running")}), vede)
                self.assertEqual("secret" in json.dumps(v["last"]), vede)
                self.assertEqual([x["action_id"] for x in v["last"]["summary"]["dropped"]], ["network.flush_dns"])
                self.assertEqual(self.request("GET", "/api/v1/dashboard")[1]["agents_waiting"], len(aperte) if vede else 0)
                self.call("GET", f"/proposals/{wer}", expect=200 if vede else 404)
                self.call("POST", f"/proposals/{wer}/refuse", {}, 200 if vede else 404)
        self.assertEqual(self.agent.agents.ledger.get(wer)["state"], "refused")

    def test_nobody_gives_an_agent_more_than_their_own_role(self):
        gestore = {"username": "g", "permissions": ["view.agents", "agents.manage", "run.storage.safe", "run.cleanup.safe"]}

        def entra(gestione, funzione, gruppi):
            gestione.user = gestore
        with mock.patch.object(api.Handler, "_authorize", entra):
            self.call("PUT", "", {"modes": {"cleanup": "safe", "internet": "propose"}, "on": True})
            self.call("PUT", "", {"modes": {"antivirus": "safe"}}, 403)
            self.call("PUT", "", {"entry": {"action_id": "storage.wer", "choice": "auto"}})
            self.call("PUT", "", {"entry": {"action_id": "security.quick_scan", "choice": "auto"}}, 403)
        self.assertEqual({a: m for a, m in state.load(self.agent.data_dir)["modes"].items() if m != "off"}, {"cleanup": "safe", "internet": "propose"})


class Italian(unittest.TestCase):
    """The reasons of the advice reach the pages with their figures inside: each one has its rule in i18n.js."""
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_every_reason_with_a_figure(self):
        testi = {}
        for nodo in ast.walk(ast.parse((ROOT / "wmm" / "agent" / "advisor.py").read_text(encoding="utf-8"))):
            if not (isinstance(nodo, ast.Call) and getattr(nodo.func, "id", "") in ("regola", "consiglio", "Recommendation")):
                continue
            formati = {id(v.format_spec) for v in ast.walk(nodo) if isinstance(v, ast.FormattedValue)}
            for frase in (f for a in nodo.args[2:4] if not isinstance(a, ast.BinOp) for f in ast.walk(a) if isinstance(f, ast.JoinedStr) and id(f) not in formati):
                if getattr(getattr(frase.values[0], "value", None), "id", "") == "testo":
                    continue  # its beginning is written a few lines above
                # A figure, a size, a name: at least one of them makes the text that Windows would give.
                testi.setdefault(f"{frase.lineno}: {ast.unparse(frase)}", []).extend(
                    "".join(v.value if isinstance(v, ast.Constant) else giro[i % len(giro)] for i, v in enumerate(frase.values)) for giro in (["9"], ["9 GB"], ["1.5"], ["1", "C"], ["C", "1"], ["9 GB", "C"]))
        self.assertGreater(len(testi), 30)
        prova = """
          const fs = require("fs"), vm = require("vm"), w = {document: {readyState: "loading", addEventListener() {}, documentElement: {setAttribute() {}, getAttribute() { return null; }}},
            navigator: {language: "it"}, localStorage: {getItem: (k) => k === "wmm.lang" ? '"it"' : null}, location: {pathname: "/"}};
          w.window = w; vm.createContext(w);
          for (const f of ["i18n_tools", "i18n_pages", "words225", "i18n"]) vm.runInContext(fs.readFileSync(process.argv[1] + "/" + f + ".js", "utf8"), w);
          const t = JSON.parse(fs.readFileSync(0, "utf8"));
          console.log(JSON.stringify(Object.keys(t).filter((k) => !t[k].some((x) => w.I18N.t(x) !== x))));"""
        esito = subprocess.run(["node", "-e", prova, str(WEB / "js")], input=json.dumps(testi), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(json.loads(esito.stdout or "null"), [], esito.stderr[-500:])


class DesktopIcon(unittest.TestCase):
    """An installation made without the setup puts the console on the desktop, once. The desktop here is a folder of the test."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root, self.desktop = Path(self.tmp.name) / "L'app d\u2019esempio", Path(self.tmp.name) / "Desktop"
        self.root.mkdir()
        self.desktop.mkdir()
        (self.root / "start_wmm.bat").write_text("rem", encoding="utf-8")
        self.link = self.desktop / setup.ICON
        vero, avvia = scheduler._powershell, subprocess.run

        def powershell(script):
            with mock.patch.object(scheduler.subprocess, "run", avvia):
                return vero(script)
        self.powershell = powershell
        for nome in ("SCRIPT_ICON", "SCRIPT_NO_ICON"):
            finto = getattr(setup, nome).replace("[Environment]::GetFolderPath('CommonDesktopDirectory')", f"'{self.desktop}'")
            self.assertIn(str(self.desktop), finto)
            p = mock.patch.object(setup, nome, finto)
            p.start()
            self.addCleanup(p.stop)

    def test_made_once_and_taken_away_with_the_console(self):
        appsettings.save(self.root / "dati", {"console_lang": "it"})
        righe = []
        self.assertTrue(setup.desktop_icon(self.root, righe.append))
        self.assertIn(str(self.link), righe[0])
        letto = scheduler._powershell("$l = (New-Object -ComObject WScript.Shell).CreateShortcut('" + str(self.link) + "'); $l.TargetPath; $l.Arguments; $l.WorkingDirectory; $l.IconLocation; $l.WindowStyle; $l.Description").splitlines()
        self.assertEqual([os.path.basename(letto[0]), letto[1], os.path.basename(letto[3]), letto[4], letto[5]], ["start_wmm.bat", "--hidden", "wmm.ico,0", "7", "Console di manutenzione di questo PC"])
        self.assertTrue(os.path.samefile(letto[2], self.root))
        self.link.unlink()  # deleted by the person: an update does not bring it back
        self.assertFalse(setup.desktop_icon(self.root, righe.append))
        self.assertFalse(self.link.exists())
        (self.root / "dati" / setup.ICON_NOTE).unlink()
        setup.desktop_icon(self.root, righe.append)
        setup._icon(self.root.parent / "another copy", setup.SCRIPT_NO_ICON)
        self.assertTrue(self.link.exists())
        with mock.patch.object(setup, "SCRIPT_REMOVE", ""), mock.patch.object(setup, "_folders", return_value=""), mock.patch.object(setup, "consoles", return_value=[]), mock.patch.object(setup.subprocess, "run"), \
                mock.patch.object(scheduler, "_powershell", side_effect=self.powershell):
            setup.remove(self.root, righe.append)
        self.assertFalse(self.link.exists())
        self.assertFalse((self.root / "dati" / setup.ICON_NOTE).exists())  # an installation made later has its icon again

    def test_found_by_its_short_name_too(self):
        """Windows writes the long name in the shortcut: an installation opened as C:\\USERS\\RUNNER~1\\... must still know its own icon."""
        corto = ctypes.create_unicode_buffer(600)
        self.assertTrue(ctypes.windll.kernel32.GetShortPathNameW(str(self.root), corto, 600))
        if corto.value.lower() == str(self.root.resolve()).lower():
            self.skipTest("this disk has no short names")
        for fatta, tolta in ((corto.value, self.root.resolve()), (self.root.resolve(), corto.value), (corto.value, corto.value)):
            setup._icon(Path(fatta), setup.SCRIPT_ICON, "x")
            self.assertTrue(self.link.exists())
            setup._icon(Path(tolta), setup.SCRIPT_NO_ICON)
            self.assertFalse(self.link.exists(), (str(fatta), str(tolta)))

    def test_the_answer_given_to_the_setup_holds(self):
        with mock.patch("wmm.swap.protect", return_value=True), mock.patch.object(scheduler, "unprotected_paths", return_value=["x"]), mock.patch.object(service, "status", return_value={"installed": False}):
            setup.after(self.root, log=lambda riga: None)
        self.assertFalse(setup.desktop_icon(self.root, lambda riga: None))

    def test_the_same_name_as_the_setup(self):
        iss = (ROOT / "packaging" / "WindowsMaintenanceManager.iss").read_text(encoding="utf-8-sig")
        self.assertIn('Name: "{autodesktop}\\' + setup.ICON[:-4] + '"', iss)
        self.assertRegex(iss, r'Name: "desktopicon"; Description: "\{cm:CreateDesktopIcon\}"; GroupDescription: "\{cm:AdditionalIcons\}"\n')  # ticked unless the person says no

    def test_only_the_installation_folder_gets_it(self):
        cli = test_v226.program()
        for scelta, fatta in ((None, True), (r"D:\\WMM", False)):
            with mock.patch("wmm.installer.copy_program", return_value={"data_copied": False}), mock.patch("wmm.installer.harden", return_value=True), mock.patch.object(scheduler, "unprotected_paths", return_value=[]), \
                    mock.patch.object(setup, "desktop_icon") as icona, mock.patch("builtins.print"):
                self.assertEqual(cli.install(scelta), 0)
            self.assertEqual(icona.called, fatta)


if __name__ == "__main__":
    unittest.main()
