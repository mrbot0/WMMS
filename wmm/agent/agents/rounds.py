"""A round from start to end: read the areas of the agents that are on (each area once, some together), propose, put in order, decide what may
start alone, run it one action at a time and look at the result of each one; then look again where an action opened the way to the next one.
Also what the page shows, and the answers of the person."""
from __future__ import annotations

import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from .. import actions, appsettings, exact, notify, undo, verify
from ..jobs import JobManager, ProcessLock, RunInProgress
from ..store import Store
from . import AGENTS, coordinator, gains, ledger, observe, playbook, register, state, supervisor
from .observe import Proposal
from .roster import ROSTER, TEAM

IDLE_MINUTES = 10       # the daily round waits until nobody has used the PC for this long
EVERY_HOURS = 20        # once a day, whatever the hour of yesterday
RETRY_HOURS = 1         # what was put off is tried again
ALERT_GAP_MINUTES = 15  # between a round and the next one started by an alert
READERS = 3             # areas read at the same time: more would slow down the PC they are looking at
LOOKS = 3               # in one round: after acting, the agents look again at most twice
LONGEST_FIRST = ("updates", "cleanup", "startup", "network", "security", "storage", "services", "performance", "integrity")
# Windows takes up to four minutes to search for updates: a search of a few hours ago is still good, and who needs it goes last.
SLOW = frozenset({"updates"})
KEEP_MINUTES = {"updates": 12 * 60}
KEEP_MINUTES_BY_HAND = 60
MEMORY_DAYS = 365       # how far back the agents look to know what an action brings on this PC


class AgentsError(Exception):
    """The agents cannot do it now: the text says why."""


@dataclass(frozen=True)
class Reading:
    """What an area says now, shared by the agents that read it."""
    facts: dict
    advice: Dict[str, str]  # {recommendation: reason}
    warning: str            # what could not be read; then nothing old is taken away


@dataclass
class Effort:
    """What a round has already done: the limits are of the whole round, not of each look."""
    done: List[str] = field(default_factory=list)
    minutes: float = 0.0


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
        esito: dict = {"agents": agents, "done": [], "failed": [], "waiting": 0, "postponed": 0, "unread": {}, "broken": {}, "dropped": [], "looks": 0, "reused": []}
        ident, stato = 0, "error"
        try:
            ident = self.ledger.open_round(origin, agents)
            if origin == "daily":
                state.change(self.data_dir, lambda d: d.update(last_daily=datetime.now().isoformat(timespec="seconds")))
            elif origin == "retry":
                state.change(self.data_dir, lambda d: d.update(last_retry=datetime.now().isoformat(timespec="seconds")))
            state.change(self.data_dir, lambda d: [d["wake"].pop(a, None) for a in agents])  # type: ignore[arg-type,return-value]
            self._round(ident, agents, esito, origin)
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

    def _round(self, ident: int, agents: List[str], esito: dict, origin: str = "manual") -> None:
        """The areas are read a few at a time. The agents that do not need the slow ones act as soon as theirs are ready."""
        self.settle()
        letture: Dict[str, Reading] = {}
        fatto = Effort()
        veloci = [x for x in agents if not SLOW & set(TEAM[x].areas)]
        aree = [a for a in LONGEST_FIRST if any(a in TEAM[x].areas for x in agents)]
        with ThreadPoolExecutor(READERS, thread_name_prefix="wmm-agents-read") as lettori:
            letti = {lettori.submit(self._read_one, a, origin): a for a in aree}
            for chi in (veloci, [x for x in agents if x not in veloci]):
                sue = {f for f, a in letti.items() if any(a in TEAM[x].areas for x in chi)}
                if not self._collect(sue, letti, letture, esito):
                    return
                if chi:
                    self._looks(ident, chi, letture, esito, fatto)
        aperte = self.ledger.items(("waiting", "postponed"))
        esito["waiting"], esito["postponed"] = (sum(p["state"] == s for p in aperte) for s in ("waiting", "postponed"))

    def _read_one(self, area: str, origin: str) -> Optional[Tuple[Reading, bool]]:
        """The reading of an area, and whether it comes from a scan of a few hours ago; nothing when the agents were turned off meanwhile."""
        if not state.load(self.data_dir)["on"]:
            return None
        minuti = (KEEP_MINUTES_BY_HAND if origin == "manual" else KEEP_MINUTES[area]) if area in KEEP_MINUTES else 0
        ultima = self.store.last_scan(self.machine_id, area) if minuti and self.fresh(area, minuti) else None
        buona = ultima is not None and not ultima["data"].get("errors")
        return self.read(area, minuti if buona else 0), buona

    def _collect(self, mancano: set, letti: dict, letture: Dict[str, Reading], esito: dict) -> bool:
        """Waits for these areas. False when somebody turned the agents off."""
        while mancano:
            finite = [f for f in letti if f.done()]
            prossima = next((letti[f] for f in letti if f in mancano and not f.done()), "")
            self._step("read", area=prossima, done=len(finite), total=len(letti))
            pronte, mancano = wait(mancano, return_when=FIRST_COMPLETED)
            for f in pronte:
                area = letti[f]
                try:
                    trovato = f.result()
                except Exception as errore:
                    esito["unread"][area] = str(errore) or type(errore).__name__
                    continue
                if trovato is None:
                    return False
                letture[area], riusata = trovato
                if letture[area].warning:
                    esito["unread"][area] = letture[area].warning
                esito["reused"] += [area] if riusata else []
        return state.load(self.data_dir)["on"]

    def _looks(self, ident: int, agents: List[str], letture: Dict[str, Reading], esito: dict, fatto: Effort) -> None:
        """The agents propose and act; where an action opened the way to another one, they look again, without waiting for tomorrow."""
        apre = playbook.opens()
        chi = agents
        for _ in range(LOOKS):
            esito["looks"] += 1
            nuove = [a for a in self._plan(ident, chi, letture, esito, fatto) if a in apre]
            toccate = {actions.CATALOG[a].area for a in nuove}
            chi = [x for x in agents if toccate & set(TEAM[x].areas)]
            if not chi or not state.load(self.data_dir)["on"]:
                return
            for area in toccate & set(letture):
                self._step("again", area=area)
                try:
                    letture[area] = self.read(area)
                except Exception:  # it was read a few minutes ago: what follows from it waits for the next round
                    return

    def _plan(self, ident: int, agents: List[str], letture: Dict[str, Reading], esito: dict, fatto: Effort) -> List[str]:
        """One look: the proposals of these agents in order, and what may start alone. Returns what was done."""
        self._step("think")
        proposte: List[Proposal] = []
        letto_bene: List[str] = []
        controlli = observe.read_checks(sorted({a for x in agents for a in self._to_check(x)}))
        for agente in agents:
            if not any(a in letture for a in TEAM[agente].areas):
                continue
            try:
                proposte += self.propose(agente, letture, controlli)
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
        vale = gains.worth(self._past())
        ordine, fuori = coordinator.arrange([p for p in proposte if p.action_id not in zitte], runs, adesso, alone=lambda p: not ferme[p.action_id], gain=lambda a: vale.get(a, 0.0), done=fatto.done)
        gia = {x["action_id"] for x in esito["dropped"]}
        esito["dropped"] += [{"action_id": p.action_id, "why": codice, "other": altra} for p, codice, altra in fuori if p.action_id not in gia]
        subito, dopo = coordinator.limit([p for p in ordine if not ferme[p.action_id]], self.jobs._expected_minutes, len(fatto.done), fatto.minutes)
        for p in dopo:
            ferme[p.action_id] = ["limit"]
        numeri = {p.action_id: self.ledger.put(p, self._held_state(ferme[p.action_id]), ferme[p.action_id], ident) for p in ordine}
        self.ledger.expire(letto_bene, [p.action_id for p in ordine])
        prima = len(esito["done"])
        for p in subito:
            inizio, conto = time.monotonic(), len(esito["done"]) + len(esito["failed"])
            self._alone(p, numeri[p.action_id], esito)
            if len(esito["done"]) + len(esito["failed"]) > conto:
                fatto.done.append(p.action_id)
                fatto.minutes += (time.monotonic() - inizio) / 60
        return [x["action_id"] for x in esito["done"][prima:] if not x["undone"]]

    @staticmethod
    def _held_state(motivi: List[str]) -> str:
        return "postponed" if motivi and all(m in supervisor.TEMPORARY for m in motivi) else "waiting"

    def _step(self, passo: str, **altro: Any) -> None:
        if self.running is not None:
            self.running = dict(dict(self.running, area="", agent="", action="", done=0, total=0), step=passo, **altro)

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

    def _to_check(self, agent: str) -> List[str]:
        """The actions of an agent that begin with a check, without those the person does not want."""
        try:
            voci = playbook.load(agent).entries
        except playbook.PlaybookError:
            return []
        spente = {a for a, v in state.load(self.data_dir)["entries"].items() if v == "off"}
        return [a for a, v in voci.items() if a not in spente and any("check" in c for c in v.when)]

    def _past(self) -> List[dict]:
        """What the agents did alone or with a yes, the newest first: what an action brings on this PC."""
        return self.store.runs_since(self.machine_id, "agent", (datetime.now() - timedelta(days=MEMORY_DAYS)).isoformat(timespec="seconds"))

    def propose(self, agent: str, letture: Dict[str, Reading], controlli: Optional[Dict[str, Optional[bool]]] = None) -> List[Proposal]:
        """What an agent proposes now, from the areas already read; `controlli`: the checks, when they were read for everybody."""
        libro = playbook.load(agent)
        sue = [letture[a] for a in TEAM[agent].areas if a in letture]
        fatti = {k: v for r in sue for k, v in r.facts.items()}
        consigli = {k: v for r in sue for k, v in r.advice.items()}
        spente = {a for a, v in state.load(self.data_dir)["entries"].items() if v == "off"}
        if controlli is None:
            controlli = observe.read_checks(self._to_check(agent))
        proposte = observe.proposals(libro, fatti, consigli, controlli, self._runs(), datetime.now(), personal=not observe.as_system(), rest=gains.rest(self._past()))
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
                                    approval_levels=list(app.get("approval_levels") or []), window_open=appsettings.in_window(app["maint_window"]), reason=bool(app["require_reason"]))

    def _of(self, s: supervisor.Situation, agent: str) -> supervisor.Situation:
        d = state.load(self.data_dir)
        s.mode, s.stopped = d["modes"][agent] if d["on"] else "off", agent in d["stopped"]
        s.ask, s.worse = {a for a, v in d["entries"].items() if v == "ask"}, set(d["worse"])
        return s

    @staticmethod
    def _wrong(action_id: str, seen: bool) -> bool:
        """Whether a setting is wrong right now. `seen`: the agent has just compared this PC with its playbook, which is enough where there is no check."""
        sano = observe.read_checks([action_id]).get(action_id)
        return seen if sano is None else not sano

    def _alone(self, p: Proposal, numero: int, esito: dict, seen: bool = True) -> None:
        """One action without asking. Everything is looked at again: minutes may have passed since the plan."""
        motivi = supervisor.refusals(p.entry, self._of(self.situation(), p.agent))
        if state.load(self.data_dir)["entries"].get(p.action_id) == "off" or p.action_id in self.silent(self._runs(), datetime.now()):
            self.ledger.claim(numero, "expired")
            return
        if motivi:
            self.ledger.claim(numero, self._held_state(motivi), held=motivi)
            return
        if p.action_id in supervisor.PUT_BACK and not self._wrong(p.action_id, seen):  # a setting that is fine, or stricter, is the choice of somebody
            self.ledger.claim(numero, "waiting", held=["not_wrong"])
            return
        if not self.jobs.preview and not exact.ready(p.action_id):  # no way back, no change
            self.ledger.claim(numero, "waiting", held=["no_way_back"])
            return
        if not self.ledger.claim(numero, "approved", held=[], by=ledger.AGENT):
            return  # the person said no, or started it, while the round was going on
        self._step("run", agent=p.agent, action=p.action_id)
        try:
            r = self.jobs.run_sync([p.action_id], "agent", actions.CATALOG[p.action_id].risk != "safe")["results"][0]
        except RunInProgress:
            self.ledger.mark(numero, "postponed", held=["busy"])
            return
        if r.get("status") == "skipped":
            self.ledger.mark(numero, "waiting", held=["no_restore_point"], by="")
            return
        male = supervisor.outcome(r)
        self.ledger.mark(numero, "failed" if male == "bad" else "done", run_id=r.get("run_id"))
        peggio = (r.get("verify") or {}).get("verdict") == "worse"
        annullata = (peggio or supervisor.useless(p.action_id, r)) and self._take_back(r)
        if annullata:
            self.ledger.taken_back(r["run_id"], ledger.AGENT)
        esito["failed" if male == "bad" else "done"].append({"action_id": p.action_id, "agent": p.agent, "run_id": r.get("run_id"), "bytes_freed": r.get("bytes_freed") or 0, "undone": annullata})
        if r.get("status") == "error":
            self.doubt(p.agent, p.action_id, str(r.get("note") or ""))
        if state.record(self.data_dir, p.agent, p.action_id, male, peggio, supervisor.BAD_ENOUGH):
            notify.safe_event(self.data_dir, "agent_stopped", f"{TEAM[p.agent].name} ({TEAM[p.agent].scope}): stopped after two bad results, the last one with {actions.CATALOG[p.action_id].title}.",
                              gruppo=f"{p.agent}:{datetime.now().isoformat(timespec='minutes')}")

    def _take_back(self, r: dict) -> bool:
        if not r.get("undo_count") or not r.get("run_id"):
            return False
        if (self.store.run_undo(r["run_id"]) or {}).get("undone"):
            return True  # the settings of the runs did it already
        try:
            return bool(self.jobs.undo_run(r["run_id"])["restored"])
        except (KeyError, ValueError, RunInProgress):
            return False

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
        elif accesi and self._quiet():
            if self._hours(d["last_daily"]) >= EVERY_HOURS:
                origine, svegliati = "daily", accesi
            elif self._hours(d["last_retry"] or d["last_daily"]) >= RETRY_HOURS and self._hours(d["last_daily"]) >= RETRY_HOURS and appsettings.in_window(appsettings.load(self.data_dir)["maint_window"]):
                rimandate = {p["agent"] for p in self.ledger.items(("postponed",))}  # only who has something to finish: the others look tomorrow
                origine, svegliati = ("retry" if rimandate & set(accesi) else ""), [a for a in accesi if a in rimandate]
        if not origine:
            return None
        try:
            self.start(origine, svegliati)
        except AgentsError:
            return None
        return origine

    @staticmethod
    def _hours(da: str) -> float:
        try:
            return (datetime.now() - datetime.fromisoformat(da)).total_seconds() / 3600
        except ValueError:
            return float(EVERY_HOURS)

    @staticmethod
    def _quiet() -> bool:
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

    def register(self, days: int = register.DAYS, see: Callable[[str], bool] = lambda area: True) -> dict:
        return register.view(self, days, see)

    def to_take_back(self, round_id: int) -> List[dict]:
        return register.to_take_back(self, round_id)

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
                     description=a.description if a else "", area=a.area if a else "", warning=a.warning if a else "", undo=any(p["action_id"] in dove for dove in (undo.TOUCHES, undo.SERVICE_TOUCHES, exact.DECLARERS, supervisor.PUT_BACK)))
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
                numeri, guasto = {"entries": len(libro.entries), "on_request": len(libro.on_request), "reports": len(libro.reports), "alone": [self._short(a) for a in supervisor.alone(m.id)],
                                 "reversible": [self._short(a) for a in supervisor.alone(m.id, "reversible") if supervisor.by_nature(a)]}, ""
            except playbook.PlaybookError as errore:
                numeri, guasto = {"entries": 0, "on_request": 0, "reports": 0, "alone": [], "reversible": []}, str(errore)
            agenti.append(dict(numeri, id=m.id, name=m.name, scope=m.scope, icon=m.icon, mission=m.mission, areas=list(m.areas), mode=d["modes"][m.id], stopped=dict(fermo, action=fermo.get("action", "") if self.visible(fermo.get("action", ""), see) else "") if fermo else None, error=guasto,
                               open=sum(p["agent"] == m.id for p in aperte)))
        ora = self.running
        return {"on": d["on"], "running": dict(ora, action=ora["action"] if self.visible(ora["action"], see) else "") if ora else None, "last": self._last(see), "partial": not all(map(see, actions.AREAS)), "admin": self.admin, "preview": self.jobs.preview, "agents": agenti,
                "waiting": [p for p in aperte if p["state"] != "postponed"], "postponed": [p for p in aperte if p["state"] == "postponed"],
                "today": [p for p in fatte if (p["updated"] or "").startswith(oggi)], "recent": [p for p in fatte if not (p["updated"] or "").startswith(oggi)][:15],
                "refused": [dict(self.card(p), until=p["until"]) for p in mie(list(self.ledger.refused().values()))], "reasons": supervisor.REASONS,
                "gains": gains.summary(r for r in self.store.runs_since(self.machine_id, "agent", (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")) if r["finished"] and self.visible(r["action_id"], see)),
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
                         "alone": a in supervisor.alone(agent), "reversible": a in supervisor.alone(agent, "reversible"), "choice": d["entries"].get(a, "auto"), "worse": a in d["worse"] and self.visible(a, see)})
        return {"agent": agent, "name": TEAM[agent].name, "scope": TEAM[agent].scope, "mission": TEAM[agent].mission, "entries": voci,
                "on_request": [dict(self._short(a), why=t) for a, t in libro.on_request.items()], "reports": [self._short(a) for a in libro.reports]}
