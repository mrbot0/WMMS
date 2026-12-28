"""What may start without asking. The rules are here and not in a file: a playbook, an agent or a setting can hold an
action back, none of them can let one through. An action starts by itself only when no rule has anything to say.

A person gives each agent one of two levels: "safe", the safe actions of the catalog, or "reversible" (2.30), which adds the changes
that go back exactly to what they were (PUT_BACK) and the caches that programs make again (MADE_AGAIN). The two lists are written by hand."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Set

from .. import actions, exact, undo, verify
from .coordinator import MAX_MINUTES
from .playbook import Entry

ALONE_IMPACTS = ("none", "noticeable")
# They delete what Windows makes again by itself, or only add or read: there is nothing to put back.
NOTHING_TO_UNDO: FrozenSet[str] = frozenset({
    "storage.delivery_optimization", "storage.wer", "storage.thumbnails", "storage.windows_logs", "storage.clear_ie_cache",
    "network.flush_dns", "network.clear_arp",
    "security.update_signatures", "security.quick_scan", "security.restore_point", "cleanup.temp",
    "integrity.trim", "integrity.disk_scan",
})
# Settings: what they were is read before, and written back when the check says that they did not help or when a person asks.
PUT_BACK: FrozenSet[str] = frozenset({
    "network.dns_auto", "network.ncsi_reset", "storage.trim_enable",
    "performance.background_off", "performance.visual_best", "performance.transparency_off", "performance.prefetch_default", "performance.game_mode_on",
    "performance.fast_startup_off", "performance.power_balanced", "performance.power_high",
    "security.show_extensions", "security.smartscreen_on", "security.pua_protection", "security.network_protection", "security.ransomware_audit", "security.firewall_on",
    "security.disable_autorun", "security.disable_llmnr", "security.wdigest_off", "security.reduce_telemetry", "security.disable_advertising_id",
})
# Caches and reports that the programs write again when they need them. Documents, sign-ins and settings are never in there.
MADE_AGAIN: FrozenSet[str] = frozenset({
    "storage.browser_cache", "cleanup.dev_caches", "cleanup.chat_music_caches", "cleanup.game_launcher_caches", "cleanup.editor_caches", "cleanup.teams_cache", "cleanup.user_crash_dumps",
})
# From then on something of the person goes to somebody else: going back does not take it back.
OUTSIDE: FrozenSet[str] = frozenset({"security.defender_cloud_on", "network.dns_cloudflare"})
LEVELS = ("safe", "reversible")  # the modes of an agent that acts
# Services, programs that start with Windows, updates of Windows, apps and drivers: always the person, whatever a playbook says.
ALWAYS_ASK_AREAS = ("services", "startup", "updates")
BAD_ENOUGH = 2  # bad results in a row after which an agent stops

REASONS: Dict[str, str] = {
    "off": "This agent is off.",
    "stopped": "The agent stopped after two bad results.",
    "mode": "This agent only proposes.",
    "asked": "You chose to be always asked for this.",
    "worse_before": "The last time it left the PC worse than before.",
    "level": "It can be put back, but it is more than the safe things you allow this agent to do alone.",
    "outside": "From then on something of yours goes to another company: that is your choice.",
    "reason": "Settings › Runs asks for a written reason, and only a person can write it.",
    "not_wrong": "Nothing says that it is needed now: whether to change it is up to you.",
    "no_way_back": "What it changes could not be read first, so it could not be put back.",
    "no_restore_point": "Windows could not make a restore point first, so nothing was changed.",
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
    mode: str = "off"                       # off | propose | safe | reversible
    admin: bool = False
    stopped: bool = False                   # the agent stopped by itself
    ask: Set[str] = field(default_factory=set)      # the person: always ask
    worse: Set[str] = field(default_factory=set)    # it went badly before
    conditions: Dict[str, Optional[bool]] = field(default_factory=dict)
    busy: Set[str] = field(default_factory=set)     # network, disk: in use by something else
    approval_levels: List[str] = field(default_factory=list)
    window_open: bool = True
    reason: bool = False                    # Settings › Runs: whoever starts something writes why


def by_nature(action_id: str, mode: str = "safe") -> List[str]:
    """What no setting and no playbook can change: the catalog, the check, the way back, and the level given to the agent."""
    if action_id in PUT_BACK or action_id in MADE_AGAIN:
        return [] if mode == "reversible" else ["level"]
    a = actions.CATALOG[action_id]
    fuori = ["outside"] if action_id in OUTSIDE else []
    if a.risk != "safe" or a.kind == "report":
        fuori.append("risk")
    if a.area in ALWAYS_ASK_AREAS or a.id.startswith("custom."):
        fuori.append("others")
    if action_id not in verify.CHECKS and action_id not in verify.SPACE_FIXES:
        fuori.append("check")
    if not any(action_id in dove for dove in (NOTHING_TO_UNDO, undo.TOUCHES, undo.SERVICE_TOUCHES, exact.DECLARERS)):
        fuori.append("undo")
    if a.minutes > MAX_MINUTES:
        fuori.append("too_long")
    return fuori


def refusals(entry: Entry, s: Situation) -> List[str]:
    """Why this action does not start by itself, the lasting reasons first; empty when it may."""
    a = entry.action_id
    fuori = ["mode"] if s.mode == "propose" else [] if s.mode in LEVELS else ["off"]
    fuori += [c for c, vero in (("stopped", s.stopped), ("asked", a in s.ask), ("worse_before", a in s.worse), ("not_admin", not s.admin)) if vero]
    fuori += by_nature(a, s.mode)
    if entry.impact not in ALONE_IMPACTS:
        fuori.append("impact")
    if actions.CATALOG[a].risk in s.approval_levels:
        fuori.append("approval")
    if s.reason:
        fuori.append("reason")
    if not s.window_open:
        fuori.append("window")
    if s.busy & set(entry.uses):
        fuori.append("busy")
    # What cannot be read counts as true: better later than at the wrong moment.
    evita = entry.avoid if a not in PUT_BACK or "company" in entry.avoid else (*entry.avoid, "company")  # the settings of a company PC are of the company
    fuori += [c for c in evita if s.conditions.get(c) is not False]
    return fuori


def alone(agent: str, mode: str = "safe") -> List[str]:
    """What an agent may do without asking at that level, when everything else allows it: what the console shows before turning it on."""
    from . import playbook
    return [a for a, v in playbook.load(agent).entries.items() if not by_nature(a, mode) and v.impact in ALONE_IMPACTS]


def useless(action_id: str, risultato: dict) -> bool:
    """A setting changed for nothing: the check says that the problem is still there, so the change goes back."""
    return action_id in PUT_BACK and (risultato.get("verify") or {}).get("verdict") == "not_fixed"


def outcome(risultato: dict) -> str:
    """"bad" when it failed or left the PC worse, "good" when it helped, "same" when nothing moved."""
    giudizio = (risultato.get("verify") or {}).get("verdict")
    if risultato.get("status") == "error" or giudizio == "worse":
        return "bad"
    return "good" if risultato.get("status") in ("ok", "warning") and giudizio in ("fixed", "freed", "changed", "applied", "already_ok") else "same"
