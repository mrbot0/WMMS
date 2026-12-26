"""Passwords already stolen from some site (2.22), without the password ever leaving the page.

The page of the console makes the fingerprint (SHA-1) of the password and sends here only its first five characters. The
free service Pwned Passwords answers with every stolen fingerprint that starts like that, about a thousand; the page looks
for its own among them. Neither the service nor this program can tell which one was looked for: the answer is also padded
with false ones, so its length says nothing either."""
from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.request
from typing import Callable, Dict

URL = "https://api.pwnedpasswords.com/range/"
MAX_BYTES = 2 << 20


class PwnedError(RuntimeError):
    status = 502


def _get(url: str) -> str:
    richiesta = urllib.request.Request(url, headers={"Add-Padding": "true", "User-Agent": "WindowsMaintenanceManager"})
    with urllib.request.urlopen(richiesta, timeout=15, context=ssl.create_default_context()) as risposta:
        return risposta.read(MAX_BYTES).decode("ascii", "replace")


def ending(inizio: str, get: Callable[[str], str] = _get) -> Dict[str, int]:
    """{rest of the fingerprint: how many times it was found} for the five characters given."""
    if not isinstance(inizio, str) or not re.fullmatch(r"[0-9A-F]{5}", inizio):
        raise ValueError("Only the first five characters of the fingerprint are accepted.")
    try:
        testo = get(URL + inizio)
    except (urllib.error.URLError, OSError) as e:
        raise PwnedError(f"The service of the stolen passwords does not answer: {getattr(e, 'reason', e)}"[:200]) from None
    trovati = {m[1]: int(m[2]) for m in re.finditer(r"^([0-9A-F]{35}):(\d{1,12})\s*$", testo, re.M)}
    if not trovati:
        raise PwnedError("The service of the stolen passwords gave an answer that cannot be read.")
    return {k: n for k, n in trovati.items() if n}  # the false ones have 0
