"""Rounds and proposals in wmm.db. A proposal is in one of these states:
waiting     a person decides
postponed   the agent would do it, but not at that moment
approved    it is running, started by a person or by the agent (`decided_by` says who)
done, failed, refused, expired (no longer true)
There is at most one open proposal for each action: a new round updates it."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from ..store import Store
from .observe import Proposal

OPEN = ("waiting", "postponed", "approved")
STATES = OPEN + ("done", "failed", "refused", "expired")
REFUSED_DAYS = 30
ASKED_DAYS = 7      # an answer to something asked for in the chat
GRACE_SECONDS = 60  # between the yes of a person and the first line of the run
AGENT, BY_HAND = "agent", "hand"  # in `decided_by`, besides the name of a person
FIELDS = "id, action_id, agent, state, created, updated, why, template, figures, held, round_id, after_run, run_id, decided, decided_by, taken"


def _marks(valori) -> str:
    return ", ".join("?" * len(valori))


def _row(r) -> dict:
    d = dict(r)
    for nome, vuoto in (("figures", {}), ("held", [])):
        try:
            d[nome] = json.loads(d[nome])
        except ValueError:
            d[nome] = vuoto
    return d


class Ledger:
    def __init__(self, store: Store, machine_id: str):
        self.store, self.machine_id = store, machine_id

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    # ---------- rounds ----------

    def open_round(self, origin: str, agents: Iterable[str]) -> int:
        with self.store._db() as db:
            return int(db.execute("INSERT INTO agent_rounds (machine_id, origin, agents, started) VALUES (?, ?, ?, ?)",
                                  (self.machine_id, origin, ",".join(agents), self._now())).lastrowid or 0)

    def close_round(self, ident: int, status: str, summary: dict) -> None:
        with self.store._db() as db:
            db.execute("UPDATE agent_rounds SET finished = ?, status = ?, summary = ? WHERE id = ?", (self._now(), status, json.dumps(summary, ensure_ascii=False), ident))

    def close_interrupted(self) -> int:
        """Rounds left open by a console that closed: whoever calls this holds the lock of the rounds."""
        with self.store._db() as db:
            return db.execute("UPDATE agent_rounds SET status = 'interrupted', finished = ? WHERE machine_id = ? AND status = 'running'", (self._now(), self.machine_id)).rowcount

    def _rounds(self, dove: str, *valori) -> List[dict]:
        with self.store._db() as db:
            righe = db.execute(f"SELECT id, origin, agents, started, finished, status, summary FROM agent_rounds WHERE machine_id = ? {dove}", (self.machine_id, *valori)).fetchall()
        return [dict(r, agents=[a for a in r["agents"].split(",") if a], summary=json.loads(r["summary"] or "{}")) for r in righe]

    def last_round(self) -> Optional[dict]:
        return next(iter(self._rounds("ORDER BY id DESC LIMIT 1")), None)

    def round(self, ident: int) -> Optional[dict]:
        return next(iter(self._rounds("AND id = ?", ident)), None)

    def rounds_since(self, since: str) -> List[dict]:
        return self._rounds("AND started >= ? ORDER BY id DESC", since)

    # ---------- proposals ----------

    def _last_run(self, db) -> int:
        return int(db.execute("SELECT COALESCE(MAX(id), 0) FROM runs WHERE machine_id = ?", (self.machine_id,)).fetchone()[0])

    def put(self, p: Proposal, state: str, held: List[str], round_id: Optional[int]) -> int:
        """Writes a proposal, or brings up to date the one still open for the same action; one already answered yes stays as it is."""
        dati = (state, self._now(), p.why, p.template, json.dumps(p.values, ensure_ascii=False), json.dumps(held), round_id)
        with self.store._db() as db:
            vecchia = db.execute(f"SELECT id, state FROM agent_proposals WHERE machine_id = ? AND action_id = ? AND state IN ({_marks(OPEN)})",
                                 (self.machine_id, p.action_id, *OPEN)).fetchone()
            if vecchia and vecchia["state"] == "approved":
                return int(vecchia["id"])
            if vecchia:
                db.execute("UPDATE agent_proposals SET state = ?, updated = ?, why = ?, template = ?, figures = ?, held = ?, round_id = ?, after_run = ? WHERE id = ?",
                           (*dati, self._last_run(db), vecchia["id"]))
                return int(vecchia["id"])
            return int(db.execute("INSERT INTO agent_proposals (state, updated, why, template, figures, held, round_id, machine_id, action_id, agent, created, after_run) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (*dati, self.machine_id, p.action_id, p.agent, self._now(), self._last_run(db))).lastrowid or 0)

    def mark(self, ident: int, state: str, held: Optional[List[str]] = None, by: Optional[str] = None, run_id: Optional[int] = None, only: Iterable[str] = STATES, taken: Optional[str] = None) -> bool:
        with self.store._db() as db:
            campi: List[str] = ["state = ?", "updated = ?"]
            valori: List[object] = [state, self._now()]
            if held is not None:
                campi, valori = campi + ["held = ?"], valori + [json.dumps(held)]
            if by is not None:
                campi, valori = campi + ["decided_by = ?", "decided = ?"], valori + [by, self._now()]
            if state == "approved":
                campi, valori = campi + ["after_run = ?"], valori + [self._last_run(db)]
            if run_id is not None:
                campi, valori = campi + ["run_id = ?"], valori + [run_id]
            if taken is not None:
                campi, valori = campi + ["taken = ?"], valori + [taken]
            da = tuple(only)
            return db.execute(f"UPDATE agent_proposals SET {', '.join(campi)} WHERE id = ? AND state IN ({_marks(da)})", (*valori, ident, *da)).rowcount == 1

    def claim(self, ident: int, state: str, held: Optional[List[str]] = None, by: Optional[str] = None) -> bool:
        """Like mark, but only while the proposal waits for an answer: of a person and an agent, the first one counts.
        False when it came too late."""
        return self.mark(ident, state, held, by, only=("waiting", "postponed"))

    def taken_back(self, run_id: int, by: str) -> None:
        """Somebody put back what an action of the agents changed: the register says who."""
        with self.store._db() as db:
            db.execute("UPDATE agent_proposals SET taken = ? WHERE machine_id = ? AND run_id = ?", (by, self.machine_id, run_id))

    def get(self, ident: int) -> Optional[dict]:
        with self.store._db() as db:
            r = db.execute(f"SELECT {FIELDS} FROM agent_proposals WHERE machine_id = ? AND id = ?", (self.machine_id, ident)).fetchone()
        return _row(r) if r else None

    def items(self, states: Iterable[str], limit: int = 200) -> List[dict]:
        stati = tuple(states)
        with self.store._db() as db:
            righe = db.execute(f"SELECT {FIELDS} FROM agent_proposals WHERE machine_id = ? AND state IN ({_marks(stati)}) ORDER BY updated DESC, id DESC LIMIT ?",
                               (self.machine_id, *stati, limit)).fetchall()
        return [_row(r) for r in righe]

    def ask(self, p: Proposal, held: List[str]) -> int:
        """A proposal asked for in the chat: it belongs to no round. The one still open for the same action is good as it is."""
        for gia in self.items(OPEN):
            if gia["action_id"] == p.action_id:
                return int(gia["id"])
        return self.put(p, "waiting", held, None)

    def expire(self, agents: Iterable[str], still_true: Iterable[str]) -> int:
        """What an agent no longer sees is no longer proposed; what a person asked for in the chat waits some days."""
        vere, chi, limite = set(still_true), set(agents), (datetime.now() - timedelta(days=ASKED_DAYS)).isoformat(timespec="seconds")
        fuori = [p["id"] for p in self.items(("waiting", "postponed"))
                 if (p["agent"] in chi and p["action_id"] not in vere and p["round_id"] is not None) or (p["round_id"] is None and p["updated"] < limite)]
        for ident in fuori:
            self.mark(ident, "expired")
        return len(fuori)

    def refused(self, adesso: Optional[datetime] = None) -> Dict[str, dict]:
        """The actions a person said no to, with the day the agent may ask again."""
        limite = ((adesso or datetime.now()) - timedelta(days=REFUSED_DAYS)).isoformat(timespec="seconds")
        fuori: Dict[str, dict] = {}
        for p in self.items(("refused",)):
            if (p["decided"] or "") > limite and p["action_id"] not in fuori:
                fuori[p["action_id"]] = dict(p, until=(datetime.fromisoformat(p["decided"]) + timedelta(days=REFUSED_DAYS)).isoformat(timespec="seconds"))
        return fuori

    def settle(self, runs: Dict[str, dict], busy: bool) -> List[dict]:
        """Closes what has run in the meantime, also by hand; what says it is running and is not goes back to wait.
        `runs` is the last run of each action. Returns the proposals whose run failed."""
        fallite = []
        poco_fa = (datetime.now() - timedelta(seconds=GRACE_SECONDS)).isoformat(timespec="seconds")
        for p in self.items(OPEN):
            r = runs.get(p["action_id"])
            nuova = r is not None and r["id"] > p["after_run"]
            if nuova and r["status"] in ("ok", "warning", "error", "preview"):  # type: ignore[index]
                self.mark(p["id"], "failed" if r["status"] == "error" else "done", by=None if p["state"] == "approved" else BY_HAND, run_id=r["id"])  # type: ignore[index]
                fallite += [p] if r["status"] == "error" else []  # type: ignore[index]
            elif p["state"] == "approved" and not busy and p["updated"] < poco_fa and not (nuova and r["status"] == "running"):  # type: ignore[index]
                self.mark(p["id"], "waiting", held=[])
        return fallite

    def of_runs(self, ids: Iterable[int]) -> Dict[int, dict]:
        """{run: the proposal it comes from}, for History."""
        lista = [int(i) for i in ids]
        if not lista:
            return {}
        with self.store._db() as db:
            righe = db.execute(f"SELECT {FIELDS} FROM agent_proposals WHERE run_id IN ({_marks(lista)})", lista).fetchall()
        return {r["run_id"]: _row(r) for r in righe}
