"""2.26: the language chosen at the first start, for the whole program: every browser that did not pick its own, the
console on the phone, the icon next to the clock, the alerts and the weekly report. The setup chooses it too
(wmm/setup.py). 2.29: the end too, the removal of the program from its own console (wmm/uninstall.py).
AgentStart is mixed into Agent, HandlerStart into Handler (api.py); permissions.py merges RULES."""
from __future__ import annotations

import os
from typing import Any

from .. import ROOT, uninstall
from ..agent import appsettings, shutdown, tray
from .errors import ApiError

LANGUAGES = ("it", "en")


def dress(html: str, data_dir) -> str:
    """The page knows the language before its scripts start: data-lang when somebody chose it, else data-lang-ask with
    the language of Windows, to be proposed first."""
    scelta = appsettings.load(data_dir)["console_lang"]
    segno = f'lang="{scelta}" data-lang="{scelta}"' if scelta else f'lang="en" data-lang-ask="{tray.language()}"'
    return html.replace('<html lang="en">', f"<html {segno}>", 1)


class AgentStart:
    """Mixed into Agent."""

    def choose_language(self, lingua) -> dict:
        """Only the first time: later it is a setting like the others, with the permissions of the settings."""
        agente: Any = self
        if lingua not in LANGUAGES:
            raise ApiError(400, "Language: it or en.")
        if appsettings.load(agente.data_dir)["console_lang"]:
            raise ApiError(409, "The language was already chosen: change it in Settings › App.")
        try:
            appsettings.save(agente.data_dir, {"console_lang": lingua})
        except OSError as errore:
            raise ApiError(500, f"The language could not be saved: {errore}") from None
        self.speak()
        return {"lang": lingua}

    def speak(self) -> None:
        """The icon next to the clock follows the setting at once."""
        agente: Any = self
        icona, lingua = agente.__dict__.get("_tray"), appsettings.load(agente.data_dir)["console_lang"]
        if icona is not None:
            icona.words = tray.WORDS[lingua or tray.language()]


    # ---------- the end ----------

    def removal(self) -> dict:
        """What the removal takes away and what it leaves."""
        agente: Any = self
        return uninstall.facts(ROOT, agente.data_dir)

    def remove_program(self, corpo: dict) -> dict:
        """This console closes; another process waits for its end and removes the program. Always confirmed by the person."""
        agente: Any = self
        agente._guard_changes()
        if corpo.get("confirmed") is not True:
            raise ApiError(400, "Confirm the removal of the program.")
        cosa = self.removal()
        if cosa["refusal"]:
            raise ApiError(409, cosa["refusal"])
        if agente.jobs.busy or agente.progress() or shutdown.scheduled_run_active(os.getpid()):
            raise ApiError(409, "Something is in progress: wait for its end, or stop it from Activity.")
        dati = corpo.get("delete_data") is True

        def cambia() -> dict:
            uninstall.launch(ROOT, dati, os.getpid())
            agente._schedule_shutdown()
            return {"removing": True, "kind": cosa["kind"], "delete_data": dati}
        return agente._logged_change("agent.uninstall", "Windows Maintenance Manager removed from this PC" + (", with its data" if dati else ", the data stays"), cambia)


class HandlerStart:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    _json: Any
    _body: Any
    _check_change: Any

    def language_choose(self, query):
        """The language of the first start: only until somebody chooses one"""
        self._json(200, self.agent.choose_language(self._body().get("lang")))


    def removal_get(self, query):
        """What the removal of the program takes away, and what it leaves on the PC"""
        self._json(200, self.agent.removal())

    def removal_post(self, query):
        """Closes the console and removes the program; history, settings and backups only with delete_data"""
        corpo = self._body()
        # Without its data nothing can be undone any more: a high-risk change for the rules of Settings › Runs.
        self._check_change("agent.uninstall", "integrity", "high" if corpo.get("delete_data") is True else "moderate", corpo)
        self._json(200, self.agent.remove_program(corpo))


START_ROUTES = [("POST", r"/language", HandlerStart.language_choose), ("GET", r"/agent/uninstall", HandlerStart.removal_get),
                ("POST", r"/agent/uninstall", HandlerStart.removal_post)]
_END = ("agent.control", "settings.security")  # the first closes the console, the second only administrators have
RULES = {"removal_get": _END, "removal_post": _END}
