"""The playbooks: one JSON file for each area. For every fix of the area it says when it helps, what is expected from it,
what it can cost, when it must wait and how to go back; or, under "unused", why the agent never proposes it.

A playbook is checked as a whole when it is read: one mistake and the agent of that area does not work, instead of working
with half a rule. What a playbook says can only hold an action back: what may start by itself is decided in supervisor.py."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from .. import actions
from . import AREAS

FOLDER = Path(__file__).resolve().parents[2] / "data" / "playbooks"
# What it can cost: nothing, something you notice for a few seconds, something that stops (programs closed, network down,
# a restart needed), something you lose (a function, a history, space to go back).
IMPACTS = ("none", "noticeable", "interrupts", "removes")
STEPS = ("protect", "repair", "update", "clean", "tune")  # the order of a plan
RESOURCES = ("network", "disk")
# What a playbook may wait for: read by observe.conditions().
CONDITIONS = ("call", "full_screen", "in_use", "battery", "offline", "windows_update", "company", "remote")
# What a playbook may ask of a PC: read by observe.facts().
FACTS: Dict[str, Tuple[str, ...]] = {
    "storage": ("free_percent", "disk_gb", "has_ssd", "delivery_mb", "windows_logs_mb", "ie_cache_mb", "windows_old_gb", "restore_gb", "hiberfile_gb"),
    "network": ("connected", "internet_ok", "dns_ok"),
    "security": ("defender_on", "restore_off", "full_scan_days", "remote_help_on", "remote_desktop_open", "extensions_hidden"),
}
TESTS = {"is": lambda a, b: a is b, "below": lambda a, b: a < b, "from": lambda a, b: a >= b}
TEXTS = ("goal", "because", "benefit", "consequence", "back")
KEYS = {"goal", "step", "when", "because", "benefit", "impact", "consequence", "avoid", "uses", "back", "every_hours"}
HOLE = re.compile(r"\{(\w+)\}")


class PlaybookError(ValueError):
    """A playbook that cannot be trusted."""


@dataclass(frozen=True)
class Entry:
    action_id: str
    area: str
    goal: str                # the problem it solves
    step: str                # where it goes in a plan
    when: Tuple[dict, ...]   # all true, or it is not proposed
    because: str             # the reason on this PC, with {facts}; empty: the reason of the advice it follows
    benefit: str             # what is expected, and how it is measured
    impact: str
    consequence: str         # what the person may notice
    avoid: Tuple[str, ...]   # conditions that make it wait
    uses: Tuple[str, ...]    # what it needs for itself
    back: str                # how to go back
    every_hours: int         # not proposed again before

    @property
    def advice(self) -> str:
        return next((c["advice"] for c in self.when if "advice" in c), "")


@dataclass(frozen=True)
class Book:
    area: str
    entries: Dict[str, Entry]
    unused: Dict[str, str]

    def texts(self) -> List[str]:
        return [t for e in self.entries.values() for t in (e.goal, e.because, e.benefit, e.consequence, e.back) if t] + list(self.unused.values())


def _condition(area: str, c) -> str:
    """What is wrong with one condition of "when", or nothing."""
    if not isinstance(c, dict):
        return "a condition is not an object"
    if set(c) == {"advice"}:
        return "" if isinstance(c["advice"], str) and c["advice"].startswith(area + ".") else "advice of another area"
    if c == {"check": "bad"}:
        return ""
    if set(c) == {"tried"}:
        prima = c["tried"]
        return "" if isinstance(prima, list) and prima and all(a in actions.CATALOG for a in prima) else "tried: unknown action"
    if "fact" in c and len(c) == 2:
        prova = next(k for k in c if k != "fact")
        if c["fact"] not in FACTS[area]:
            return f"unknown fact {c['fact']}"
        if prova not in TESTS:
            return f"unknown test {prova}"
        giusto = isinstance(c[prova], bool) if prova == "is" else isinstance(c[prova], (int, float)) and not isinstance(c[prova], bool)
        return "" if giusto else f"{c['fact']}: wrong value"
    return f"unknown condition {sorted(c)}"


def problems(area: str, dati) -> List[str]:
    """Everything wrong with a playbook, in words."""
    from .. import verify
    if not isinstance(dati, dict) or dati.get("area") != area or not isinstance(dati.get("entries"), dict) or not isinstance(dati.get("unused"), dict):
        return ["not a playbook of this area"]
    fuori: List[str] = []
    correzioni = {a.id for a in actions.by_area(area) if a.kind != "report" and not a.id.startswith("custom.")}
    voci, scartate = dati["entries"], dati["unused"]
    fuori += [f"{a}: not a fix of this area" for a in (*voci, *scartate) if a not in correzioni]
    fuori += [f"{a}: both used and unused" for a in voci if a in scartate]
    fuori += [f"{a}: missing" for a in sorted(correzioni - set(voci) - set(scartate))]
    fuori += [f"{a}: say why it is not used" for a, t in scartate.items() if not isinstance(t, str) or len(t) < 10]
    for a, v in voci.items():
        if not isinstance(v, dict) or set(v) != KEYS:
            fuori.append(f"{a}: wrong fields {sorted(set(v) ^ KEYS) if isinstance(v, dict) else ''}")
            continue
        fuori += [f"{a}: {k} is not a text" for k in TEXTS if not isinstance(v[k], str) or (k != "because" and not v[k])]
        if v["step"] not in STEPS:
            fuori.append(f"{a}: unknown step")
        if v["impact"] not in IMPACTS:
            fuori.append(f"{a}: unknown impact")
        fuori += [f"{a}: unknown {k}" for k, noti in (("avoid", CONDITIONS), ("uses", RESOURCES)) if not isinstance(v[k], list) or set(v[k]) - set(noti)]
        if not isinstance(v["every_hours"], int) or isinstance(v["every_hours"], bool) or v["every_hours"] < 1:
            fuori.append(f"{a}: every_hours")
        if not isinstance(v["when"], list) or not v["when"]:
            fuori.append(f"{a}: say when")
            continue
        fuori += [f"{a}: {p}" for p in (_condition(area, c) for c in v["when"]) if p]
        if any(isinstance(c, dict) and "check" in c for c in v["when"]) and (a not in verify.CHECKS or verify.CHECKS[a].ok is None):
            fuori.append(f"{a}: no check that can say bad")
        ha_consiglio = any(isinstance(c, dict) and "advice" in c for c in v["when"])
        if not v["because"] and not ha_consiglio:
            fuori.append(f"{a}: say why, there is no advice to follow")
        fuori += [f"{a}: unknown fact {n} in the reason" for n in HOLE.findall(str(v["because"])) if n not in FACTS[area]]
    return fuori


def read(area: str, dati) -> Book:
    guai = problems(area, dati)
    if guai:
        raise PlaybookError(f"The playbook of {area} cannot be used: " + "; ".join(guai[:5]))
    voci = {a: Entry(a, area, **dict(v, when=tuple(v["when"]), avoid=tuple(v["avoid"]), uses=tuple(v["uses"]))) for a, v in dati["entries"].items()}
    return Book(area, voci, dict(dati["unused"]))


_BOOKS: Dict[str, Book] = {}


def load(area: str) -> Book:
    if area not in AREAS:
        raise PlaybookError(f"There is no agent for {area}.")
    if area not in _BOOKS:
        try:
            dati = json.loads((FOLDER / f"{area}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as errore:
            raise PlaybookError(f"The playbook of {area} cannot be read: {errore}") from None
        _BOOKS[area] = read(area, dati)
    return _BOOKS[area]
