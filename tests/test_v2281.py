"""Tests for 2.28.1: with accounts on, the shared pages (Dashboard, History, Recommendations, Reports, Activity...) say only what
is of the areas a role may open. Every area gets a mark of its own: an answer that holds it tells something of that area."""
import http.client
import io
import json
import re
import unittest
import zipfile
from unittest import mock

from tests import test_v29
from wmm.agent import accounts, actions, advisor, appsettings, areas, boost, digest, governance, jobs, pdfreport
from wmm.server import routes227

PW = "Pr0va!Lunga2026"
SCORES = {a: 41 + 6 * n for n, a in enumerate(actions.AREAS)}
STATE = {"startup_optional": [1, 2], "startup": [1, 2, 3], "disk_free_pct": 60, "disk_free_gb": 300, "trim_off": 1, "cpu_max_pct": 100, "power_plan": "x", "laptop": False,
         "game_dvr": 1, "game_capture": 1, "edge": True, "edge_preload": 1, "edge_background": 1, "delivery_policy": None, "delivery_choice": None, "delivery_mode": 3,
         "pagefile": [], "memory_free_gb": 8, "memory_total_gb": 16}


def mark(area: str) -> str:
    return f"mark-of-{area}"


def report(area: str) -> str:
    return next(a.id for a in actions.by_area(area) if a.kind == "report")


def fill(agent) -> dict:
    """A scan, an improvement and a run of every area, and a run of no area; the runs by area."""
    store, pc = agent.store, agent.machine_id
    store.save_scan(pc, "system", 0, {"os": {"name": "Windows 11"}, "memory": {"total_gb": 16}, "disks": [{"name": "disk-of-storage"}],
                                      "volumes": [{"letter": "C", "free_gb": 200.0, "total_gb": 400.0}], "security": {"defender": False, "firewall_off": True},
                                      "stability": {"whea": 7}, "processes": [{"name": "eats-memory.exe"}], "updates": ["KB-waiting"]})
    corse = {}
    for a in (*actions.AREAS, "scripts"):
        if a in SCORES:
            store.save_scan(pc, a, SCORES[a], {"recoverable_bytes": 5, "pending": [{"title": "u"}], "items": [{"enabled": True}], "targets": [{"name": "t", "avg": 3}],
                                               "recommendations": [{"area": a, "title": f"Improve {mark(a)}", "reason": "r", "impact": "high", "risk": "safe", "priority": 1,
                                                                    "action_id": report(a)}]})
        n = store.open_run(pc, report(a) if a in SCORES else "scripts.run", "manual")
        store.close_run(n, "error", f"note {mark(a)}", 0, f"log {mark(a)}")
        corse[a] = n
    appsettings.save(agent.data_dir, {"goals": [{"metric": m, "op": ">=", "value": 1} for m in ("overall", "open_issues", "area:storage", "area:cleanup")]})
    return corse


def without(*aree, tranne=()) -> list:
    """The permissions of the Operator, and more pages, without anything of some areas."""
    tutti = set(accounts.BUILTIN["operator"]["permissions"]) | {"view.settings", "view.fleet", "view.toolbox", "view.schedules"} | set(tranne)
    return [p for p in tutti if p in tranne or not any(p == f"view.{a}" or p.startswith(f"run.{a}.") for a in aree)]


class Base(test_v29.ApiBase):
    """A PC with a scan, an improvement and a run of every area; the accounts are turned on by `on`."""

    def setUp(self):
        super().setUp()
        self.runs = fill(self.agent)
        for patch in (mock.patch.object(type(self.agent), "services_audit", return_value=None), mock.patch.object(type(self.agent), "processes_audit", return_value=None),
                      mock.patch.object(boost, "read_state", return_value=dict(STATE)), mock.patch("wmm.server.routes212.apps.read_installed", return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)

    def on(self) -> str:
        self.agent.accounts.setup("boss", PW)
        return self.agent.accounts.login("boss", PW)["token"]

    def person(self, nome: str, ruolo: str = "", permessi=()) -> str:
        conti = self.agent.accounts
        ruolo = ruolo or conti.create_role({"name": "Role of " + nome, "permissions": sorted(permessi)})["id"]
        conti.create_user({"username": nome, "role_id": ruolo, "password": PW})
        return conti.login(nome, PW)["token"]

    def raw(self, percorso: str, sessione: str = "") -> tuple:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request("GET", "/api/v1" + percorso, headers={"X-WMM-Token": self.agent.token, **({"X-WMM-Session": sessione} if sessione else {})})
        r = c.getresponse()
        corpo = r.read()
        c.close()
        return r.status, corpo

    def get(self, percorso: str, sessione: str = "") -> dict:
        stato, corpo = self.raw(percorso, sessione)
        self.assertEqual(stato, 200, f"{percorso}: {corpo[:300]!r}")
        return json.loads(corpo)

    def job(self, *ids: str) -> str:
        """A run that ended a moment ago, as the list of the runs of this session keeps it."""
        j = jobs.Job(list(ids), "manual")
        for i in ids:
            j.write(f"output {mark(i.split('.')[0])}")
            j.results.append({"action_id": i, "status": "ok", "note": mark(i.split(".")[0]), "seconds": 1})
        j.active = False
        self.agent.jobs._jobs[j.id] = j
        return j.id


class RoleAreas(Base):
    SHARED = ("/dashboard", "/recommendations", "/history?limit=500", "/export/all.csv", "/export/all.json", "/plus/changes?since=2020-01-01", "/digest")

    def test_the_marks_reach_who_sees_everything(self):
        """Without this the other tests could pass on empty answers."""
        capo = self.on()
        for via in self.SHARED[:-1]:
            corpo = self.raw(via, capo)[1].decode("utf-8", "replace")
            for a in actions.AREAS:
                self.assertIn(mark(a), corpo, via)

    def test_a_shared_page_says_nothing_of_a_hidden_area(self):
        self.on()
        anna = self.person("anna", permessi=without("storage", "security"))
        for via in self.SHARED:
            stato, corpo = self.raw(via, anna)
            testo = corpo.decode("utf-8", "replace")
            self.assertEqual(stato, 200, via)
            for a in ("storage", "security"):
                self.assertNotIn(mark(a), testo, via)
            self.assertIn(mark("cleanup"), testo, via)
            if via != "/recommendations":  # what is of no area stays as it was
                self.assertIn(mark("scripts"), testo, via)

    def test_the_numbers_of_the_dashboard(self):
        self.on()
        d = self.get("/dashboard", self.person("anna", permessi=without("storage", "security")))
        viste = [a for a in actions.AREAS if a not in ("storage", "security")]
        self.assertEqual((sorted(d["scores"]), sorted(d["scanned"]), sorted(d["trends"])), (sorted([*viste, "overall"]), sorted(viste), sorted(viste)))
        self.assertTrue(d["partial"])
        self.assertEqual((d["open_issues"], d["issues_by_impact"]["high"], len(d["recommendations"])), (7, 7, 7))
        self.assertEqual(d["scores"]["overall"], advisor.overall_score({a: SCORES[a] for a in viste}))
        self.assertIsNone(d["highlights"]["security_issues"])  # zero would read as "nothing found"
        self.assertEqual((d["highlights"]["pending_updates"], d["highlights"]["startup_enabled"]), (1, 1))
        self.assertEqual({r["area"] for r in d["activity"]} & {"storage", "security"}, set())
        self.assertNotIn("security", [p["target"] for p in d["next"]])

    def test_the_state_of_the_pc_follows_the_pages_that_show_it(self):
        self.on()
        chiavi = lambda *aree: set(self.get("/dashboard", self.person("p-" + "-".join(a[:4] for a in aree), permessi=without(*aree)))["system"])  # noqa: E731
        tutte = {"os", "memory", "disks", "volumes", "security", "stability", "processes", "updates"}
        self.assertEqual(chiavi("storage"), tutte)  # System Integrity shows the disks and Cleanup the free space
        self.assertEqual(chiavi("storage", "integrity"), tutte - {"disks", "stability"})
        self.assertEqual(chiavi("storage", "integrity", "cleanup"), tutte - {"disks", "stability", "volumes"})
        self.assertEqual(chiavi("security", "integrity", "performance", "updates"), tutte - {"security", "stability", "processes", "updates"})

    def test_a_role_with_no_area(self):
        """An empty list of areas is not "all of them"."""
        self.on()
        luca = self.person("luca", permessi=["view.dashboard", "view.history", "view.recommendations", "export.data", "view.support"])
        d = self.get("/dashboard", luca)
        self.assertEqual((d["scores"], d["scanned"], d["open_issues"], d["recommendations"], d["trends"]), ({"overall": None}, {}, 0, [], {}))
        self.assertEqual({r["area"] for r in d["runs"]}, {"scripts"})
        self.assertEqual(self.get("/recommendations", luca)["items"], [])
        self.assertEqual({r["area"] for r in self.get("/history", luca)["runs"]}, {"scripts"})
        self.assertEqual(self.get("/export/all.json", luca)["areas"], {})
        self.assertEqual(self.get("/boost", luca)["items"], [])
        self.assertEqual({g["metric"]: (g["current"], g["ok"]) for g in self.get("/plus/goals", luca)["goals"]}, {"overall": (None, None), "open_issues": (None, None)})
        for via in ("/dashboard", "/recommendations", "/history", "/export/all.json", "/export/all.csv", "/activity", "/plus/changes?since=2020-01-01", "/boost"):
            self.assertIsNone(re.search("mark-of-(?!scripts)", self.raw(via, luca)[1].decode("utf-8", "replace")), via)

    def test_a_hidden_area_asked_by_name(self):
        capo = self.on()
        anna = self.person("anna", permessi=without("storage"))
        for via in ("/history?area=storage", "/export/storage.csv", "/export/storage.json", "/areas/storage"):
            self.assertEqual((self.raw(via, capo)[0], self.raw(via, anna)[0]), (200, 403), via)
        self.assertEqual({r["area"] for r in self.get("/history?area=cleanup", anna)["runs"]}, {"cleanup"})
        self.assertEqual(self.raw("/history?area=nothing", anna)[0], 404)
        for a, atteso in (("storage", 404), ("cleanup", 200), ("scripts", 200)):
            self.assertEqual((self.raw(f"/history/runs/{self.runs[a]}/log", capo)[0], self.raw(f"/history/runs/{self.runs[a]}/log", anna)[0]), (200, atteso), a)
        self.assertEqual(self.raw("/history/runs/99999/log", anna)[0], 404)
        # A scan answers with the area: who does not see it cannot ask for one either.
        self.assertEqual(self.call("POST", "/areas/storage/scan", {}, anna)[0], 403)
        self.assertEqual(self.call("POST", "/areas/cleanup/scan", {}, anna)[0], 200)

    def test_the_limit_counts_the_runs_that_are_shown(self):
        self.on()
        anna = self.person("anna", permessi=without("storage"))
        for _ in range(12):
            n = self.agent.store.open_run(self.agent.machine_id, "storage.volume_report", "manual")
            self.agent.store.close_run(n, "ok", "", 0, "")
        self.assertEqual(len(self.get("/history?limit=5", anna)["runs"]), 5)
        self.assertEqual(len(self.get("/dashboard", anna)["runs"]), 9)

    def test_the_scan_of_everything_answers_with_what_is_seen(self):
        self.on()
        anna = self.person("anna", permessi=without("storage"))
        with mock.patch.object(self.agent, "_scan"):
            stato, d, _ = self.call("POST", "/scan", {}, anna)
        self.assertEqual((stato, "storage" in d["scores"]), (200, False))

    def test_the_runs_of_this_session(self):
        capo = self.on()
        anna = self.person("anna", permessi=without("storage"))
        aiuto = self.person("aiuto", permessi=without("storage", tranne=("run.storage.report",)))
        nascosta, mista, sua = self.job(report("storage")), self.job(report("cleanup"), report("storage")), self.job(report("cleanup"))
        self.assertEqual({j["id"] for j in self.get("/activity", capo)["jobs"]}, {nascosta, mista, sua})
        self.assertEqual({j["id"] for j in self.get("/activity", anna)["jobs"]}, {sua})
        self.assertEqual([self.raw(f"/runs/{j}", anna)[0] for j in (nascosta, mista, sua)], [404, 404, 200])
        # Who may run a tool must be able to follow it: its output is in front of them, the one kept in History is not.
        self.assertEqual(self.raw(f"/runs/{nascosta}", aiuto)[0], 200)
        self.assertEqual(self.raw(f"/history/runs/{self.runs['storage']}/log", aiuto)[0], 404)

    def test_what_is_running_now(self):
        self.on()
        anna = self.person("anna", permessi=without("storage"))
        n = self.job(report("storage"))
        self.agent.jobs._jobs[n].active, self.agent.jobs.current_id = True, n
        with mock.patch.object(type(self.agent.jobs), "busy", new=True):
            self.assertEqual(self.get("/runs/current", anna), {"id": None, "active": True})
            a = self.get("/activity", anna)
            self.assertEqual((a["jobs"], a["progress"], a["run_active"]), ([], [], True))
        self.agent.jobs._jobs[n].active = False
        with mock.patch.object(type(self.agent), "progress", return_value=[{"id": "mover", "page": "#/storage?tab=move"}, {"id": "s", "page": "#/activity"}]):
            self.assertEqual([v["id"] for v in self.get("/activity", anna)["progress"]], ["s"])

    def test_goals_boost_and_other_summaries(self):
        capo = self.on()
        anna = self.person("anna", permessi=without("storage", "startup"))
        for chi, tutto in ((capo, True), (anna, False)):
            obiettivi = {g["metric"]: g["current"] for g in self.get("/plus/goals", chi)["goals"]}
            self.assertEqual("area:storage" in obiettivi, tutto)
            self.assertEqual((obiettivi["open_issues"], obiettivi["area:cleanup"]), (9 if tutto else 7, SCORES["cleanup"]))
            b = self.get("/boost", chi)
            self.assertEqual({"trim", "pagefile", "startup", "edge"} & {v["id"] for v in b["items"]}, {"trim", "pagefile", "startup", "edge"} if tutto else set())
            self.assertEqual((b["metrics"]["startup"], len(b["items"])), (3, 10) if tutto else (None, 6))
            questo = self.get("/fleet", chi)["this_pc"]
            self.assertEqual(("storage" in questo["scores"], questo["open_issues"]), (tutto, 9 if tutto else 7))
            riassunto = self.agent._assistant_kit(self.agent.accounts.session(chi))._summary()
            self.assertEqual((mark("storage") in json.dumps(riassunto), "storage" in riassunto["scores"]), (tutto, tutto))
        self.assertEqual(len(self.get("/boost", capo)["items"]), 10)  # the answer kept for half an hour is not cut for everybody

    def test_the_package_for_support_and_the_report(self):
        capo = self.on()
        anna = self.person("anna", permessi=without("storage"))
        for chi, tutto in ((capo, True), (anna, False)):
            stato, corpo = self.raw("/plus/diagnostic.zip", chi)
            self.assertEqual(stato, 200)
            with zipfile.ZipFile(io.BytesIO(corpo)) as z:
                testo = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
            self.assertEqual((mark("storage") in testo, mark("cleanup") in testo), (tutto, True))
        a = self.agent
        with mock.patch("wmm.agent.updatepolicy.compliance", return_value={"pending": [1, 2], "critical": 0, "days_since_last": 3}):
            intero = pdfreport.collect(a.data_dir, a.store, a.machine_id)
            parte = pdfreport.collect(a.data_dir, a.store, a.machine_id, see=lambda area: area not in ("storage", "updates"))
            self.assertEqual((len(intero["areas"]), len(parte["areas"]), intero["runs"]["total"], parte["runs"]["total"]), (9, 7, 10, 8))
            self.assertEqual((intero["updates"]["pending"], parte["updates"]), (2, None))
            self.assertTrue(pdfreport.build(parte).startswith(b"%PDF"))
            with mock.patch("wmm.server.enterprise_api.pdfreport.collect", side_effect=pdfreport.collect) as raccolta:
                self.assertEqual(self.raw("/reports/executive.pdf", anna)[0], 200)
            self.assertEqual([raccolta.call_args.kwargs["see"](x) for x in ("storage", "cleanup")], [False, True])

    def test_the_digest_leaves_out_what_it_cannot_say(self):
        """A zero would read as "nothing happened": the line of a hidden area is not there."""
        capo = self.on()
        anna = self.person("anna", permessi=without("network", "security", "integrity"))
        for chi, tutto in ((capo, True), (anna, False)):
            d = self.get("/digest", chi)
            self.assertEqual((d["partial"], [d["data"][k] is None for k in ("outages", "drift", "bsod")]), (not tutto, [not tutto] * 3))
            self.assertEqual([digest.TEXT[d["lang"]][k] in d["text"] for k in ("outages", "drift", "bsod")], [tutto] * 3)
            self.assertEqual(len(d["data"]["scores"]), 9 if tutto else 6)

    def test_a_token_sees_no_more_than_its_scopes(self):
        capo = self.on()
        conti = self.agent.accounts
        for ambiti, aree in (([], 9), (["view.dashboard", "view.cleanup"], 1)):
            t = governance.create_token(conti, conti.session(capo), f"token {aree}", ambiti)["token"]
            stato, d, _ = self.request("GET", "/api/v1/dashboard", token=False, headers={"Authorization": f"Bearer {t}"})
            self.assertEqual((stato, len(d["scanned"])), (200, aree))


class BuiltIn(Base):
    """The roles that come with the console, and a PC without accounts, read exactly what they read before."""

    def _same(self, d: dict) -> dict:
        return {k: v for k, v in d.items() if k not in ("live", "agents_waiting")}  # the state of this moment, and the number beside another page

    def test_nothing_changes_for_them(self):
        prima = {via: self._same(self.get(via)) for via in ("/dashboard", "/history?limit=500")}
        self.assertEqual((len(prima["/dashboard"]["scanned"]), len(prima["/history?limit=500"]["runs"])), (9, 10))
        capo = self.on()
        csv = self.raw("/export/all.csv", capo)[1]
        for ruolo, r in accounts.BUILTIN.items():
            chi = capo if ruolo == "admin" else self.person("u-" + ruolo, ruolo)
            for via, atteso in prima.items():
                self.assertEqual(self._same(self.get(via, chi)), atteso, (ruolo, via))
            self.assertEqual(self.raw(f"/history/runs/{self.runs['storage']}/log", chi)[0], 200, ruolo)
            if "view.recommendations" in r["permissions"]:
                self.assertEqual(len(self.get("/recommendations", chi)["items"]), 9)
            if "export.data" in r["permissions"]:
                self.assertEqual(self.raw("/export/all.csv", chi)[1], csv)
                self.assertEqual(len(self.get("/export/all.json", chi)["areas"]), 9)
                self.assertEqual(self.raw("/export/storage.csv", chi)[0], 200)

    def test_the_auditor_reads_the_results_of_everything(self):
        """It opens no page of an area, and its purpose is reading History and the reports of all of them. A copy is a custom role like any other."""
        self.on()
        conti = self.agent.accounts
        copia = conti.copy_role("auditor", "Second auditor")
        for nome, ruolo, vede in (("rita", "auditor", True), ("rosa", copia["id"], False)):
            chi = self.person(nome, ruolo)
            vista = routes227.sees(conti.session(chi))
            self.assertEqual({vista(a) for a in actions.AREAS}, {vede})
            self.assertEqual(self.raw("/areas/storage", chi)[0], 403)
            self.assertEqual(self.get("/dashboard", chi)["partial"], not vede)


class SavedArea(Base):
    """2.28.2: the last scan of an area as a report needs it, for who may know the results and not open the page: the Auditor."""

    def test_the_auditor_reads_the_last_scan_of_every_area(self):
        capo = self.on()
        rita = self.person("rita", "auditor")
        for a in actions.AREAS:
            d = self.get(f"/areas/{a}/saved", rita)
            self.assertEqual((d["area"], d["score"], d["recommendations"][0]["title"]), (a, SCORES[a], f"Improve {mark(a)}"))
            pagina = self.get(f"/areas/{a}", capo)
            pagina.pop("actions")  # the tools are of the page, a report does not list them
            self.assertEqual(d, pagina)

    def test_it_never_starts_a_scan(self):
        """The page of an area that was never scanned scans it; the Auditor may not start a scan, and a report does not do it on the sly."""
        self.on()
        rita = self.person("rita", "auditor")
        with self.agent.store._db() as db:
            db.execute("DELETE FROM scans WHERE area = 'network'")
        with mock.patch.object(type(self.agent), "scan", side_effect=AssertionError("a scan started")):
            self.assertEqual(self.raw("/areas/network/saved", rita)[0], 404)
            self.assertEqual(self.raw("/areas/nothing/saved", rita)[0], 404)
            self.assertEqual(self.raw("/areas/storage", rita)[0], 403)
            self.assertEqual(self.call("POST", "/areas/storage/scan", {}, rita)[0], 403)

    def test_the_others_get_no_more_than_before(self):
        self.on()
        conti = self.agent.accounts
        anna, bruno = self.person("anna", permessi=without("storage")), self.person("bruno", permessi=["view.dashboard", "view.cleanup"])
        rosa = self.person("rosa", conti.copy_role("auditor", "Second auditor")["id"])
        for chi, area, atteso in ((anna, "storage", 403), (anna, "cleanup", 200), (rosa, "cleanup", 403), (bruno, "cleanup", 403)):
            stato, corpo = self.raw(f"/areas/{area}/saved", chi)
            self.assertEqual(stato, atteso, (area, corpo[:200]))
            self.assertEqual(mark(area).encode() in corpo, atteso == 200)
        self.assertEqual(self.raw("/areas/storage/saved")[0], 401)
        rita = conti.session(self.person("rita", "auditor"))
        for ambiti, atteso in ((["view.history"], 403), (["view.reports"], 200)):  # a token of the Auditor stays inside its scopes
            t = governance.create_token(conti, rita, "t" + ambiti[0], ambiti)["token"]
            self.assertEqual(self.request("GET", "/api/v1/areas/storage/saved", token=False, headers={"Authorization": f"Bearer {t}"})[0], atteso)

    def test_without_accounts(self):
        self.assertEqual(self.get("/areas/storage/saved")["score"], SCORES["storage"])


class Rules(unittest.TestCase):
    def test_the_area_of_an_action(self):
        vede = lambda a: a != "storage"  # noqa: E731
        self.assertEqual([areas.visible(i, vede) for i in ("storage.wer", "cleanup.temp", "scripts.run", "custom.x", "playbook:quick", "")], [False, True, True, True, True, True])
        self.assertEqual(areas.hidden(vede), ["storage"])
        for a in actions.CATALOG.values():
            self.assertEqual(a.area, a.id.split(".")[0])  # `visible` and the column of the runs read it from the name

    def test_every_check_of_boost_has_an_area(self):
        voci = boost.analyze(None, None, 5, dict(STATE))["items"]
        self.assertEqual({v["id"] for v in voci}, set(boost.AREA))
        for v in voci:
            for azione in v["actions"]:
                self.assertEqual(azione.split(".")[0], boost.AREA[v["id"]])
