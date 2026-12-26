"""No internet for one program (2.21): two rules of Windows Firewall, out and in, with a name that starts with WMM.

The rules are read from the registry, where they look the same in every language. Programs of Windows, this console and the
Python that runs it are refused: without network they break the PC, or the page that could undo it."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import winreg
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import undo

PREFIX = "WMM block - "
RULES_KEY = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules"
PROFILES_KEY = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"


class BlockError(ValueError):
    status = 409


def rule_name(percorso: str) -> str:
    return f"{PREFIX}{Path(percorso).name} {hashlib.sha256(os.path.normcase(percorso).encode()).hexdigest()[:8]}"


def _netsh(argomenti: List[str]) -> None:
    esito = subprocess.run(["netsh", "advfirewall", "firewall", *argomenti], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if esito.returncode and argomenti[0] == "add":
        raise OSError((esito.stdout or esito.stderr).strip()[-300:] or "netsh refused the rule")


NETSH: Callable[[List[str]], None] = _netsh  # replaced in tests


def parse_rules(testi: List[str]) -> Dict[str, dict]:
    """The programs blocked by this console: path -> {directions, on}."""
    fuori: Dict[str, dict] = {}
    for testo in testi:
        campi = dict(p.split("=", 1) for p in testo.split("|") if "=" in p)
        if not campi.get("Name", "").startswith(PREFIX) or campi.get("Action") != "Block" or not campi.get("App"):
            continue
        percorso = os.path.expandvars(campi["App"])
        r = fuori.setdefault(os.path.normcase(percorso), {"path": percorso, "on": True, "directions": []})
        r["directions"].append(campi.get("Dir", ""))
        r["on"] = r["on"] and campi.get("Active", "TRUE").upper() == "TRUE"
    return fuori


def _stored() -> List[str]:
    testi = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, RULES_KEY) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                valore = winreg.EnumValue(k, i)[1]
                if isinstance(valore, str) and PREFIX in valore:
                    testi.append(valore)
    except OSError:
        pass
    return testi


STORED: Callable[[], List[str]] = _stored


def blocked() -> List[dict]:
    return sorted(({"path": r["path"], "name": Path(r["path"]).name, "on": r["on"] and "Out" in r["directions"], "exists": os.path.exists(r["path"])}
                   for r in parse_rules(STORED()).values()), key=lambda r: r["name"].lower())


def firewall_off() -> List[str]:
    """The profiles where Windows Firewall is off: there a block does nothing."""
    spenti = []
    for chiave, nome in (("StandardProfile", "Private"), ("PublicProfile", "Public"), ("DomainProfile", "Domain")):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, PROFILES_KEY + "\\" + chiave) as k:
                if not winreg.QueryValueEx(k, "EnableFirewall")[0]:
                    spenti.append(nome)
        except OSError:
            continue
    return spenti


def check(percorso: str) -> str:
    p = str(percorso or "").strip().strip('"')
    if not re.fullmatch(r"[A-Za-z]:\\[^<>\"|?*\x00-\x1f%]{1,400}\.exe", p, re.I) or ".." in p:
        raise BlockError("Choose a program of this PC: the whole path of its .exe file.")
    if not os.path.isfile(p):
        raise BlockError("This program is no longer there.")
    vero = os.path.realpath(p)
    finestre = os.path.realpath(os.environ.get("SystemRoot", r"C:\Windows"))
    if os.path.normcase(vero).startswith(os.path.normcase(finestre) + os.sep):
        raise BlockError("This program belongs to Windows: without network the PC stops working well.")
    propri = {os.path.normcase(os.path.realpath(x)) for x in (sys.executable, getattr(sys, "_base_executable", "") or sys.executable)}
    if os.path.normcase(vero) in propri or os.path.normcase(vero).startswith(os.path.normcase(str(Path(__file__).resolve().parents[2])) + os.sep):
        raise BlockError("This is the program that runs this console.")
    return vero


def _write(percorso: str, acceso: bool) -> None:
    nome = rule_name(percorso)
    NETSH(["delete", "rule", f"name={nome}"])
    if acceso:
        for verso in ("out", "in"):
            NETSH(["add", "rule", f"name={nome}", f"dir={verso}", "action=block", f"program={percorso}", "enable=yes", "profile=any"])


def _read(voce: dict) -> Optional[bool]:
    return os.path.normcase(voce["path"]) in parse_rules(STORED())


def _restore(voce: dict) -> None:
    if voce.get("value"):
        try:
            check(voce["path"])  # a rule is never put back for something that is not a program any more
        except BlockError as e:
            raise OSError(str(e)) from None
    _write(str(voce["path"]), bool(voce.get("value")))


undo.OTHER_READERS["firewall"] = _read
undo.OTHER_RESTORERS["firewall"] = _restore


def _remember(percorso: str) -> None:
    diario = undo._journal()
    if diario is not None:
        voce = {"path": percorso}
        diario.record_other("firewall", voce, _read(voce))


def block(percorso: str) -> dict:
    p = check(percorso)
    _remember(p)
    _write(p, True)
    if not _read({"path": p}):
        raise OSError("Windows did not keep the rule: another firewall or a policy may manage it.")
    return {"path": p, "blocked": True, "firewall_off": firewall_off()}


def allow(percorso: str) -> dict:
    """Takes away only the rules made here."""
    p = str(percorso or "").strip()
    presente = parse_rules(STORED()).get(os.path.normcase(p))
    if presente is None:
        raise BlockError("This program is not blocked by this console.")
    _remember(presente["path"])
    _write(presente["path"], False)
    return {"path": presente["path"], "blocked": False}
