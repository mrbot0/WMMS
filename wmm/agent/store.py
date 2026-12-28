"""SQLite history: scans, runs and schedules. Every record carries machine_id."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence

from . import migrations

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, area TEXT NOT NULL, created TEXT NOT NULL,
    score INTEGER NOT NULL, data_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS scans_area ON scans (machine_id, area, id);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, action_id TEXT NOT NULL, area TEXT NOT NULL,
    origin TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
    status TEXT NOT NULL DEFAULT 'running', note TEXT NOT NULL DEFAULT '',
    bytes_freed INTEGER NOT NULL DEFAULT 0, log TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS runs_machine ON runs (machine_id, id);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL,
    days TEXT NOT NULL DEFAULT '', confirmed INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL,
    last_status TEXT, last_run TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, origin TEXT NOT NULL, agents TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
    status TEXT NOT NULL DEFAULT 'running', summary TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS agent_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, action_id TEXT NOT NULL, agent TEXT NOT NULL, state TEXT NOT NULL,
    created TEXT NOT NULL, updated TEXT NOT NULL, why TEXT NOT NULL, template TEXT NOT NULL DEFAULT '', figures TEXT NOT NULL DEFAULT '{}',
    held TEXT NOT NULL DEFAULT '[]', round_id INTEGER, after_run INTEGER NOT NULL DEFAULT 0, run_id INTEGER, decided TEXT, decided_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS agent_proposals_state ON agent_proposals (machine_id, state, action_id);
CREATE INDEX IF NOT EXISTS agent_proposals_run ON agent_proposals (run_id);
CREATE TABLE IF NOT EXISTS agent_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, person TEXT NOT NULL, talk TEXT NOT NULL, side TEXT NOT NULL, agent TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL, content TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS agent_messages_talk ON agent_messages (machine_id, person, talk, id);
CREATE TABLE IF NOT EXISTS agent_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, agent TEXT NOT NULL, person TEXT NOT NULL DEFAULT '', question TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '', state TEXT NOT NULL, origin TEXT NOT NULL DEFAULT '', created TEXT NOT NULL, expires TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS agent_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id TEXT NOT NULL, agent TEXT NOT NULL, person TEXT NOT NULL, lang TEXT NOT NULL, what TEXT NOT NULL, every TEXT NOT NULL,
    created TEXT NOT NULL, next TEXT NOT NULL, last TEXT
);
"""

SETTINGS_DEFAULTS = {"technician": "", "company": "", "report_header": "", "report_footer": "", "notes": "",
                     "restore_on_start": "1", "restore_before_changes": "1", "tray": "1"}
SETTINGS_MAX_LENGTH = 500
NOTES_MAX_LENGTH = 4000
FLAG_SETTINGS = {"restore_on_start", "restore_before_changes", "tray"}  # "1" on, "0" off

RUN_FIELDS = "id, machine_id, action_id, area, origin, started, finished, status, note, bytes_freed, verify, undo_count, undone"
RUN_COLUMNS_2_6 = (("verify", "TEXT NOT NULL DEFAULT ''"), ("undo", "TEXT NOT NULL DEFAULT ''"),
                   ("undo_count", "INTEGER NOT NULL DEFAULT 0"), ("undone", "TEXT"))
SCHEDULE_FIELDS = {"action_id", "kind", "at", "days", "confirmed", "enabled", "last_status", "last_run", "delay"}


def _run_row(riga: sqlite3.Row) -> dict:
    dati = dict(riga)
    try:
        dati["verify"] = json.loads(dati["verify"]) if dati.get("verify") else None
    except ValueError:
        dati["verify"] = None
    return dati


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# Versioned steps (2.11): never edit or reorder, only append. 1.7: minutes after startup or sign-in; 2.6: the before/after
# check of a fix and the registry values it changed, for a precise undo.


def _agents_2_28(db: sqlite3.Connection) -> None:
    """The three agents of 2.27, one for each area, became twenty: each proposal goes to who knows that action now."""
    for tabella, prima, dopo in (("agent_rounds", "areas", "agents"), ("agent_proposals", "area", "agent")):
        if prima in migrations.columns(db, tabella):
            db.execute(f"ALTER TABLE {tabella} RENAME COLUMN {prima} TO {dopo}")
    from .agents import playbook
    from .agents.roster import HEIRS
    for azione, in db.execute(f"SELECT DISTINCT action_id FROM agent_proposals WHERE agent IN ({', '.join('?' * len(HEIRS))})", tuple(HEIRS)).fetchall():
        db.execute("UPDATE agent_proposals SET agent = ? WHERE action_id = ?", (playbook.owner(azione), azione))


MIGRATIONS = [migrations.add_column("schedules", "delay", "INTEGER NOT NULL DEFAULT 0")] + [migrations.add_column("runs", n, t) for n, t in RUN_COLUMNS_2_6] + [_agents_2_28, migrations.add_column("agent_proposals", "taken", "TEXT NOT NULL DEFAULT ''")]


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._db() as db:
            # Write-ahead log: a scheduled run (another process) writing History never blocks the console reading it.
            try:
                db.execute("PRAGMA journal_mode=WAL")
            except sqlite3.DatabaseError:
                pass  # a read-only or network folder keeps the default journal
        self.migration = migrations.upgrade(self.path, "wmm", SCHEMA, MIGRATIONS)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            db = sqlite3.connect(self.path, timeout=30)
            db.row_factory = sqlite3.Row
            try:
                yield db
                db.commit()
            finally:
                db.close()

    # ---------- scans ----------

    def save_scan(self, machine_id: str, area: str, score: int, data: dict) -> int:
        with self._db() as db:
            cursore = db.execute(
                "INSERT INTO scans (machine_id, area, created, score, data_json) VALUES (?, ?, ?, ?, ?)",
                (machine_id, area, now(), int(score), json.dumps(data, ensure_ascii=False)),
            )
            return int(cursore.lastrowid)

    def last_scan(self, machine_id: str, area: str) -> Optional[dict]:
        with self._db() as db:
            riga = db.execute(
                "SELECT id, area, created, score, data_json FROM scans WHERE machine_id = ? AND area = ? ORDER BY id DESC LIMIT 1",
                (machine_id, area),
            ).fetchone()
        if riga is None:
            return None
        return {"id": riga["id"], "area": riga["area"], "created": riga["created"], "score": riga["score"], "data": json.loads(riga["data_json"])}

    def scan_history(self, machine_id: str, area: str, limit: int = 120) -> List[dict]:
        """The last scans of an area with their data, oldest first (2.12: disk forecast, changes since yesterday)."""
        with self._db() as db:
            righe = db.execute(
                "SELECT id, area, created, score, data_json FROM scans WHERE machine_id = ? AND area = ? ORDER BY id DESC LIMIT ?",
                (machine_id, area, limit),
            ).fetchall()
        return [{"id": r["id"], "area": r["area"], "created": r["created"], "score": r["score"], "data": json.loads(r["data_json"])} for r in reversed(righe)]

    def scan_before(self, machine_id: str, area: str, before: str) -> Optional[dict]:
        """The last scan of an area made before a moment (ISO text)."""
        with self._db() as db:
            r = db.execute("SELECT id, area, created, score, data_json FROM scans WHERE machine_id = ? AND area = ? AND created <= ? ORDER BY id DESC LIMIT 1",
                           (machine_id, area, before)).fetchone()
        return None if r is None else {"id": r["id"], "area": r["area"], "created": r["created"], "score": r["score"], "data": json.loads(r["data_json"])}

    def trend(self, machine_id: str, area: str, limit: int = 30) -> List[dict]:
        with self._db() as db:
            righe = db.execute(
                "SELECT created, score FROM scans WHERE machine_id = ? AND area = ? ORDER BY id DESC LIMIT ?",
                (machine_id, area, limit),
            ).fetchall()
        return [dict(riga) for riga in reversed(righe)]

    # ---------- runs ----------

    def open_run(self, machine_id: str, action_id: str, origin: str) -> int:
        with self._db() as db:
            cursore = db.execute(
                "INSERT INTO runs (machine_id, action_id, area, origin, started) VALUES (?, ?, ?, ?, ?)",
                (machine_id, action_id, action_id.split(".")[0], origin, now()),
            )
            return int(cursore.lastrowid)

    def close_run(self, run_id: int, status: str, note: str, bytes_freed: int, log: str,
                  verify: Optional[dict] = None, undo: Optional[list] = None) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE runs SET finished = ?, status = ?, note = ?, bytes_freed = ?, log = ?, verify = ?, undo = ?, undo_count = ? WHERE id = ?",
                (now(), status, note, int(bytes_freed), log, json.dumps(verify, ensure_ascii=False) if verify else "",
                 json.dumps(undo, ensure_ascii=False) if undo else "", len(undo or []), run_id),
            )

    def run_undo(self, run_id: int) -> Optional[dict]:
        """The registry values a run changed (for the precise undo) and when they were put back, if they were."""
        with self._db() as db:
            riga = db.execute("SELECT id, action_id, undo, undone FROM runs WHERE id = ?", (run_id,)).fetchone()
        if riga is None:
            return None
        return {"id": riga["id"], "action_id": riga["action_id"], "entries": json.loads(riga["undo"]) if riga["undo"] else [],
                "undone": riga["undone"]}

    def mark_undone(self, run_id: int) -> None:
        with self._db() as db:
            db.execute("UPDATE runs SET undone = ? WHERE id = ?", (now(), run_id))

    def close_stale_runs(self, note: str) -> int:
        with self._db() as db:
            cursore = db.execute("UPDATE runs SET status = 'error', note = ?, finished = ? WHERE status = 'running'", (note, now()))
            return cursore.rowcount

    def prune_runs(self, machine_id: str, days: int) -> int:
        """Deletes finished runs older than `days` days; returns how many were removed."""
        limite = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        with self._db() as db:
            cursore = db.execute("DELETE FROM runs WHERE machine_id = ? AND finished IS NOT NULL AND started < ?", (machine_id, limite))
            return cursore.rowcount

    def run_action(self, run_id: int) -> Optional[str]:
        """The tool or the manual change a run is about."""
        with self._db() as db:
            riga = db.execute("SELECT action_id FROM runs WHERE id = ?", (run_id,)).fetchone()
        return riga[0] if riga else None

    def runs(self, machine_id: str, area: Optional[str] = None, limit: int = 100, without: Sequence[str] = ()) -> List[dict]:
        """The latest runs, newest first: of one area, or without some areas (the ones a role does not show)."""
        query = f"SELECT {RUN_FIELDS} FROM runs WHERE machine_id = ?"
        parametri: list = [machine_id]
        if area:
            query += " AND area = ?"
            parametri.append(area)
        if without:
            query += f" AND area NOT IN ({', '.join('?' * len(without))})"
            parametri.extend(without)
        query += " ORDER BY id DESC LIMIT ?"
        parametri.append(limit)
        with self._db() as db:
            return [_run_row(riga) for riga in db.execute(query, parametri).fetchall()]

    def runs_since(self, machine_id: str, origin: str, since: str) -> List[dict]:
        """The runs somebody started from a day on, newest first."""
        with self._db() as db:
            return [_run_row(r) for r in db.execute(f"SELECT {RUN_FIELDS} FROM runs WHERE machine_id = ? AND origin = ? AND started >= ? ORDER BY id DESC", (machine_id, origin, since)).fetchall()]

    def average_seconds(self, machine_id: str, action_id: str, last: int = 5) -> Optional[float]:
        """Average duration of the latest completed runs of an action (for progress estimates)."""
        with self._db() as db:
            righe = db.execute(
                "SELECT started, finished FROM runs WHERE machine_id = ? AND action_id = ? AND status IN ('ok', 'warning', 'preview') "
                "AND finished IS NOT NULL ORDER BY id DESC LIMIT ?", (machine_id, action_id, last)).fetchall()
        durate = []
        for riga in righe:
            try:
                durate.append((datetime.fromisoformat(riga["finished"]) - datetime.fromisoformat(riga["started"])).total_seconds())
            except (TypeError, ValueError):
                continue
        return round(sum(durate) / len(durate), 1) if durate else None

    def run_log(self, run_id: int) -> Optional[str]:
        with self._db() as db:
            riga = db.execute("SELECT log FROM runs WHERE id = ?", (run_id,)).fetchone()
        return None if riga is None else riga["log"]

    def last_runs_by_action(self, machine_id: str) -> Dict[str, dict]:
        with self._db() as db:
            righe = db.execute(
                f"SELECT {RUN_FIELDS} FROM runs WHERE id IN (SELECT MAX(id) FROM runs WHERE machine_id = ? GROUP BY action_id)",
                (machine_id,),
            ).fetchall()
        return {riga["action_id"]: _run_row(riga) for riga in righe}

    # ---------- schedules ----------

    def create_schedule(self, action_id: str, kind: str, at: str, days: str, confirmed: bool, delay: int = 0) -> int:
        with self._db() as db:
            cursore = db.execute(
                "INSERT INTO schedules (action_id, kind, at, days, confirmed, created, delay) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (action_id, kind, at, days, int(confirmed), now(), int(delay)),
            )
            return int(cursore.lastrowid)

    @staticmethod
    def _schedule(riga: sqlite3.Row) -> dict:
        dati = dict(riga)
        dati["confirmed"] = bool(dati["confirmed"])
        dati["enabled"] = bool(dati["enabled"])
        return dati

    def schedules(self) -> List[dict]:
        with self._db() as db:
            return [self._schedule(riga) for riga in db.execute("SELECT * FROM schedules ORDER BY id").fetchall()]

    def schedule(self, schedule_id: int) -> Optional[dict]:
        with self._db() as db:
            riga = db.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,)).fetchone()
        return None if riga is None else self._schedule(riga)

    def update_schedule(self, schedule_id: int, **fields) -> None:
        sconosciuti = set(fields) - SCHEDULE_FIELDS
        if sconosciuti:
            raise ValueError(f"Unknown schedule fields: {sorted(sconosciuti)}")
        if not fields:
            return
        valori = [int(v) if isinstance(v, bool) else v for v in fields.values()]
        assegnazioni = ", ".join(f"{nome} = ?" for nome in fields)
        with self._db() as db:
            db.execute(f"UPDATE schedules SET {assegnazioni} WHERE id = ?", (*valori, schedule_id))

    # ---------- settings ----------

    def settings(self) -> Dict[str, str]:
        with self._db() as db:
            salvati = {r["key"]: r["value"] for r in db.execute("SELECT key, value FROM settings").fetchall()}
        return {chiave: salvati.get(chiave, predefinito) for chiave, predefinito in SETTINGS_DEFAULTS.items()}

    def save_settings(self, values: Dict[str, str]) -> None:
        sconosciute = set(values) - set(SETTINGS_DEFAULTS)
        if sconosciute:
            raise ValueError(f"Unknown settings: {', '.join(sorted(sconosciute))}")
        for chiave, valore in values.items():
            massimo = NOTES_MAX_LENGTH if chiave == "notes" else SETTINGS_MAX_LENGTH
            if not isinstance(valore, str) or len(valore) > massimo:
                raise ValueError(f"{chiave} must be text of at most {massimo} characters")
            if chiave in FLAG_SETTINGS and valore not in ("0", "1"):
                raise ValueError(f"{chiave} must be \"0\" or \"1\"")
        with self._db() as db:
            db.executemany("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                           [(k, v.strip()) for k, v in values.items()])

    def delete_schedule(self, schedule_id: int) -> None:
        with self._db() as db:
            db.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
