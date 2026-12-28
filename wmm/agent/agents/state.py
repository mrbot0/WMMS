"""What the person chose for the agents, in dati/agents.json: on or off, how much each one may do, the actions to be always
asked for or never proposed, and what the agents learned (an action that went badly, an agent that stopped).
Read again at every use, because the console and the background agent are two programs with one folder."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List

from . import AREAS

FILE = "agents.json"
MODES = ("off", "propose", "safe")
CHOICES = ("auto", "ask", "off")  # of one action: as the rules say, always ask, never propose
# Which agent looks again when something happens (the events of notify.EVENTS).
ALERTS: Dict[str, str] = {"disk_low": "storage", "connection_down": "network", "config_changed": "security", "ransomware_canary": "security"}
_LOCK = threading.RLock()


class StateError(ValueError):
    """A choice that does not exist."""


def _clean(d) -> dict:
    """Only what this version knows, whatever the file holds."""
    d = d if isinstance(d, dict) else {}

    def dizionario(nome: str) -> dict:
        return d[nome] if isinstance(d.get(nome), dict) else {}
    modi, male, fermi = dizionario("modes"), dizionario("bad"), dizionario("stopped")
    return {"on": d.get("on") is True, "modes": {a: modi.get(a) if modi.get(a) in MODES else "off" for a in AREAS},
            "entries": {str(k): v for k, v in dizionario("entries").items() if v in ("ask", "off")},
            "worse": sorted({str(a) for a in d["worse"]}) if isinstance(d.get("worse"), list) else [],
            "bad": {a: male[a] for a in AREAS if isinstance(male.get(a), int)}, "stopped": {a: fermi[a] for a in AREAS if isinstance(fermi.get(a), dict)},
            "last_daily": str(d.get("last_daily") or ""), "wake": {a: str(e) for a, e in dizionario("wake").items() if a in AREAS}}


def load(data_dir: Path) -> dict:
    try:
        return _clean(json.loads((Path(data_dir) / FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return _clean({})


def change(data_dir: Path, modifica: Callable[[dict], None]) -> dict:
    with _LOCK:
        dati = load(data_dir)
        modifica(dati)
        percorso = Path(data_dir) / FILE
        percorso.parent.mkdir(parents=True, exist_ok=True)
        provvisorio = percorso.with_name(f"{FILE}.{os.getpid()}.tmp")
        provvisorio.write_text(json.dumps(_clean(dati), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(provvisorio, percorso)
        return load(data_dir)


def _area(area: str) -> str:
    if area not in AREAS:
        raise StateError(f"There is no agent for {area}.")
    return area


def set_on(data_dir: Path, on: bool) -> dict:
    """Off stops everything at once; what each agent may do is kept for the next time."""
    def cambia(d: dict) -> None:
        d["on"] = bool(on)
        d["wake"] = {}
    return change(data_dir, cambia)


def set_mode(data_dir: Path, area: str, modo: str) -> dict:
    """Choosing again what an agent may do also starts it again after it stopped by itself."""
    if modo not in MODES:
        raise StateError(f"Unknown choice: {modo}")

    def cambia(d: dict) -> None:
        d["modes"][_area(area)] = modo
        d["bad"].pop(area, None)
        d["stopped"].pop(area, None)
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


def record(data_dir: Path, area: str, action_id: str, esito: str, peggio: bool, limite: int) -> bool:
    """The result of an action done alone. True when the agent has just stopped: too many bad results in a row."""
    fermato: List[bool] = []

    def cambia(d: dict) -> None:
        if peggio and action_id not in d["worse"]:
            d["worse"].append(action_id)
        if esito == "good":
            d["bad"].pop(area, None)
        elif esito == "bad":
            d["bad"][area] = d["bad"].get(area, 0) + 1
            if d["bad"][area] >= limite and area not in d["stopped"]:
                d["stopped"][area] = {"at": datetime.now().isoformat(timespec="seconds"), "action": action_id}
                fermato.append(True)
    change(data_dir, cambia)
    return bool(fermato)


def wake(data_dir: Path, evento: str) -> None:
    """An alert went out: the agent of that area looks at the next minute."""
    area = ALERTS.get(evento)
    if area and (Path(data_dir) / FILE).exists():
        d = load(data_dir)
        if d["on"] and d["modes"][area] != "off" and area not in d["stopped"] and area not in d["wake"]:
            change(data_dir, lambda x: x["wake"].update({area: evento}))
