"""A round from start to end: read the areas of the agents that are on (each area once), propose, put in order, decide what may start alone, run it one action at a
time and look at the result of each one. Also what the page shows, and the answers of the person."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from .. import actions, appsettings, notify, undo, verify
from ..jobs import JobManager, ProcessLock, RunInProgress
from ..store import Store
from . import AGENTS, coordinator, ledger, observe, playbook, state, supervisor
from .observe import Proposal
from .roster import ROSTER, TEAM

IDLE_MINUTES = 10       # the daily round waits until nobody has used the PC for this long
EVERY_HOURS = 20        # once a day, whatever the hour of yesterday
RETRY_HOURS = 1         # what was put off is tried again
ALERT_GAP_MINUTES = 15  # between a round and the next one started by an alert


class AgentsError(Exception):
    """The agents cannot do it now: the text says why."""


@dataclass(frozen=True)
class Reading:
    """What an area says now, shared by the agents that read it."""
    facts: dict
    advice: Dict[str, str]  # {recommendation: reason}
    warning: str            # what could not be read; then nothing old is taken away


class Rounds:
    """`scan` reads an area like the button of its page; `busy_with` lists what else is running on this PC."""

    def __init__(self, data_dir: Path, store: Store, machine_id: str, jobs: JobManager, scan: Callable[[str], dict], admin: bool = False,
                 busy_with: Callable[[], List[dict]] = lambda: []):
        self.data_dir, self.store, self.machine_id, self.jobs, self.scan, self.admin, self.busy_with = Path(data_dir), store, machine_id, jobs, scan, admin, busy_with
        self.ledger = ledger.Ledger(store, machine_id)
        self.running: Optional[dict] = None  # what the page shows while a round goes on
        self.doubt: Callable[[str, str, str], None] = lambda agent, action_id, error: None  # an action that failed: somebody may look it up (2.28)
        self.after: Callable[[str], None] = lambda origin: None  # the round has ended
        self._lock = threading.Lock()
        self._process_lock = ProcessLock(Path(store.path).with_suffix(".agents.lock"))
        self._last_end = 0.0
        if self._process_lock.acquire():
            try:
                self.ledger.close_interrupted()
            finally:
                self._process_lock.release()

    # ---------- a round ----------

    def start(self, origin: str, agents: Optional[Iterable[str]] = None) -> None:
        """A round in its own thread."""
        scelte = self._begin(origin, agents)
        threading.Thread(target=self._go, args=(origin, scelte), name="wmm-agents", daemon=True).start()

    def look(self, origin: str, agents: Optional[Iterable[str]] = None) -> dict:
        """The same, and wait for the end."""
        return self._go(origin, self._begin(origin, agents))

    def _begin(self, origin: str, agents: Optional[Iterable[str]]) -> List[str]:
        d = state.load(self.data_dir)
        if not d["on"]:
            raise AgentsError("The agents are off.")
        voluti = None if agents is None else set(agents)
        scelte = [a for a in AGENTS if d["modes"][a] != "off" and a not in d["stopped"] and (voluti is None or a in voluti)]
        if not scelte:
            raise AgentsError("No agent is on.")
        if not self._lock.acquire(blocking=False):
            raise AgentsError("The agents are already looking.")
        if not self._process_lock.acquire():
            self._lock.release()
            raise AgentsError("The agents are already looking.")
        self.running = {"origin": origin, "agents": scelte, "started": datetime.now().isoformat(timespec="seconds"), "step": "read", "area": "", "agent": "", "action": "", "done": 0, "total": 0}
        return scelte

    def _go(self, origin: str, agents: List[str]) -> dict:
        esito: dict = {"agents": agents, "done": [], "failed": [], "waiting": 0, "postponed": 0, "unread": {}, "broken": {}, "dropped": []}
        ident, stato = 0, "error"
        try:
            ident = self.ledger.open_round(origin, agents)
            if origin == "daily":
                state.change(self.data_dir, lambda d: d.update(last_daily=datetime.now().isoformat(timespec="seconds")))
            state.change(self.data_dir, lambda d: [d["wake"].pop(a, None) for a in agents])  # type: ignore[arg-type,return-value]
            self._round(ident, agents, esito)
            stato = "ok" if state.load(self.data_dir)["on"] else "stopped"
        except Exception as errore:
            esito["error"] = f"{type(errore).__name__}: {errore}"
        finally:
            try:
                if ident:
                    self.ledger.close_round(ident, stato, esito)
            finally:
                self._last_end = time.time()
                self.running = None
                self._process_lock.release()
                self._lock.release()
        self.after(origin)
        return dict(esito, status=stato)

    def _round(self, ident: int, agents: List[str], esito: dict) -> None:
        self.settle()
        proposte: List[Proposal] = []
        letto_bene: List[str] = []
        letture: Dict[str, Reading] = {}
        aree = [a for a in actions.AREAS if any(a in TEAM[x].areas for x in agents)]
        for numero, area in enumerate(aree):
            self._step("read", area=area, done=numero, total=len(aree))
            if not state.load(self.data_dir)["on"]:
                return
            try:
                letture[area] = self.read(area)
            except Exception as errore:
                esito["unread"][area] = str(errore) or type(errore).__name__
                continue
            if letture[area].warning:
                esito["unread"][area] = letture[area].warning
        for agente in agents:
            self._step("think", agent=agente)
            if not any(a in letture for a in TEAM[agente].areas):
                continue
            try:
                proposte += self.propose(agente, letture)
            except playbook.PlaybookError as errore:
                esito["broken"][agente] = str(errore)
                continue
            if all(a in letture and not letture[a].warning for a in TEAM[agente].areas):
                letto_bene.append(agente)
        self._step("plan")
        s = self.situation()
        ferme = {p.action_id: supervisor.refusals(p.entry, self._of(s, p.agent)) for p in proposte}
        runs, adesso = self._runs(), datetime.now()
        zitte = self.silent(runs, adesso)
        ordine, fuori = coordinator.arrange([p for p in proposte if p.action_id not in zitte], runs, adesso, alone=lambda p: not ferme[p.action_id])
        esito["dropped"] = [{"action_id": p.action_id, "why": codice, "other": altra} for p, codice, altra in fuori]
        subito, dopo = coordinator.limit([p for p in ordine if not ferme[p.action_id]], self.jobs._expected_minutes)
        for p in dopo:
            ferme[p.action_id] = ["limit"]
        numeri = {p.action_id: self.ledger.put(p, self._held_state(ferme[p.action_id]), ferme[p.action_id], ident) for p in ordine}
        self.ledger.expire(letto_bene, [p.action_id for p in ordine])
        for p in subito:
            self._alone(p, numeri[p.action_id], esito)
        aperte = self.ledger.items(("waiting", "postponed"))
        esito["waiting"], esito["postponed"] = (sum(p["state"] == s for p in aperte) for s in ("waiting", "postponed"))

    @staticmethod
    def _held_state(motivi: List[str]) -> str:
        return "postponed" if motivi and all(m in supervisor.TEMPORARY for m in motivi) else "waiting"

    def _step(self, passo: str, **altro: Any) -> None:
        if self.running is not None:
            self.running = dict(dict(self.running, area="", agent="", action=""), step=passo, **altro)

    def fresh(self, area: str, minutes: float) -> bool:
        """Whether an area was read in the last minutes."""
        s = self.store.last_scan(self.machine_id, area)
        return s is not None and datetime.now() - datetime.fromisoformat(s["created"]) < timedelta(minutes=minutes)

    def read(self, area: str, minutes: float = 0, may_scan: bool = True) -> Reading:
        """An area as it is now; `minutes`: a scan not older than this is good enough. Who may not scan reads the last one, however old."""
        vecchia = self.store.last_scan(self.machine_id, area) if not may_scan or self.fresh(area, minutes) else None
        if vecchia is None and not may_scan:
            raise AgentsError("nobody looked at it yet, and the role of this person cannot start a scan")
        dati = (vecchia or self.scan(area))["data"]
        return Reading(observe.facts(area, dati, observe.measure(area), self.admin), {r["id"]: r["reason"] for r in dati.get("recommendations") or []},
                       "; ".join(str(e) for e in dati.get("errors") or []))

    def propose(self, agent: str, letture: Dict[str, Reading]) -> List[Proposal]:
        """What an agent proposes now, from the areas already read."""
        libro = playbook.load(agent)
        sue = [letture[a] for a in TEAM[agent].areas if a in letture]
        fatti = {k: v for r in sue for k, v in r.facts.items()}
        consigli = {k: v for r in sue for k, v in r.advice.items()}
        spente = {a for a, v in state.load(self.data_dir)["entries"].items() if v == "off"}
        controlli = observe.read_checks(a for a, v in libro.entries.items() if a not in spente and any("check" in c for c in v.when))
        proposte = observe.proposals(libro, fatti, consigli, controlli, self._runs(), datetime.now(), personal=not observe.as_system())
        return [p for p in proposte if p.action_id not in spente]

    def _runs(self) -> Dict[str, dict]:
        return self.store.last_runs_by_action(self.machine_id)

    def silent(self, runs: Dict[str, dict], adesso: datetime) -> Set[str]:
        """No is no, for thirty days; taking back what an agent did is a no as well."""
        limite, d = adesso - timedelta(days=ledger.REFUSED_DAYS), state.load(self.data_dir)
        tolte = {a for a, r in runs.items() if r.get("undone") and a not in d["worse"] and datetime.fromisoformat(r["undone"]) > limite}
        return set(self.ledger.refused(adesso)) | tolte

    # ---------- what may start alone ----------

    def situation(self) -> supervisor.Situation:
        """This moment, which takes a while to read; _of adds what the person chose, read right before it is used."""
        app, ora = appsettings.load(self.data_dir), observe.conditions()
        occupato: Set[str] = {"network", "disk"} if ora["windows_update"] is not False else set()
        if self.jobs.busy or any(v["kind"] != "scan" for v in self.busy_with()):
            occupato = {"network", "disk"}
        return supervisor.Situation(admin=self.admin or self.jobs.preview, conditions=ora, busy=occupato,
                                    approval_levels=list(app.get("approval_levels") or []), window_open=appsettings.in_window(app["maint_window"]))

    def _of(self, s: supervisor.Situation, agent: str) -> supervisor.Situation:
        d = state.load(self.data_dir)
        s.mode, s.stopped = d["modes"][agent] if d["on"] else "off", agent in d["stopped"]
        s.ask, s.worse = {a for a, v in d["entries"].items() if v == "ask"}, set(d["worse"])
        return s

    def _alone(self, p: Proposal, numero: int, esito: dict) -> None:
        """One action without asking. Everything is looked at again: minutes may have passed since the plan."""
        motivi = supervisor.refusals(p.entry, self._of(self.situation(), p.agent))
        if state.load(self.data_dir)["entries"].get(p.action_id) == "off" or p.action_id in self.silent(self._runs(), datetime.now()):
            self.ledger.claim(numero, "expired")
            return
        if motivi:
            self.ledger.claim(numero, self._held_state(motivi), held=motivi)
            return
        if not self.ledger.claim(numero, "approved", held=[], by=ledger.AGENT):
            return  # the person said no, or started it, while the round was going on
        self._step("run", agent=p.agent, action=p.action_id)
        try:
            r = self.jobs.run_sync([p.action_id], "agent", False)["results"][0]
        except RunInProgress:
            self.ledger.mark(numero, "postponed", held=["busy"])
            return
        male = supervisor.outcome(r)
        self.ledger.mark(numero, "failed" if male == "bad" else "done", run_id=r.get("run_id"))
        peggio = (r.get("verify") or {}).get("verdict") == "worse"
        annullata = peggio and self._take_back(r)
        esito["failed" if male == "bad" else "done"].append({"action_id": p.action_id, "agent": p.agent, "run_id": r.get("run_id"), "bytes_freed": r.get("bytes_freed") or 0, "undone": annullata})
        if r.get("status") == "error":
            self.doubt(p.agent, p.action_id, str(r.get("note") or ""))
        if state.record(self.data_dir, p.agent, p.action_id, male, peggio, supervisor.BAD_ENOUGH):
            notify.safe_event(self.data_dir, "agent_stopped", f"{TEAM[p.agent].name} ({TEAM[p.agent].scope}): stopped after two bad results, the last one with {actions.CATALOG[p.action_id].title}.",
                              gruppo=f"{p.agent}:{datetime.now().isoformat(timespec='minutes')}")

    def _take_back(self, r: dict) -> bool:
        if not r.get("undo_count") or not r.get("run_id"):
            return False
        try:
            return bool(self.jobs.undo_run(r["run_id"])["restored"])
        except (KeyError, ValueError, RunInProgress):
            return False  # nothing to put back, or already done by the settings of the runs

    # ---------- when ----------

    def tick(self) -> Optional[str]:
        """Every minute: a round when an alert went out, or once a day while nobody uses the PC. Returns what it started."""
        d = state.load(self.data_dir)
        if not d["on"] or self.running or self.jobs.busy:
            return None
        accesi = [a for a in AGENTS if d["modes"][a] != "off" and a not in d["stopped"]]
        svegliati = [a for a in accesi if a in d["wake"]]
        origine = ""
        if svegliati and time.time() - self._last_end > ALERT_GAP_MINUTES * 60:
            origine = "alert"
        elif accesi and self._due(d):
            origine, svegliati = "daily", accesi
        if not origine:
            return None
        try:
            self.start(origine, svegliati)
        except AgentsError:
            return None
        return origine

    def _due(self, d: dict) -> bool:
        try:
            passate = (datetime.now() - datetime.fromisoformat(d["last_daily"])).total_seconds() / 3600
        except ValueError:
            passate = float(EVERY_HOURS)
        if passate < RETRY_HOURS:
            return False
        if passate < EVERY_HOURS and not (self.ledger.items(("postponed",), 1) and appsettings.in_window(appsettings.load(self.data_dir)["maint_window"])):
            return False
        return observe.idle_minutes() >= IDLE_MINUTES and observe.READINGS["battery"]() is False

    # ---------- the person ----------

    def stop(self) -> None:
        """Nothing else starts; the action already running reaches its end, because half a repair is worse than a whole one."""
        state.set_on(self.data_dir, False)

    def settle(self) -> None:
        runs = self._runs()
        for p in self.ledger.settle(runs, self.jobs.busy):
            self.doubt(p["agent"], p["action_id"], str(runs[p["action_id"]].get("note") or ""))

    def open_one(self, ident: int) -> dict:
        self.settle()
        p = self.ledger.get(ident)
        if p is None:
            raise KeyError(ident)
        if p["state"] not in ("waiting", "postponed"):
            raise AgentsError("This proposal is no longer open.")
        return p

    def approve(self, ident: int, avvia: Callable[[str], str], chi: str) -> str:
        """`avvia` starts the action like the console does, with the same rules; returns the id of the run."""
        p = self.open_one(ident)
        if not self.ledger.claim(ident, "approved", by=chi):
            raise AgentsError("This proposal is no longer open.")
        try:
            return avvia(p["action_id"])
        except Exception:
            self.ledger.mark(ident, p["state"], held=p["held"], by="")
            raise

    def refuse(self, ident: int, chi: str) -> None:
        self.open_one(ident)
        if not self.ledger.claim(ident, "refused", by=chi):
            raise AgentsError("This proposal is no longer open.")

    def ask_again(self, ident: int) -> None:
        """The person thinks again about a no: the next round may propose it."""
        p = self.ledger.get(ident)
        if p is None:
            raise KeyError(ident)
        if p["state"] != "refused":
            raise AgentsError("This proposal is no longer open.")
        self.ledger.mark(ident, "expired")

    # ---------- the page ----------

    def card(self, p: dict) -> dict:
        """A proposal with everything a person needs to decide."""
        a = actions.CATALOG.get(p["action_id"])
        try:
            libro: Optional[playbook.Book] = playbook.load(p["agent"])
        except playbook.PlaybookError:  # an action of an older version, or a playbook that cannot be read
            libro = None
        v = libro.entries.get(p["action_id"]) if libro else None
        fuori = {k: p[k] for k in ("id", "action_id", "agent", "state", "created", "updated", "why", "template", "figures", "held", "run_id", "decided", "decided_by")}
        fuori.update(title=a.title if a else p["action_id"], risk=a.risk if a else "", minutes=round(self.jobs._expected_minutes(a.id), 1) if a else None,
                     description=a.description if a else "", area=a.area if a else "", warning=a.warning if a else "", undo=p["action_id"] in undo.TOUCHES or p["action_id"] in undo.SERVICE_TOUCHES)
        if libro and p["action_id"] in libro.on_request:
            fuori["on_request"] = libro.on_request[p["action_id"]]
        if v:
            fuori.update({k: getattr(v, k) for k in ("goal", "benefit", "impact", "consequence", "back", "step")}, avoid=list(v.avoid))
        return fuori

    @staticmethod
    def visible(action_id: str, see: Callable[[str], bool]) -> bool:
        """Whether a person who sees some areas may know about an action of the agents."""
        a = actions.CATALOG.get(action_id)
        return see(a.area if a else "")

    def _last(self, see: Callable[[str], bool]) -> Optional[dict]:
        ultimo = self.ledger.last_round()
        if ultimo is None or all(map(see, actions.AREAS)):
            return ultimo
        s = {k: v for k, v in ultimo["summary"].items() if k not in ("waiting", "postponed")}  # they count everybody's
        for k in {"done", "failed", "dropped"} & set(s):
            s[k] = [dict(x, other="") if x.get("other") and not self.visible(x["other"], see) else x for x in s[k] if self.visible(x["action_id"], see)]
        return dict(ultimo, summary=dict(s, unread={a: t for a, t in (s.get("unread") or {}).items() if see(a)}))

    def view(self, see: Callable[[str], bool] = lambda area: True) -> dict:
        """What the page shows. `see`: the areas the person may look at; what an agent read or did in the others stays out."""
        def mie(proposte: List[dict]) -> List[dict]:
            return [p for p in proposte if self.visible(p["action_id"], see)]
        self.settle()
        d, runs = state.load(self.data_dir), self._runs()
        ordine: Callable[[dict], Any] = lambda c: (playbook.STEPS.index(c.get("step", "tune")), playbook.IMPACTS.index(c.get("impact", "none")), c["action_id"])
        aperte = sorted((self.card(p) for p in mie(self.ledger.items(("waiting", "postponed", "approved")))), key=ordine)
        oggi = datetime.now().date().isoformat()
        fatte = []
        for p in mie(self.ledger.items(("done", "failed"), 60)):
            r = runs.get(p["action_id"]) or {}
            fatte.append(dict(self.card(p), run=r if r.get("id") == p["run_id"] else None))
        agenti = []
        for m in ROSTER:
            fermo = d["stopped"].get(m.id)
            try:
                libro = playbook.load(m.id)
                numeri, guasto = {"entries": len(libro.entries), "on_request": len(libro.on_request), "reports": len(libro.reports), "alone": [self._short(a) for a in supervisor.alone(m.id)]}, ""
            except playbook.PlaybookError as errore:
                numeri, guasto = {"entries": 0, "on_request": 0, "reports": 0, "alone": []}, str(errore)
            agenti.append(dict(numeri, id=m.id, name=m.name, scope=m.scope, icon=m.icon, mission=m.mission, areas=list(m.areas), mode=d["modes"][m.id], stopped=dict(fermo, action=fermo.get("action", "") if self.visible(fermo.get("action", ""), see) else "") if fermo else None, error=guasto,
                               open=sum(p["agent"] == m.id for p in aperte)))
        ora = self.running
        return {"on": d["on"], "running": dict(ora, action=ora["action"] if self.visible(ora["action"], see) else "") if ora else None, "last": self._last(see), "partial": not all(map(see, actions.AREAS)), "admin": self.admin, "preview": self.jobs.preview, "agents": agenti,
                "waiting": [p for p in aperte if p["state"] != "postponed"], "postponed": [p for p in aperte if p["state"] == "postponed"],
                "today": [p for p in fatte if (p["updated"] or "").startswith(oggi)], "recent": [p for p in fatte if not (p["updated"] or "").startswith(oggi)][:15],
                "refused": [dict(self.card(p), until=p["until"]) for p in mie(list(self.ledger.refused().values()))], "reasons": supervisor.REASONS,
                "limits": {"actions": coordinator.MAX_ACTIONS, "minutes": coordinator.MAX_MINUTES, "refused_days": ledger.REFUSED_DAYS, "idle": IDLE_MINUTES}}

    @staticmethod
    def _short(action_id: str) -> dict:
        return {"id": action_id, "title": actions.CATALOG[action_id].title}

    def book(self, agent: str, see: Callable[[str], bool] = lambda area: True) -> dict:
        """The playbook as the console shows it: what the agent knows, what it never proposes, and what the person held back."""
        libro, d = playbook.load(agent), state.load(self.data_dir)
        voci = []
        for a, v in sorted(libro.entries.items(), key=lambda x: (playbook.STEPS.index(x[1].step), playbook.IMPACTS.index(x[1].impact), x[0])):
            c = actions.CATALOG[a]
            voci.append({"action_id": a, "title": c.title, "risk": c.risk, "minutes": c.minutes, "goal": v.goal, "step": v.step, "benefit": v.benefit, "impact": v.impact, "consequence": v.consequence,
                         "avoid": list(v.avoid), "back": v.back, "every_hours": v.every_hours, "checked": a in verify.CHECKS or a in verify.SPACE_FIXES,
                         "alone": not supervisor.by_nature(a) and v.impact in supervisor.ALONE_IMPACTS, "choice": d["entries"].get(a, "auto"), "worse": a in d["worse"] and self.visible(a, see)})
        return {"agent": agent, "name": TEAM[agent].name, "scope": TEAM[agent].scope, "mission": TEAM[agent].mission, "entries": voci,
                "on_request": [dict(self._short(a), why=t) for a, t in libro.on_request.items()], "reports": [self._short(a) for a in libro.reports]}
