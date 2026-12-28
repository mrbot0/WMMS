"""What a signed-in user may know of the nine areas (2.28.1). The page of an area has always needed `view.<area>`; Dashboard,
History, Recommendations, Reports and the other pages that put the areas together say only what is of the areas that user sees.
A run that is of no area (a script, a program, a printer) is shown as before."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

from . import accounts, actions

See = Callable[[str], bool]

# The areas whose page shows a part of the state of the PC: a part is told to who sees at least one of them. The rest
# (Windows, processor, memory) is of the PC and not of an area.
SHOWN_BY: Dict[str, Sequence[str]] = {"disks": ("storage", "integrity"), "volumes": ("storage", "integrity", "cleanup"), "security": ("security", "integrity"),
                                      "stability": ("integrity",), "processes": ("performance",), "updates": ("updates",)}


def everything(area: str) -> bool:
    return True


def sees(utente: Optional[dict]) -> See:
    """Which areas a user may know about; everything without accounts."""
    return lambda area: accounts.sees(utente, area)


def hidden(see: See) -> List[str]:
    return [a for a in actions.AREAS if not see(a)]


def visible(action_id: str, see: See) -> bool:
    """Whether a run, a schedule or a link ("storage.wer", "storage?tab=move") may be told; what is of no area may."""
    area = action_id.split(".")[0].split("?")[0]
    return area not in actions.AREAS or see(area)


def state(sistema: dict, see: See) -> dict:
    """The state of the PC without the parts that only hidden pages show."""
    return {k: v for k, v in sistema.items() if k not in SHOWN_BY or any(map(see, SHOWN_BY[k]))}


def may_follow(azioni: Sequence[str], utente: Optional[dict]) -> bool:
    """Whether a user may read what a run of this session is doing: each tool is of an area they see, or one they may run themselves."""
    see = sees(utente)
    return all(visible(a, see) or (a in actions.CATALOG and accounts.can_run(utente, actions.CATALOG[a])) for a in azioni)
