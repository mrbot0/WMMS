"""One agent for each area (2.27). An agent reads its area, compares it with its playbook and hands in proposals; it never
changes anything by itself. Above the agents: the coordinator makes one plan of the proposals of all, the supervisor
decides what may start without asking, and only the rounds run it, one action at a time, through JobManager.

    playbook.py     what an agent knows how to do, and what it can cost (wmm/data/playbooks/<area>.json)
    observe.py      what is true on this PC now, and the proposals that follow from it
    coordinator.py  duplicates, opposites, order, limits of a round
    supervisor.py   the rules that no playbook can loosen
    state.py        what the person chose (dati/agents.json)
    ledger.py       rounds and proposals (wmm.db)
    rounds.py       a round from start to end"""
from __future__ import annotations

AREAS = ("storage", "network", "security")  # the areas that have a playbook, in the order of the page
