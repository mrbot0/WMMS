"""The playbooks: one JSON file for each agent, in three parts. "entries": the fixes it proposes when this PC shows the need,
each with when it helps, what is expected from it, what it can cost, when it must wait and how to go back. "on_request": the
fixes it knows but does only if a person asks, with the reason. "reports": the checks it can make, which only read.

A playbook is checked as a whole when it is read: one mistake and that agent does not work, instead of working
with half a rule. What a playbook says can only hold an action back: what may start by itself is decided in supervisor.py."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet, List, Tuple

from .. import actions
from .roster import TEAM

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
    "storage": ("free_percent", "disk_gb", "has_ssd", "delivery_mb", "windows_logs_mb", "ie_cache_mb", "windows_old_gb", "restore_gb", "hiberfile_gb", "upgrade_gb"),
    "cleanup": ("crash_dumps_mb", "gpu_installers_mb", "dev_cache_mb", "chat_cache_mb", "launcher_cache_mb", "editor_cache_mb", "teams_cache_mb"),
    "integrity": ("disk_errors", "hardware_errors", "disk_to_repair"),
    "services": ("search_auto", "spooler_stopped", "old_print_jobs"),
    "performance": ("prefetch_off", "power_saver", "game_mode_off", "extensions_hidden"),
    "network": ("connected", "internet_ok", "dns_ok", "has_wifi"),
    "security": ("defender_on", "restore_off", "full_scan_days", "remote_help_on", "remote_desktop_open"),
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
    agent: str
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
    agent: str
    entries: Dict[str, Entry]
    on_request: Dict[str, str]
    reports: Tuple[str, ...]

    def texts(self) -> List[str]:
        return [t for e in self.entries.values() for t in (e.goal, e.because, e.benefit, e.consequence, e.back) if t] + list(self.on_request.values())


def _facts(agent: str) -> set:
    return {n for area in TEAM[agent].areas for n in FACTS.get(area, ())}


def _condition(agent: str, c) -> str:
    """What is wrong with one condition of "when", or nothing."""
    if not isinstance(c, dict):
        return "a condition is not an object"
    if set(c) == {"advice"}:
        return "" if isinstance(c["advice"], str) and c["advice"].split(".")[0] in TEAM[agent].areas else "advice of an area it does not read"
    if c == {"check": "bad"}:
        return ""
    if set(c) in ({"tried"}, {"failed"}):
        quale = next(iter(c))
        return "" if isinstance(c[quale], list) and c[quale] and all(a in actions.CATALOG for a in c[quale]) else f"{quale}: unknown action"
    if "fact" in c and len(c) == 2:
        prova = next(k for k in c if k != "fact")
        if c["fact"] not in _facts(agent):
            return f"unknown fact {c['fact']}"
        if prova not in TESTS:
            return f"unknown test {prova}"
        giusto = isinstance(c[prova], bool) if prova == "is" else isinstance(c[prova], (int, float)) and not isinstance(c[prova], bool)
        return "" if giusto else f"{c['fact']}: wrong value"
    return f"unknown condition {sorted(c)}"


def problems(agent: str, dati) -> List[str]:
    """Everything wrong with a playbook, in words."""
    from .. import verify
    if not isinstance(dati, dict) or dati.get("agent") != agent or any(not isinstance(dati.get(k), t) for k, t in (("entries", dict), ("on_request", dict), ("reports", list))):
        return ["not a playbook of this agent"]
    fuori: List[str] = []
    voci, chieste, verifiche = dati["entries"], dati["on_request"], dati["reports"]
    fuori += [f"{a}: not a fix of the catalog" for a in (*voci, *chieste) if not _of_kind(a, False)]
    fuori += [f"{a}: not a report of the catalog" for a in verifiche if not _of_kind(a, True)]
    fuori += [f"{a}: both proposed and only on request" for a in voci if a in chieste]
    fuori += [f"{a}: say why only on request" for a, t in chieste.items() if not isinstance(t, str) or len(t) < 10]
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
        fuori += [f"{a}: {p}" for p in (_condition(agent, c) for c in v["when"]) if p]
        if any(isinstance(c, dict) and "check" in c for c in v["when"]) and (a not in verify.CHECKS or verify.CHECKS[a].ok is None):
            fuori.append(f"{a}: no check that can say bad")
        ha_consiglio = any(isinstance(c, dict) and "advice" in c for c in v["when"])
        if not v["because"] and not ha_consiglio:
            fuori.append(f"{a}: say why, there is no advice to follow")
        fuori += [f"{a}: unknown fact {n} in the reason" for n in HOLE.findall(str(v["because"])) if n not in _facts(agent)]
    return fuori


def _of_kind(action_id, report: bool) -> bool:
    a = actions.CATALOG.get(action_id) if isinstance(action_id, str) and not action_id.startswith("custom.") else None
    return a is not None and (a.kind == "report") == report


def read(agent: str, dati) -> Book:
    guai = problems(agent, dati)
    if guai:
        raise PlaybookError(f"The playbook of {TEAM[agent].name} cannot be used: " + "; ".join(guai[:5]))
    voci = {a: Entry(a, agent, **dict(v, when=tuple(v["when"]), avoid=tuple(v["avoid"]), uses=tuple(v["uses"]))) for a, v in dati["entries"].items()}
    return Book(agent, voci, dict(dati["on_request"]), tuple(dati["reports"]))


_BOOKS: Dict[str, Book] = {}


def load(agent: str) -> Book:
    if agent not in TEAM:
        raise PlaybookError(f"There is no agent {agent}.")
    if agent not in _BOOKS:
        try:
            dati = json.loads((FOLDER / f"{agent}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as errore:
            raise PlaybookError(f"The playbook of {TEAM[agent].name} cannot be read: {errore}") from None
        _BOOKS[agent] = read(agent, dati)
    return _BOOKS[agent]


def opens() -> FrozenSet[str]:
    """The actions after which another one can become the next step, because its playbook waits for them."""
    fuori = set()
    for agent in TEAM:
        try:
            voci = load(agent).entries.values()
        except PlaybookError:
            continue
        fuori |= {a for v in voci for c in v.when for k in ("tried", "failed") for a in c.get(k, ())}
    return frozenset(fuori)


def owner(action_id: str) -> str:
    """The agent a fix or a report belongs to; empty when nobody knows it (custom tools, a playbook that cannot be read)."""
    for agent in TEAM:
        try:
            libro = load(agent)
        except PlaybookError:
            continue
        if action_id in libro.entries or action_id in libro.on_request or action_id in libro.reports:
            return agent
    return ""
