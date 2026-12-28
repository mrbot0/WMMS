"""One plan from the proposals of all the agents: no duplicates, no opposites, the right order, a limit for each round.
Nothing here reads the PC or changes it: the same proposals give the same plan."""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, FrozenSet, Iterable, List, Tuple

from . import observe
from .observe import Proposal
from .playbook import IMPACTS, STEPS

MAX_ACTIONS, MAX_MINUTES = 12, 20
CHOICE_HOURS = 30 * 24  # what a person ran by hand is not contradicted for this long
# The first already does the others.
COVERS: Dict[str, FrozenSet[str]] = {
    "storage.optimize_all": frozenset({"storage.trim_ssd", "storage.defrag_hdd", "integrity.trim"}),
    "security.full_scan": frozenset({"security.quick_scan"}),
    "network.reset": frozenset({"network.winsock_reset", "network.reset_tcpip", "network.renew_ip"}),
    "network.optimize": frozenset({"network.flush_dns", "network.autotuning_normal"}),
}
# Of each group one at a time: they undo each other, or one makes the other useless.
CONTRARY: Tuple[FrozenSet[str], ...] = tuple(frozenset(g) for g in (
    {"network.dns_auto", "network.dns_cloudflare", "network.dns_google", "network.dns_quad9", "network.dns_adguard"},
    {"network.prefer_ipv4", "network.ipv6_default"},
    {"storage.reserved_storage_off", "storage.reserved_storage_on"},
    {"storage.hiberfile_reduced", "performance.hibernation_off", "performance.hibernation_on"},
    {"storage.delete_oldest_restore_point", "security.restore_point"},
    {"performance.power_high", "performance.power_balanced", "performance.power_ultimate"},
    {"performance.fast_startup_off", "performance.fast_startup_on"},
    {"services.safe", "services.restore"}, {"startup.optimize", "startup.restore_all"},
    {"performance.visual_best", "performance.visual_default"}, {"performance.transparency_off", "performance.transparency_on"},
    {"performance.background_off", "performance.background_on"}, {"performance.game_dvr_off", "performance.game_dvr_on"},
))
Dropped = Tuple[Proposal, str, str]  # (proposal, "covered" | "contrary" | "your_choice", the other action)


def order(p: Proposal) -> tuple:
    """Protection first, then repairs, updates, cleanups and settings; with the same step, what costs less."""
    return STEPS.index(p.entry.step), IMPACTS.index(p.entry.impact), p.action_id


def arrange(proposte: Iterable[Proposal], runs: Dict[str, dict], adesso: datetime, alone: Callable[[Proposal], bool] = lambda p: False,
            gain: Callable[[str], float] = lambda a: 0.0, done: Iterable[str] = ()) -> Tuple[List[Proposal], List[Dropped]]:
    """The proposals in order, without duplicates and opposites, and those left out with the reason.
    `runs` is the last run of each fix; `alone` says which proposals may start without asking; `gain` what each fix brought on this
    PC until now, to begin with what helps most; `done` what this round has already done, which it does not contradict."""
    fatte = set(done)
    tenute: List[Proposal] = []
    fuori: List[Dropped] = []
    tutte = sorted({p.action_id: p for p in proposte}.values(), key=lambda p: (*order(p)[:2], -gain(p.action_id), p.action_id))
    for p in tutte:
        # What only asks does not hide what can be done now: the answer may never come.
        copre = next((q for q in tutte if p.action_id in COVERS.get(q.action_id, ()) and (alone(q) or not alone(p))), None)
        if copre:
            fuori.append((p, "covered", copre.action_id))
            continue
        altri = {a for g in CONTRARY if p.action_id in g for a in g} - {p.action_id}
        scelta = next((a for a in sorted(altri) if runs.get(a, {}).get("origin") != "agent" and observe.ran_since(runs, a, CHOICE_HOURS, adesso)), None)
        opposta = next((q.action_id for q in tenute if q.action_id in altri), None) or next(iter(sorted(altri & fatte)), None)
        if scelta or opposta:
            fuori.append((p, "your_choice" if scelta else "contrary", str(scelta or opposta)))
            continue
        tenute.append(p)
    return tenute, fuori


def limit(proposte: Iterable[Proposal], minutes: Callable[[str], float], done: int = 0, spent: float = 0.0) -> Tuple[List[Proposal], List[Proposal]]:
    """What one round does by itself, and what it leaves for the next. `done` and `spent`: what it has already done, and for how long."""
    ora: List[Proposal] = []
    dopo: List[Proposal] = []
    passati = spent
    for p in proposte:
        durata = minutes(p.action_id)
        if done + len(ora) < MAX_ACTIONS and passati + durata <= MAX_MINUTES:
            ora.append(p)
            passati += durata
        else:
            dopo.append(p)
    return ora, dopo
