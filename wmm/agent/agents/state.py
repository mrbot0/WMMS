"""What the person chose for the agents, in dati/agents.json: on or off, how much each one may do, the actions to be always
asked for or never proposed, and what the agents learned (an action that went badly, an agent that stopped).
Read again at every use, because the console and the background agent are two programs with one folder."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List

from . import AGENTS
from .roster import HEIRS

FILE = "agents.json"
MODES = ("off", "propose", "safe", "reversible")
CHOICES = ("auto", "ask", "off")  # of one action: as the rules say, always ask, never propose
# Which agent looks again when something happens (the events of notify.EVENTS).
ALERTS: Dict[str, str] = {"disk_low": "space", "connection_down": "internet", "config_changed": "access", "ransomware_canary": "antivirus", "early_warning": "disks",
                          "new_device": "lan", "unsafe_apps": "apps"}
_LOCK = threading.RLock()
PATIENCE = 5.0  # seconds: another program (the page, a round, the antivirus) holds the file only for a moment


class StateError(ValueError):
    """A choice that does not exist."""


def _clean(d) -> dict:
    """Only what this version knows, whatever the file holds."""
    d = d if isinstance(d, dict) else {}

    def dizionario(nome: str) -> dict:
        return d[nome] if isinstance(d.get(nome), dict) else {}
    modi, male, fermi = dict(dizionario("modes")), dizionario("bad"), dizionario("stopped")
    for area, eredi in HEIRS.items():  # written by 2.27
        for a in eredi if area in modi else ():
            modi.setdefault(a, modi[area])
    return {"on": d.get("on") is True, "modes": {a: modi.get(a) if modi.get(a) in MODES else "off" for a in AGENTS},
            "entries": {str(k): v for k, v in dizionario("entries").items() if v in ("ask", "off")},
            "worse": sorted({str(a) for a in d["worse"]}) if isinstance(d.get("worse"), list) else [],
            "bad": {a: male[a] for a in AGENTS if isinstance(male.get(a), int)}, "stopped": {a: fermi[a] for a in AGENTS if isinstance(fermi.get(a), dict)},
            "last_daily": str(d.get("last_daily") or ""), "last_retry": str(d.get("last_retry") or ""), "wake": {a: str(e) for a, e in dizionario("wake").items() if a in AGENTS}}


def _patiently(fai: Callable[[], Any]) -> Any:
    fine = time.monotonic() + PATIENCE
    while True:
        try:
            return fai()
        except PermissionError:
            if time.monotonic() > fine:
                raise
            time.sleep(0.05)


def load(data_dir: Path) -> dict:
    """The choices, to look at them: while they cannot be read nothing is allowed."""
    try:
        return _read(data_dir)
    except OSError:
        return _clean({})


def _read(data_dir: Path) -> dict:
    """The choices, to change them: a file that cannot be read now is not an empty one, or the others would be lost."""
    try:
        return _clean(json.loads(_patiently(lambda: (Path(data_dir) / FILE).read_text(encoding="utf-8"))))
    except (FileNotFoundError, ValueError):
        return _clean({})


def change(data_dir: Path, modifica: Callable[[dict], None]) -> dict:
    with _LOCK:
        dati = _read(data_dir)
        modifica(dati)
        percorso = Path(data_dir) / FILE
        percorso.parent.mkdir(parents=True, exist_ok=True)
        provvisorio = percorso.with_name(f"{FILE}.{os.getpid()}.tmp")
        provvisorio.write_text(json.dumps(_clean(dati), ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            _patiently(lambda: os.replace(provvisorio, percorso))
        except OSError:
            provvisorio.unlink(missing_ok=True)
            raise
        return _clean(dati)


def _agent(agent: str) -> str:
    if agent not in AGENTS:
        raise StateError(f"There is no agent {agent}.")
    return agent


def set_on(data_dir: Path, on: bool) -> dict:
    """Off stops everything at once; what each agent may do is kept for the next time."""
    def cambia(d: dict) -> None:
        d["on"] = bool(on)
        d["wake"] = {}
    return change(data_dir, cambia)


def set_mode(data_dir: Path, agent: str, modo: str) -> dict:
    """Choosing again what an agent may do also starts it again after it stopped by itself."""
    if modo not in MODES:
        raise StateError(f"Unknown choice: {modo}")

    def cambia(d: dict) -> None:
        d["modes"][_agent(agent)] = modo
        d["bad"].pop(agent, None)
        d["stopped"].pop(agent, None)
    return change(data_dir, cambia)


def set_entry(data_dir: Path, action_id: str, scelta: str) -> dict:
    """One action of a playbook. It can be held back, never let through: "auto" only goes back to what the rules say."""
    if scelta not in CHOICES:
        raise StateError(f"Unknown choice: {scelta}")

    def cambia(d: dict) -> None:
        d["entries"].pop(action_id, None)
        if scelta != "auto":
            d["entries"][action_id] = scelta
        else:
            d["worse"] = [a for a in d["worse"] if a != action_id]
    return change(data_dir, cambia)


def record(data_dir: Path, agent: str, action_id: str, esito: str, peggio: bool, limite: int) -> bool:
    """The result of an action done alone. True when the agent has just stopped: too many bad results in a row."""
    fermato: List[bool] = []

    def cambia(d: dict) -> None:
        if peggio and action_id not in d["worse"]:
            d["worse"].append(action_id)
        if esito == "good":
            d["bad"].pop(agent, None)
        elif esito == "bad":
            d["bad"][agent] = d["bad"].get(agent, 0) + 1
            if d["bad"][agent] >= limite and agent not in d["stopped"]:
                d["stopped"][agent] = {"at": datetime.now().isoformat(timespec="seconds"), "action": action_id}
                fermato.append(True)
    change(data_dir, cambia)
    return bool(fermato)


def wake(data_dir: Path, evento: str) -> None:
    """An alert went out: the agent that knows about it looks at the next minute."""
    agent = ALERTS.get(evento)
    if agent and (Path(data_dir) / FILE).exists():
        d = load(data_dir)
        if d["on"] and d["modes"][agent] != "off" and agent not in d["stopped"] and agent not in d["wake"]:
            change(data_dir, lambda x: x["wake"].update({agent: evento}))
