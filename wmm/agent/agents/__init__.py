"""The agents (2.27), a team of twenty since 2.28. An agent reads its part of the PC, compares it with its playbook and hands
in proposals; it never changes anything by itself. Above the agents: the coordinator makes one plan of the proposals of
all and picks who answers a question, the supervisor decides what may start without asking, and only the rounds run it, one
action at a time, through JobManager.

    roster.py       who they are and what they look after
    playbook.py     what an agent knows how to do, and what it can cost (wmm/data/playbooks/<agent>.json)
    observe.py      what is true on this PC now, and the proposals that follow from it
    coordinator.py  duplicates, opposites, order, limits of a round
    supervisor.py   the rules that no playbook and no model can loosen
    state.py        what the person chose (dati/agents.json)
    ledger.py       rounds and proposals (wmm.db)
    rounds.py       a round from start to end
    chat.py         a conversation: who answers, what it looks at, what it proposes; and the tasks for later
    words.py        what a message asks, understood without a model
    talk.py         what a model is told and the few moves it can make
    models.py       the models on this PC, in the network or outside, their keys and the daily limit
    scrub.py        what never leaves this PC
    research.py     Microsoft Learn and Super User, and the notes for the next time"""
from __future__ import annotations

from .roster import TEAM

AGENTS = tuple(TEAM)  # their ids, in the order of the page
