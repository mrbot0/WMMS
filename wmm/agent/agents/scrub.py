"""What tells who a person is, taken out of a text before it leaves this PC (2.28): for a model of somebody else, for a
search on the internet. The meaning stays: "the profile of [user] is damaged" can still be answered."""
from __future__ import annotations

import ctypes
import ipaddress
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Match, Optional, Pattern, Tuple

PATTERNS: Tuple[Tuple[Pattern[str], str], ...] = (
    # What has its name written before: the network, the serial number, the password. First, because the value can be anything.
    (re.compile(r"(?im)(\bb?ssid(?: +\d+)?\"?\s*[:=][ \t]*)[^\r\n,;}]+"), r"\1[network]"),
    (re.compile(r"(?im)^([ \t]*(?:all user profile|current user profile|tutti i profili utente|profilo utente corrente)[ \t]*:[ \t]*)\S[^\r\n]*"), r"\1[network]"),
    (re.compile(r"(?i)(\b(?:serial(?: ?(?:number|no\.?))?|numero di serie|seriale|service ?tag|asset ?tag|uuid|s/n)\"?\s*[:=][ \t]*)[^\r\n,;}|]+"), r"\1[serial]"),
    (re.compile(r"(?i)(\b(?:password|passwd|pwd|passphrase|api[ _-]?key|token|secret)\"?\s*[:=][ \t]*)[^\s,;}]+"), r"\1[key]"),
    (re.compile(r"(?i)\bbearer\s+[\w.~+/=-]{8,}"), "Bearer [key]"),
    (re.compile(r"\b(?:\d{6}-){7}\d{6}\b"), "[key]"),  # the recovery key of BitLocker
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?i)([a-z]:[\\/]+(?:users|utenti)[\\/]+)(?!public\b|default\b|all users\b)[^\\/:*?\"<>|\r\n]+"), r"\1[user]"),
    (re.compile(r"(?i)\b(AzureAD|MicrosoftAccount)\\[^\s\\/:*?\"<>|,;]+"), r"\1\\[user]"),
    (re.compile(r"\\\\[\w.$-]+\\[^\s\"<>|]*"), "[share]"),
    (re.compile(r"\bS-1-5-21(?:-\d+){3,5}\b"), "[account]"),
    (re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "[card]"),
    (re.compile(r"\b(?:[A-Z0-9]{5}-){4}[A-Z0-9]{5}\b"), "[key]"),
    (re.compile(r"\b(?:sk|pk|ghp|gho|xox[abp]|AIza)[\w-]{16,}\b"), "[key]"),
    # Four groups of figures: an address, unless "version" or "build" comes before.
    (re.compile(r"(?i)(?<![\w.])(?<!version )(?<!versione )(?<!build )(?!0\.0\.0\.0\b|127\.0\.0\.1\b|1\.1\.1\.1\b|1\.0\.0\.1\b|8\.8\.8\.8\b|8\.8\.4\.4\b|255\.)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w.])"), "[address]"),
)
IPV6 = re.compile(r"(?i)(?<![\w:.])[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}(?![\w:])")  # also the hour 12:30:45: _address looks better
TOO_COMMON = {"user", "users", "utente", "admin", "administrator", "amministratore", "system", "public", "guest", "pc", "home", "casa", "windows", "desktop", "laptop", "default", "default user", "all users",
              "defaultaccount", "wdagutilityaccount", "defaultapppool"}
PEOPLE_SECONDS = 600
_PEOPLE: List[Tuple[float, List[str]]] = []
_NETWORKS: List[Tuple[float, List[str]]] = []


def _address(m: Match[str]) -> str:
    try:
        ip = ipaddress.IPv6Address(m.group())
    except ValueError:
        return m.group()
    return m.group() if ip.is_loopback or ip.is_unspecified else "[address]"


class _Account(ctypes.Structure):  # USER_INFO_10
    _fields_ = [("name", ctypes.c_wchar_p), ("comment", ctypes.c_wchar_p), ("note", ctypes.c_wchar_p), ("full_name", ctypes.c_wchar_p)]


def _accounts() -> List[str]:
    """The names of the accounts of this PC, short and in full: any program may read them."""
    if sys.platform != "win32":
        return []
    rete, dove, letti, totale = ctypes.WinDLL("netapi32"), ctypes.POINTER(_Account)(), ctypes.c_uint32(), ctypes.c_uint32()
    esito = rete.NetUserEnum(None, 10, 2, ctypes.byref(dove), 0x100000, ctypes.byref(letti), ctypes.byref(totale), None)
    try:
        return [n for i in range(letti.value) for n in (dove[i].name, dove[i].full_name) if n] if esito in (0, 234) and dove else []  # 234: there are more
    finally:
        if dove:
            rete.NetApiBufferFree(dove)


def people(clock: Optional[float] = None) -> List[str]:
    """Whoever uses this PC: the accounts, and the folders in Users of who signs in with a company."""
    adesso = time.time() if clock is None else clock
    if not _PEOPLE or adesso - _PEOPLE[0][0] > PEOPLE_SECONDS:
        nomi = set()
        try:
            nomi |= {c.name for c in Path(os.path.expanduser("~")).parent.iterdir() if c.is_dir()}
        except OSError:
            pass
        try:
            nomi |= set(_accounts())
        except (OSError, AttributeError):
            pass
        _PEOPLE[:] = [(adesso, sorted(nomi, key=len, reverse=True))]  # "Anna Rossi" before "Anna"
    return _PEOPLE[0][1]


def networks(clock: Optional[float] = None) -> List[str]:
    """The names of the Wi-Fi networks this PC knows: a report writes them in many ways, and in the language of Windows."""
    adesso = time.time() if clock is None else clock
    if not _NETWORKS or adesso - _NETWORKS[0][0] > PEOPLE_SECONDS:
        nomi = set()
        try:
            from .. import wifiqr
            for r in wifiqr.saved():
                nomi |= {str(r.get(k) or "") for k in ("ssid", "profile")}
        except Exception:  # no Wi-Fi, or its service is off
            pass
        _NETWORKS[:] = [(adesso, sorted((n for n in nomi if n), key=len, reverse=True))]
    return _NETWORKS[0][1]


def _names() -> List[Tuple[Pattern[str], str]]:
    """The names of this person, of the others who use this PC, of the PC and of its domain, of its networks."""
    fuori = []
    for valore, posto in [(os.environ.get("USERNAME"), "[user]"), *((n, "[user]") for n in people()), (os.path.basename(os.path.expanduser("~")), "[user]"), (os.environ.get("COMPUTERNAME"), "[pc]"), (os.environ.get("USERDOMAIN"), "[pc]"),
                          (os.environ.get("USERDNSDOMAIN"), "[pc]"), *((n, "[network]") for n in networks())]:
        nome = (valore or "").strip().rstrip("$")
        if len(nome) >= 3 and nome.lower() not in TOO_COMMON:
            fuori.append((re.compile(r"(?i)(?<!\w)" + re.escape(nome) + r"(?!\w)"), posto))
    return fuori


def scrub(testo: str) -> str:
    for modello, posto in PATTERNS:
        testo = modello.sub(posto, testo)
    testo = IPV6.sub(_address, testo)
    for modello, posto in _names():
        testo = modello.sub(posto, testo)
    return testo
