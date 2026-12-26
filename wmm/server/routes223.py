"""2.23, support: the printers and their queues, how long the PC and its programs are used, the rescue USB drive.
AgentHelp is mixed into Agent, HandlerHelp into Handler (api.py); permissions.py merges RULES.

The names of the documents that wait in a queue, and who uses the PC and for how long, are about people: the first are
shown only to who may manage the queue, the second needs the page of the users too. Neither is written in History."""
from __future__ import annotations

import subprocess
from typing import Any, Optional

from ..agent import accounts, printers, processes, rescue, usage
from .errors import ApiError
from .routes220 import as_system

ERRORS = (printers.PrinterError, rescue.RescueError)
QUEUE = "run.services.moderate"
REMOVE = "run.services.high"
PRINTER_ACTIONS = {
    "default": ("printers.default", "Default printer: {}", "safe", printers.set_default),
    "pause": ("printers.pause", "Printer paused: {}", "safe", lambda n: printers.command(n, "pause")),
    "resume": ("printers.resume", "Printer resumed: {}", "safe", lambda n: printers.command(n, "resume")),
    "purge": ("printers.purge", "Queue emptied: {}", "moderate", lambda n: printers.command(n, "purge")),
    "test": ("printers.test", "Test page printed: {}", "safe", printers.test_page),
    "remove": ("printers.remove", "Printer removed: {}", "high", printers.remove),
}


class AgentHelp:
    """Mixed into Agent; the meter is made the first time it is used (AgentSpeed._part)."""
    _part: Any

    @property
    def meter(self) -> usage.Meter:
        agente: Any = self
        return self._part("meter", lambda: usage.Meter(agente.data_dir))

    def start_help(self) -> None:
        """Called by the program when it starts to serve, not by the tests."""
        if self.meter.enabled():
            self.meter.start()


class HandlerHelp:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _body: Any
    _json: Any
    _confirmed: Any
    _audit: Any
    _connected: Any

    def _help(self, funzione, *a, **k):
        try:
            return funzione(*a, **k)
        except ERRORS as errore:
            raise ApiError(getattr(errore, "status", 409), str(errore)) from None
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(502, (getattr(errore, "strerror", None) or str(errore))[:300]) from None

    def _help_change(self, action_id: str, descrizione: str, cambia) -> dict:
        def protetto() -> dict:
            try:
                return cambia()
            except ERRORS as errore:
                raise processes.ControlError(str(errore)) from None
        return self.agent._logged_change(action_id, descrizione, protetto)

    def _may(self, permesso: str) -> bool:
        return self.user is None or accounts.has(self.user, permesso)

    # ---------- printers ----------

    def printers_get(self, query):
        titoli = self._may(QUEUE) if self.user is not None else self._connected()
        self._json(200, {"printers": self._help(printers.listing, titoli), "mine": not as_system()})

    def printers_action(self, query):
        corpo = self._body()
        azione, nome = corpo.get("action"), corpo.get("name")
        if azione not in PRINTER_ACTIONS or not isinstance(nome, str) or not 0 < len(nome) <= 500:
            raise ApiError(400, "Choose a printer from the list.")
        ident, testo, rischio, fai = PRINTER_ACTIONS[azione]
        if rischio == "high" and not self._may(REMOVE):
            raise ApiError(403, f"Your role does not allow this ({REMOVE}).")
        self._confirmed(corpo, ident, rischio)
        if azione == "default" and as_system():
            raise ApiError(409, "The default printer is different for each person: open the console from your own desktop to change it.")
        self._json(200, self._help_change(ident, testo.format(nome)[:300], lambda: fai(nome)))

    def printers_job(self, query):
        corpo = self._body()
        azione, nome = corpo.get("action"), corpo.get("name")
        if azione not in printers.JOB_COMMANDS or not isinstance(nome, str) or not 0 < len(nome) <= 500:
            raise ApiError(400, "Choose a document from the queue.")
        self._confirmed(corpo, "printers.job", "safe")
        testo = {"pause": "Document paused", "resume": "Document resumed", "restart": "Document printed again", "cancel": "Document cancelled"}[azione]
        self._json(200, self._help_change("printers.job", f"{testo}: {nome}"[:300], lambda: printers.job(nome, corpo.get("id"), azione)))

    # ---------- time of use ----------

    def usage_get(self, query):
        giorni = query.get("days", "7")
        if giorni not in [str(g) for g in usage.PERIODS]:
            raise ApiError(400, "The period is 1, 7 or 30 days.")
        self._json(200, dict(self.agent.meter.view(int(giorni)), system=as_system()))

    def usage_history(self, query):
        self._json(200, self._help(usage.history))

    def usage_put(self, query):
        acceso = self._body().get("enabled")
        if not isinstance(acceso, bool):
            raise ApiError(400, "Say whether to count: true or false.")
        self.agent.meter.turn(acceso)
        self._audit("usage.on" if acceso else "usage.off", "Time of use")
        self._json(200, {"enabled": acceso})

    def usage_delete(self, query):
        self.agent.meter.erase()
        self._audit("usage.erase", "Time of use")
        self._json(200, {"ok": True})

    # ---------- rescue drive ----------

    def rescue_get(self, query):
        self._json(200, {"environment": rescue.environment(), "drives": self._help(rescue.drives), "admin": self.agent.admin, "screen": not as_system()})

    def rescue_wizard(self, query):
        if as_system():
            raise ApiError(409, "The console runs in the background and cannot open a window: look for \"Create a recovery drive\" in Start.")
        if self.agent.preview:
            self._json(200, {"preview": True})
            return
        self._json(200, self._help(rescue.wizard))

    def rescue_tools(self, query):
        corpo = self._body()
        self._confirmed(corpo, "integrity.rescue", "safe")
        lettera, lingua = str(corpo.get("drive") or ""), str(corpo.get("lang") or "en")
        if lettera not in [d["letter"] for d in self._help(rescue.drives)]:
            raise ApiError(409, "This USB drive is no longer connected.")

        def fai() -> str:
            r = rescue.add_tools(lettera, lingua, corpo.get("drivers") is not False)
            return f"The rescue menu is on the USB drive {lettera}: with {r['drivers']} driver{'' if r['drivers'] == 1 else 's'}." + (f" Not copied: {', '.join(r['errors'][:5])}." if r["errors"] else "")
        self._json(202, self.agent.upkeep_start("integrity.rescue", f"Rescue menu on the USB drive {lettera}:", fai))


HELP_ROUTES = [
    ("GET", "/printers", HandlerHelp.printers_get),
    ("POST", "/printers/action", HandlerHelp.printers_action),
    ("POST", "/printers/job", HandlerHelp.printers_job),
    ("GET", "/usage", HandlerHelp.usage_get),
    ("PUT", "/usage", HandlerHelp.usage_put),
    ("DELETE", "/usage", HandlerHelp.usage_delete),
    ("GET", "/usage/history", HandlerHelp.usage_history),
    ("GET", "/rescue", HandlerHelp.rescue_get),
    ("POST", "/rescue/wizard", HandlerHelp.rescue_wizard),
    ("POST", "/rescue/tools", HandlerHelp.rescue_tools),
]

_WHO = ("view.performance", "users.view")
RULES = {
    "printers_get": "view.hardware", "printers_action": ("view.hardware", QUEUE), "printers_job": ("view.hardware", QUEUE),
    "usage_get": _WHO, "usage_history": _WHO, "usage_put": _WHO + ("settings.edit",), "usage_delete": _WHO + ("settings.edit",),
    "rescue_get": "view.integrity", "rescue_wizard": ("view.integrity", "run.integrity.safe"), "rescue_tools": ("view.integrity", "run.integrity.safe"),
}
