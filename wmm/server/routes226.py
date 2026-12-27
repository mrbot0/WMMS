"""2.26: the language chosen at the first start, for the whole program: every browser that did not pick its own, the
console on the phone, the icon next to the clock, the alerts and the weekly report. The setup chooses it too
(wmm/setup.py). AgentStart is mixed into Agent, HandlerStart into Handler (api.py); permissions.py merges RULES."""
from __future__ import annotations

from typing import Any

from ..agent import appsettings, tray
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


class HandlerStart:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    _json: Any
    _body: Any

    def language_choose(self, query):
        """The language of the first start: only until somebody chooses one"""
        self._json(200, self.agent.choose_language(self._body().get("lang")))


START_ROUTES = [("POST", r"/language", HandlerStart.language_choose)]
