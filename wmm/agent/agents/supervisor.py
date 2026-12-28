"""What may start without asking. The rules are here and not in a file: a playbook, an agent or a setting can hold an
action back, none of them can let one through. An action starts by itself only when no rule has anything to say."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Set

from .. import actions, undo, verify
from .coordinator import MAX_MINUTES
from .playbook import Entry

ALONE_IMPACTS = ("none", "noticeable")
# They delete what Windows makes again by itself, or only add or read: there is nothing to put back.
NOTHING_TO_UNDO: FrozenSet[str] = frozenset({
    "storage.delivery_optimization", "storage.wer", "storage.thumbnails", "storage.windows_logs", "storage.clear_ie_cache",
    "network.flush_dns", "network.clear_arp",
    "security.update_signatures", "security.quick_scan", "security.restore_point",
})
# Services, programs that start with Windows, updates of Windows, apps and drivers: always the person, whatever a playbook says.
ALWAYS_ASK_AREAS = ("services", "startup", "updates")
BAD_ENOUGH = 2  # bad results in a row after which an agent stops

REASONS: Dict[str, str] = {
    "off": "The agent of this area is off.",
    "stopped": "The agent stopped after two bad results.",
    "mode": "This agent only proposes.",
    "asked": "You chose to be always asked for this.",
    "worse_before": "The last time it left the PC worse than before.",
    "risk": "It is not one of the safe actions of the catalog.",
    "others": "It touches services, updates or programs of others.",
    "check": "There is no check before and after to judge it.",
    "undo": "It changes something that cannot be put back exactly.",
    "impact": "You would lose something, or something would stop.",
    "too_long": "It takes longer than a whole round.",
    "approval": "Settings › Runs asks a second person for it.",
    "not_admin": "The console has no administrator rights now.",
    "window": "It is outside the maintenance window.",
    "busy": "Something else is using the same part of the PC.",
    "limit": "The round had already done enough.",
    "call": "You were in a call.",
    "full_screen": "A program was filling the screen.",
    "in_use": "You were using the PC.",
    "battery": "The PC was running on battery.",
    "offline": "There was no internet.",
    "windows_update": "Windows Update was at work.",
    "company": "This PC belongs to a company, which decides these settings.",
    "remote": "Somebody was connected from another PC.",
}
# They pass by themselves: the action is put off, not left to the person.
TEMPORARY = frozenset({"window", "busy", "limit", "call", "full_screen", "in_use", "battery", "offline", "windows_update", "remote"})


@dataclass
class Situation:
    """Everything the rules look at besides the entry of the playbook."""
    mode: str = "off"                       # off | propose | safe
    admin: bool = False
    stopped: bool = False                   # the agent stopped by itself
    ask: Set[str] = field(default_factory=set)      # the person: always ask
    worse: Set[str] = field(default_factory=set)    # it went badly before
    conditions: Dict[str, Optional[bool]] = field(default_factory=dict)
    busy: Set[str] = field(default_factory=set)     # network, disk: in use by something else
    approval_levels: List[str] = field(default_factory=list)
    window_open: bool = True


def by_nature(action_id: str) -> List[str]:
    """What no setting and no playbook can change: the catalog, the check, the way back."""
    a = actions.CATALOG[action_id]
    fuori = []
    if a.risk != "safe" or a.kind == "report":
        fuori.append("risk")
    if a.area in ALWAYS_ASK_AREAS or a.id.startswith("custom."):
        fuori.append("others")
    if action_id not in verify.CHECKS and action_id not in verify.SPACE_FIXES:
        fuori.append("check")
    if action_id not in NOTHING_TO_UNDO and action_id not in undo.TOUCHES and action_id not in undo.SERVICE_TOUCHES:
        fuori.append("undo")
    if a.minutes > MAX_MINUTES:
        fuori.append("too_long")
    return fuori


def refusals(entry: Entry, s: Situation) -> List[str]:
    """Why this action does not start by itself, the lasting reasons first; empty when it may."""
    a = entry.action_id
    fuori = ["off"] if s.mode not in ("propose", "safe") else ["mode"] if s.mode == "propose" else []
    fuori += [c for c, vero in (("stopped", s.stopped), ("asked", a in s.ask), ("worse_before", a in s.worse), ("not_admin", not s.admin)) if vero]
    fuori += by_nature(a)
    if entry.impact not in ALONE_IMPACTS:
        fuori.append("impact")
    if actions.CATALOG[a].risk in s.approval_levels:
        fuori.append("approval")
    if not s.window_open:
        fuori.append("window")
    if s.busy & set(entry.uses):
        fuori.append("busy")
    # What cannot be read counts as true: better later than at the wrong moment.
    fuori += [c for c in entry.avoid if s.conditions.get(c) is not False]
    return fuori


def alone(area: str) -> List[str]:
    """What the agent of an area may do without asking when everything else allows it: what the console shows before turning it on."""
    from . import playbook
    return [a for a, v in playbook.load(area).entries.items() if not by_nature(a) and v.impact in ALONE_IMPACTS]


def outcome(risultato: dict) -> str:
    """"bad" when it failed or left the PC worse, "good" when it helped, "same" when nothing moved."""
    giudizio = (risultato.get("verify") or {}).get("verdict")
    if risultato.get("status") == "error" or giudizio == "worse":
        return "bad"
    return "good" if risultato.get("status") in ("ok", "warning") and giudizio in ("fixed", "freed", "changed", "applied", "already_ok") else "same"
