"""2.27: the agents: what they do and propose, what the person allows, the answers to their proposals.
AgentAgents is mixed into Agent, HandlerAgents into Handler (api.py); permissions.py merges RULES and PERSONAL."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from ..agent.agents import AGENTS, playbook, register, state, supervisor
from ..agent.agents.observe import conditions
from ..agent.agents.roster import TEAM
from ..agent.agents.rounds import AgentsError, Rounds
from ..agent.areas import sees
from .errors import ApiError


class AgentAgents:
    """Mixed into Agent."""

    @property
    def agents(self) -> Rounds:
        agente: Any = self

        def crea() -> Rounds:
            r = Rounds(agente.data_dir, agente.store, agente.machine_id, agente.jobs, agente.scan, agente.admin, agente.progress)
            # What an agent does not know is written down and looked up at the end of the round (routes228).
            r.doubt, r.after = (lambda *cosa: agente.chats.doubt(*cosa)), (lambda origine: agente.chats.clear_up(origine))
            return r
        return agente._part("agents", crea)

    def agents_tick(self) -> Optional[str]:
        """Every minute; nothing is made nor read while the agents are off."""
        agente: Any = self
        return self.agents.tick() if state.load(agente.data_dir)["on"] else None

    def agents_waiting(self, see: Callable[[str], bool] = lambda area: True) -> int:
        """How many proposals wait for an answer: the number beside the page in the menu."""
        agente: Any = self
        return sum(Rounds.visible(p["action_id"], see) for p in self.agents.ledger.items(("waiting",))) if state.load(agente.data_dir)["on"] else 0

    def agents_of_runs(self, runs: List[dict]) -> List[dict]:
        """The runs of History, each one started for an agent with its name, its reason and who said yes."""
        nostre = [r["id"] for r in runs if r["origin"] == "agent"]
        proposte: Dict[int, dict] = self.agents.ledger.of_runs(nostre) if nostre else {}
        return [dict(r, agent=dict({k: proposte[r["id"]][k] for k in ("agent", "why", "template", "figures", "decided_by")}, name=TEAM[proposte[r["id"]]["agent"]].name if proposte[r["id"]]["agent"] in TEAM else "")) if r["id"] in proposte else r for r in runs]


class HandlerAgents:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _json: Any
    _body: Any
    _check_tools: Any
    _check_role_tools: Any
    _may_undo: Any
    _send: Any

    def _who(self) -> str:
        return (self.user or {}).get("username", "local")

    def _note(self, cosa: str, su: str, dettaglio: str = "") -> None:
        self.agent.accounts.audit(self._who(), cosa, su, dettaglio[:500])

    def _ask(self, fai, *argomenti):
        """An answer to a proposal, with the errors of the agents in the words of the API."""
        try:
            return fai(*argomenti)
        except KeyError:
            raise ApiError(404, "Proposal not found.") from None
        except AgentsError as errore:
            raise ApiError(409, str(errore)) from None

    def agents_get(self, query):
        """The agents, what they are doing, what waits for an answer and what they did"""
        self._json(200, self.agent.agents.view(sees(self.user)))

    def agents_put(self, query):
        """Turns the agents on or off, says how much each one may do, holds back one action of a playbook"""
        corpo, dove = self._body(), self.agent.data_dir
        modi, voce = corpo.get("modes", {}), corpo.get("entry")
        if not isinstance(modi, dict) or not (voce is None or isinstance(voce, dict)) or not isinstance(corpo.get("on", False), bool):
            raise ApiError(400, "Write what to change: on, modes or entry.")
        if any(x not in AGENTS or m not in state.MODES for x, m in modi.items()) or (voce is not None and voce.get("choice") not in state.CHOICES):
            raise ApiError(400, "Unknown agent or choice.")
        futuri = dict(state.load(dove)["modes"], **modi)
        # Whoever lets an agent act alone must be allowed to run the same actions.
        da_solo = [(a, m) for a, m in futuri.items() if m in supervisor.LEVELS and a in AGENTS and (a in modi or corpo.get("on"))]
        self._check_role_tools([x for a, m in da_solo for x in supervisor.alone(a, m)])
        if voce is not None and voce.get("action_id") not in {a for agente in AGENTS for a in playbook.load(agente).entries}:
            raise ApiError(404, "No agent knows this action.")
        if voce is not None:  # "as the rules say" can let the agent do it alone
            self._check_role_tools([voce["action_id"]])
        for agente, modo in modi.items():
            state.set_mode(dove, agente, modo)
        if voce is not None:
            state.set_entry(dove, voce["action_id"], voce["choice"])
        if "on" in corpo:
            state.set_on(dove, corpo["on"])
        self._note("agents.change", ", ".join(k for k in ("on", "modes", "entry") if k in corpo), str({k: corpo[k] for k in ("on", "modes", "entry") if k in corpo}))
        self.agents_get(query)

    def agents_look(self, query):
        """The agents look now, without waiting for the daily round"""
        self._ask(self.agent.agents.start, "manual")
        self._json(202, self.agent.agents.view(sees(self.user)))

    def agents_stop(self, query):
        """Stops all the agents: nothing else starts, the action already running reaches its end"""
        self.agent.agents.stop()
        self._note("agents.stop", "")
        self.agents_get(query)

    def _proposal(self, numero: int) -> dict:
        """A proposal this person may know about: for the others it is as if it were not there."""
        p = self.agent.agents.ledger.get(numero)
        if p is None or not Rounds.visible(p["action_id"], sees(self.user)):
            raise ApiError(404, "Proposal not found.")
        return p

    def agents_proposal(self, query, ident):
        """One proposal, with what is going on now that would make it better to wait"""
        self._proposal(int(ident))
        p = self._ask(self.agent.agents.open_one, int(ident))
        carta = self.agent.agents.card(p)
        adesso = conditions() if carta.get("avoid") else {}
        self._json(200, dict(carta, now=[c for c in carta.get("avoid", []) if adesso.get(c)]))

    def agents_answer(self, query, ident, risposta):
        """Yes (the action starts, with the permissions and the rules it always has), no for thirty days, or ask me again"""
        giro, numero, corpo = self.agent.agents, int(ident), self._body()
        p = self._proposal(numero)
        if risposta == "approve":
            self._ask(giro.open_one, numero)
            self._check_tools([p["action_id"]], corpo)
            job = self._ask(giro.approve, numero, lambda a: self.agent.start_run([a], bool(corpo.get("confirmed")), origin="agent"), self._who())
            self._note("agents.approve", p["action_id"])
            self._json(202, {"id": job})
            return
        self._check_role_tools([p["action_id"]])
        self._ask(*((giro.refuse, numero, self._who()) if risposta == "refuse" else (giro.ask_again, numero)))
        self._note(f"agents.{risposta}", p["action_id"])
        self.agents_get(query)

    @staticmethod
    def _days(query) -> int:
        try:
            return max(1, min(register.MAX_DAYS, int(query.get("days", register.DAYS))))
        except ValueError:
            raise ApiError(400, "Write how many days as a number.") from None

    def agents_register(self, query):
        """The register: every action of the agents, with its reason, what was there before and after, what it brought and how to go back"""
        dati = self.agent.agents.register(self._days(query), sees(self.user))
        if query.get("format") != "csv":
            self._json(200, dati)
            return
        self._send(200, register.csv(dati["actions"]).encode("utf-8"), "text/csv; charset=utf-8", {"Content-Disposition": 'attachment; filename="wmm-agents-register.csv"'})

    def agents_round_undo(self, query, ident):
        """Puts back everything one round changed, the last action first"""
        try:
            corse = self.agent.agents.to_take_back(int(ident))
        except KeyError:
            raise ApiError(404, "Round not found.") from None
        if not corse:
            raise ApiError(409, "This round changed nothing that can still be put back.")
        for r in corse:  # all or nothing: somebody who may not undo one of them does not undo the others
            self._may_undo(r["id"])
        fatte, no = [], []
        for r in corse:
            try:
                esito = self.agent.undo_run(r["id"])
            except ApiError as errore:
                no.append({"action_id": r["action_id"], "error": str(errore)})
                continue
            if esito["restored"] and not esito.get("preview"):
                self.agent.agents.ledger.taken_back(r["id"], self._who())
            fatte.append(r["action_id"])
            if esito["errors"]:
                no.append({"action_id": r["action_id"], "error": "; ".join(esito["errors"][:3])})
        self._note("agents.round.undo", ident, ", ".join(fatte))
        self._json(200, {"undone": fatte, "errors": no, "preview": self.agent.preview})

    def agents_book(self, query, agent):
        """The playbook of an agent: what it proposes and what it can cost, what it does only if asked, what it can check"""
        if agent not in AGENTS:
            raise ApiError(404, "There is no agent with this name.")
        self._json(200, self.agent.agents.book(agent, sees(self.user)))


AGENT_ROUTES = [
    ("GET", r"/agents", HandlerAgents.agents_get), ("PUT", r"/agents", HandlerAgents.agents_put), ("POST", r"/agents/look", HandlerAgents.agents_look),
    ("POST", r"/agents/stop", HandlerAgents.agents_stop), ("GET", r"/agents/proposals/(\d{1,9})", HandlerAgents.agents_proposal),
    ("POST", r"/agents/proposals/(\d{1,9})/(approve|refuse|again)", HandlerAgents.agents_answer), ("GET", r"/agents/playbook/([a-z]+)", HandlerAgents.agents_book),
    ("GET", r"/agents/register", HandlerAgents.agents_register), ("POST", r"/agents/rounds/(\d{1,9})/undo", HandlerAgents.agents_round_undo),
]
_V = "view.agents"
RULES = {"agents_get": _V, "agents_put": (_V, "agents.manage"), "agents_look": (_V, "scan.run"), "agents_stop": (_V, "agents.manage"), "agents_proposal": _V, "agents_answer": _V, "agents_book": _V,
         "agents_register": _V, "agents_round_undo": (_V, "history.undo")}
PERSONAL = {"agents_get", "agents_proposal", "agents_register"}  # they tell when somebody is in a call or at the PC
