"""The register (2.30): every action the agents did, when, why, who decided, what was there before and after, what it brought, and the
way back of one action or of a whole round. It is written by the runs themselves: nobody has to remember to do it."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from .. import actions, undo
from . import gains
from .roster import TEAM

DAYS = 30
MAX_DAYS = 365
CHANGES = 12  # values shown for each action


def _seconds(run: dict) -> Optional[int]:
    try:
        return round((datetime.fromisoformat(run["finished"]) - datetime.fromisoformat(run["started"])).total_seconds())
    except (TypeError, ValueError):
        return None


def _entry(giro: Any, run: dict, p: Optional[dict], round_id: Optional[int]) -> dict:
    a = actions.CATALOG.get(run["action_id"])
    voci = (giro.store.run_undo(run["id"]) or {}).get("entries", []) if run["undo_count"] else []
    return {"run_id": run["id"], "round_id": round_id, "action_id": run["action_id"], "title": a.title if a else run["action_id"], "area": run["area"], "started": run["started"], "seconds": _seconds(run),
            "agent": p["agent"] if p else "", "name": TEAM[p["agent"]].name if p and p["agent"] in TEAM else "", "why": p["why"] if p else "", "template": p["template"] if p else "", "figures": p["figures"] if p else {},
            "decided_by": p["decided_by"] if p else "", "status": run["status"], "note": run["note"], "verify": run["verify"], "gain": gains.of(run), "bytes": gains.freed(run),
            "changes": [undo.describe(v) for v in voci[:CHANGES]], "more": max(0, len(voci) - CHANGES), "undone": run["undone"], "taken": p["taken"] if p else "", "can_undo": bool(run["undo_count"]) and not run["undone"]}


def view(giro: Any, days: int = DAYS, see: Callable[[str], bool] = lambda area: True) -> dict:
    """The last days: what the agents did (newest first), their rounds, and the sum of what it brought. `giro` is Rounds."""
    giro.settle()
    dal = (datetime.now() - timedelta(days=max(1, min(MAX_DAYS, days)))).isoformat(timespec="seconds")
    corse = [r for r in giro.store.runs_since(giro.machine_id, "agent", dal) if r["finished"] and giro.visible(r["action_id"], see)]
    proposte = giro.ledger.of_runs([r["id"] for r in corse])
    giri = giro.ledger.rounds_since(dal)
    di_chi = {x["run_id"]: g["id"] for g in giri for k in ("done", "failed") for x in g["summary"].get(k) or [] if x.get("run_id")}
    voci = [_entry(giro, r, proposte.get(r["id"]), di_chi.get(r["id"])) for r in corse]
    righe: Dict[int, List[dict]] = {}
    for v in voci:
        if v["round_id"]:
            righe.setdefault(v["round_id"], []).append(v)
    return {"days": days, "summary": gains.summary(corse), "actions": voci,
            "rounds": [{"id": g["id"], "origin": g["origin"], "started": g["started"], "finished": g["finished"], "status": g["status"], "seconds": _seconds(g), "actions": len(righe.get(g["id"], [])),
                        "can_undo": sum(v["can_undo"] for v in righe.get(g["id"], []))} for g in giri]}


def to_take_back(giro: Any, round_id: int) -> List[dict]:
    """The runs of a round that can still be put back, the last one first: that is how a list of changes is undone."""
    trovato = giro.ledger.round(round_id)
    if trovato is None:
        raise KeyError(round_id)
    numeri = {x["run_id"] for k in ("done", "failed") for x in trovato["summary"].get(k) or [] if x.get("run_id")}
    return [r for r in giro.store.runs_since(giro.machine_id, "agent", trovato["started"]) if r["id"] in numeri and r["undo_count"] and not r["undone"]]


def csv(voci: List[dict]) -> str:
    """For a spreadsheet: one line for each action. A cell never begins like a formula."""
    colonne = ("started", "agent", "title", "why", "decided_by", "status", "gain", "bytes", "before", "after", "changes", "undone", "taken")

    def cella(x: Any) -> str:
        t = "; ".join(x) if isinstance(x, list) else "" if x is None else str(x)
        t = "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r") else t
        return '"' + t.replace('"', '""') + '"'
    righe = [",".join(colonne)]
    for v in voci:
        c = v["verify"] or {}
        righe.append(",".join(cella({"before": c.get("before"), "after": c.get("after"), "agent": v["name"]}.get(k, v.get(k))) for k in colonne))
    return "\ufeff" + "\r\n".join(righe) + "\r\n"
