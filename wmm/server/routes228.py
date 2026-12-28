"""2.28: talking with the agents, what they wrote down, what they have to do later, the models that make them think.
AgentTeam is mixed into Agent, HandlerTeam into Handler (api.py); permissions.py merges RULES and PERSONAL."""
from __future__ import annotations

from typing import Any, List, Optional

from ..agent import accounts, actions
from ..agent.agents import chat, models, pool
from ..agent.agents.roster import TEAM
from .errors import ApiError
from .routes227 import sees

LOCAL = "local"  # whoever writes while the accounts are off


def rights(utente: Optional[dict]) -> chat.Rights:
    """The permissions of a user, or of an API token, which has fewer; without accounts everything is allowed."""
    if utente is None:
        return chat.Rights(lambda a: True)
    vede = sees(utente)
    return chat.Rights(lambda a: vede(actions.CATALOG[a].area) and accounts.can_run(utente, actions.CATALOG[a]), vede, accounts.has(utente, "scan.run"), utente["username"], not utente.get("token"))


class AgentTeam:
    """Mixed into Agent."""

    @property
    def chats(self) -> chat.Chats:
        agente: Any = self
        return agente._part("agent_chats", lambda: chat.Chats(agente.agents, agente._assistant_report, agente.agents_person, agente.agents_did))

    @property
    def pulls(self) -> pool.Pulls:
        agente: Any = self
        return agente._part("agent_pulls", lambda: pool.Pulls(agente.data_dir, agente.preview))

    def agents_person(self, ident: str) -> Optional[chat.Rights]:
        """What a person may do now: a task is done with the rights of today, or not at all when they could not use the agents."""
        agente: Any = self
        if not agente.accounts.enabled:
            return rights(None)
        utente = agente.accounts.acting(ident)
        return rights(utente) if accounts.has(utente, "view.agents") else None

    def agents_did(self, chi: str, azione: str) -> None:
        """An action an agent did at once because a person asked for it in a conversation: the audit log says who."""
        agente: Any = self
        agente.accounts.audit(chi, "agents.asked", azione, "")

    def team_tick(self) -> Optional[dict]:
        """Every minute: the tasks of the agents. A task was asked for by a person, so it runs also while the agents look at nothing by themselves."""
        agente: Any = self
        return self.chats.tick() if chat.Tasks(agente.store, agente.machine_id).items() else None


class HandlerTeam:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _json: Any
    _body: Any
    _ask: Any
    _note: Any

    def _person(self) -> str:
        """Whose conversations and notes these are. An API token has its own: it must not read what its limits keep from it."""
        utente = self.user or {}
        return f"token:{utente['token']}" if utente.get("token") else str(utente.get("id") or LOCAL)

    def _manages(self) -> bool:
        return self.user is None or accounts.has(self.user, "agents.manage")

    def _notes(self) -> List[dict]:
        """The notes of this person, and those of everybody about the areas they can see."""
        return [n for n in self.agent.chats.notes.items(person=self._person()) if n["person"] or chat.common(n["agent"], sees(self.user))]

    def _with(self, talk: str) -> str:
        if talk != chat.TEAM_TALK and talk not in TEAM:
            raise ApiError(404, "There is no agent with this name.")
        return talk

    def agents_talks(self, query):
        """The conversations with the agents: the last message of each one and how many were not read"""
        self._json(200, {"talks": self.agent.chats.talks(self._person())})

    def agents_talk(self, query, talk):
        """A conversation with an agent, or with the team: its messages, the proposals in them, what the agent is doing now"""
        self._json(200, self.agent.chats.view(self._person(), self._with(talk), sees(self.user)))

    def agents_say(self, query, talk):
        """Writes to an agent, or to the team: the answer arrives in the conversation"""
        corpo = self._body()
        if not isinstance(corpo.get("text"), str):
            raise ApiError(400, "Write a message.")
        self._ask(self.agent.chats.send, self._person(), self._with(talk), corpo["text"], str(corpo.get("lang") or "en"), rights(self.user))
        self._json(202, self.agent.chats.view(self._person(), talk, sees(self.user)))

    def agents_hush(self, query, talk):
        """Stops the answer an agent is preparing"""
        self.agent.chats.stop(self._person(), self._with(talk))
        self._json(202, self.agent.chats.view(self._person(), talk, sees(self.user)))

    def agents_forget(self, query, talk):
        """Deletes a conversation; the notes stay"""
        self.agent.chats.clear(self._person(), self._with(talk))
        self._json(200, self.agent.chats.view(self._person(), talk, sees(self.user)))

    def agents_notes(self, query):
        """What the agents learned, the doubts still open and the tasks they will do: those of this person, and what is of everybody"""
        c, io, tutto = self.agent.chats, self._person(), self._manages()
        # Whoever looks after the agents sees that somebody else left a task, and can take it back, but not what they wrote.
        compiti = [dict({k: t[k] for k in ("id", "agent", "every", "created", "next", "last")}, what=t["what"] if t["person"] == io else "", mine=t["person"] == io) for t in c.tasks.items() if tutto or t["person"] == io]
        appunti = [dict({k: v for k, v in n.items() if k != "person"}, mine=n["person"] == io) for n in self._notes()]
        self._json(200, {"notes": appunti, "tasks": compiti, "research": chat.research.allowed(self.agent.data_dir), "keep_days": chat.research.KEEP_DAYS})

    def agents_note_delete(self, query, ident):
        """Deletes a note: the agent will look it up again when it needs it"""
        appunti = self.agent.chats.notes
        n = next((n for n in self._notes() if n["id"] == int(ident)), None)
        if n is None:
            raise ApiError(404, "Note not found.")
        if not n["person"] and not self._manages():
            raise ApiError(403, "This note is of everybody: only who looks after the agents can delete it.")
        appunti.remove(n["id"])
        self._note("agents.note.delete", ident)
        self.agents_notes(query)

    def agents_task_delete(self, query, ident):
        """Takes back a task given to an agent"""
        compiti = self.agent.chats.tasks
        t = next((t for t in compiti.items() if t["id"] == int(ident)), None)
        if t is None or not (self._manages() or t["person"] == self._person()):
            raise ApiError(404, "Task not found.")
        compiti.remove(t["id"])
        self._note("agents.task.delete", ident)
        self.agents_notes(query)

    def agents_models(self, query):
        """The models found on this PC and those of the services with a key, and which one each agent uses"""
        dati = models.view(self.agent.data_dir, "again" in query and self._manages())  # each look asks the services too
        dati["mine"], dati["pool"] = self._manages(), pool.view(self.agent.pulls, dati["servers"])
        self._json(200, dati)

    def _model(self, fai, *argomenti):
        try:
            return fai(self.agent.data_dir, *argomenti)
        except models.ModelError as errore:
            raise ApiError(400, str(errore)) from None

    def agents_models_put(self, query):
        """Chooses the models, the address of another server, the key of a service, how many requests a day"""
        corpo = self._body()
        if not isinstance(corpo.get("agents") or {}, dict) or not isinstance(corpo.get("key") or {}, dict) or any(not isinstance(corpo.get(k) or "", str) for k in ("default", "url")):
            raise ApiError(400, "Unknown model.")
        self._model(models.change, corpo)
        self._note("agents.models", ", ".join(k for k in ("default", "agents", "limit", "url", "key") if k in corpo), str({k: corpo[k] for k in ("default", "agents", "limit", "url") if k in corpo}))
        self.agents_models(query)

    def agents_models_try(self, query):
        """Asks a model a question with a known answer, to see that it works"""
        scelta = self._body().get("model")
        self._json(200, self._model(models.try_it, scelta if isinstance(scelta, str) else ""))

    def agents_pull(self, query):
        """How the download of a model is going"""
        self._json(200, {"pull": self.agent.pulls.state()})

    def agents_pull_start(self, query):
        """Downloads one of the recommended models with Ollama; only those of the list"""
        scelto = self._body().get("model")
        try:
            stato = self.agent.pulls.start(scelto if isinstance(scelto, str) else "")
        except models.ModelError as errore:
            raise ApiError(409, str(errore)) from None
        self._note("agents.models.pull", stato["model"])
        self._json(202, {"pull": stato})

    def agents_pull_stop(self, query):
        """Stops the download; started again, it goes on from where it was"""
        self.agent.pulls.stop()
        self._json(202, {"pull": self.agent.pulls.state()})


_T = r"([a-z]{2,20})"
TEAM_ROUTES = [
    ("GET", r"/agents/talks", HandlerTeam.agents_talks), ("GET", rf"/agents/talks/{_T}", HandlerTeam.agents_talk), ("POST", rf"/agents/talks/{_T}", HandlerTeam.agents_say),
    ("POST", rf"/agents/talks/{_T}/stop", HandlerTeam.agents_hush), ("DELETE", rf"/agents/talks/{_T}", HandlerTeam.agents_forget),
    ("GET", r"/agents/notes", HandlerTeam.agents_notes), ("DELETE", r"/agents/notes/(\d{1,9})", HandlerTeam.agents_note_delete), ("DELETE", r"/agents/tasks/(\d{1,9})", HandlerTeam.agents_task_delete),
    ("GET", r"/agents/models", HandlerTeam.agents_models), ("PUT", r"/agents/models", HandlerTeam.agents_models_put), ("POST", r"/agents/models/try", HandlerTeam.agents_models_try),
    ("GET", r"/agents/models/pull", HandlerTeam.agents_pull), ("POST", r"/agents/models/pull", HandlerTeam.agents_pull_start), ("POST", r"/agents/models/pull/stop", HandlerTeam.agents_pull_stop),
]
_V = "view.agents"
RULES = {"agents_talks": _V, "agents_talk": _V, "agents_say": _V, "agents_hush": _V, "agents_forget": _V, "agents_notes": _V, "agents_note_delete": _V, "agents_task_delete": _V,
         "agents_models": _V, "agents_models_put": (_V, "agents.manage"), "agents_models_try": (_V, "agents.manage"),
         "agents_pull": _V, "agents_pull_start": (_V, "agents.manage"), "agents_pull_stop": (_V, "agents.manage")}
PERSONAL = {"agents_talks", "agents_talk", "agents_notes", "agents_models"}
