"""What the agents really brought (2.30): only what a check measured counts. Nothing here changes the PC.
The same figures serve three times: the page shows them, the next round begins with what helped most on this PC, and what brought
nothing twice in a row rests longer."""
from __future__ import annotations

from typing import Dict, Iterable, List

KINDS = ("fixed", "freed", "improved", "nothing", "taken_back", "failed")
WORTH = {"fixed": 1e10, "improved": 1e9}  # beside a freed byte, which is worth one
IMPROVED = ("applied", "changed")
MAX_REST = 4


def of(run: dict) -> str:
    """One of KINDS, from the record of a run."""
    if run.get("undone"):
        return "taken_back"
    if run.get("status") == "error":
        return "failed"
    giudizio = (run.get("verify") or {}).get("verdict")
    if run.get("status") not in ("ok", "warning"):
        return "nothing"
    return giudizio if giudizio in ("fixed", "freed") else "improved" if giudizio in IMPROVED else "nothing"


def freed(run: dict) -> int:
    """Only what a cleanup freed: while something else ran, the space of the disk moved by itself."""
    return int(run.get("bytes_freed") or 0) if of(run) == "freed" else 0


def summary(runs: Iterable[dict]) -> dict:
    fuori: Dict[str, int] = dict.fromkeys(KINDS, 0)
    conto, byte = 0, 0
    for r in runs:
        fuori[of(r)] += 1
        byte += freed(r)
        conto += 1
    return {**fuori, "actions": conto, "bytes": byte}


def worth(runs: Iterable[dict]) -> Dict[str, float]:
    """{action: what it brought each time, on average}, to compare one with the other."""
    valori: Dict[str, List[float]] = {}
    for r in runs:
        valori.setdefault(r["action_id"], []).append(WORTH.get(of(r), float(freed(r))))
    return {a: sum(v) / len(v) for a, v in valori.items()}


def rest(runs: Iterable[dict]) -> Dict[str, int]:
    """{action: how many times longer it waits}, for what brought nothing the last two times or more. `runs`: the newest first."""
    vuote: Dict[str, int] = {}
    finite = set()
    for r in runs:
        a = r["action_id"]
        if a in finite:
            continue
        if of(r) == "nothing":
            vuote[a] = vuote.get(a, 0) + 1
        else:
            finite.add(a)
    return {a: min(MAX_REST, n) for a, n in vuote.items() if n > 1}
