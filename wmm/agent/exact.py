"""Exact undo for settings that no registry value of ours describes (2.30): the preferences of Defender, the profiles of the firewall,
the auto-tuning of TCP and the DNS servers of the adapters. They are read from Windows before a fix changes them and written back
through Windows, never through its registry. ready() says whether the way back of a fix can be read now: without it no agent starts it alone."""
from __future__ import annotations

import re
import subprocess
from typing import Callable, Dict, List, Optional
from uuid import UUID

from . import doh, undo

# {preference: {number Windows gives: word Set-MpPreference takes}}
PREFERENCES: Dict[str, Dict[int, str]] = {
    "PUAProtection": {0: "Disabled", 1: "Enabled", 2: "AuditMode"},
    "EnableNetworkProtection": {0: "Disabled", 1: "Enabled", 2: "AuditMode"},
    "EnableControlledFolderAccess": {0: "Disabled", 1: "Enabled", 2: "AuditMode", 3: "BlockDiskModificationOnly", 4: "AuditDiskModificationOnly"},
}
PROFILES = ("Domain", "Private", "Public")
SWITCH = ("True", "False", "NotConfigured")
TUNING = ("Disabled", "HighlyRestricted", "Restricted", "Normal", "Experimental")
TIMEOUT = 45


def _ps(script: str) -> str:
    from .tools import powershell_command
    finito = subprocess.run(powershell_command(script), capture_output=True, text=True, timeout=TIMEOUT, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (finito.stdout or "").strip()


PS = _ps  # replaced in tests


# ---------- reading ----------

def _preference(voce: dict) -> Optional[int]:
    testo = PS(f"$m = Get-MpPreference -ErrorAction Stop; [int]$m.{_known(voce['name'], PREFERENCES)}")
    return int(testo) if testo.isdigit() else None


def _profiles() -> Dict[str, str]:
    righe = PS("Get-NetFirewallProfile | ForEach-Object { \"$($_.Name)=$($_.Enabled)\" }")
    return {n: v for n, v in re.findall(r"^(\w+)=(\w+)\s*$", righe, re.M) if n in PROFILES and v in SWITCH}


def _tuning(voce: dict) -> Optional[str]:
    testo = PS("(Get-NetTCPSetting -SettingName Internet -ErrorAction Stop).AutoTuningLevelLocal")
    return testo if testo in TUNING else None


def _adapters() -> List[str]:
    """The adapters a DNS fix writes on: the physical ones that are connected (as ottimizza_pc.imposta_dns)."""
    righe = PS("Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | ForEach-Object { \"$($_.InterfaceGuid)\" }")
    return [str(UUID(r.strip())) for r in righe.splitlines() if r.strip()]


# ---------- before a fix ----------

def _defender(nome: str) -> Callable[[undo.Journal], None]:
    return lambda giornale: giornale.record_other("defender", {"name": nome}, _preference({"name": nome}))


def _firewall(giornale: undo.Journal) -> None:
    for nome, acceso in _profiles().items():
        giornale.record_other("firewall_profile", {"name": nome}, acceso)


def _dns(giornale: undo.Journal) -> None:
    for guid in _adapters():
        for v6 in (False, True):
            giornale.record_other("dns", {"guid": guid, "v6": v6}, doh.READ(guid, v6))


DECLARERS: Dict[str, Callable[[undo.Journal], None]] = {
    "security.pua_protection": _defender("PUAProtection"), "security.network_protection": _defender("EnableNetworkProtection"),
    "security.ransomware_audit": _defender("EnableControlledFolderAccess"), "security.firewall_on": _firewall,
    "network.autotuning_normal": lambda giornale: giornale.record_other("autotuning", {}, _tuning({})),
    **{f"network.dns_{chi}": _dns for chi in ("auto", "cloudflare", "google", "quad9", "adguard")},
}


def ready(action_id: str) -> bool:
    """Whether what this fix is about to change can be read, so that it can be put back. The others write in the journal by themselves."""
    if action_id not in DECLARERS:
        return True
    giornale = undo.Journal()
    try:
        DECLARERS[action_id](giornale)
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return bool(giornale.entries) and all(v["existed"] for v in giornale.entries)


# ---------- going back ----------

def _known(valore, ammessi):
    """What goes into a command is one of our words, whatever the database holds."""
    if valore not in ammessi:
        raise OSError("invalid undo entry")
    return valore


def _write_preference(voce: dict) -> None:
    nome = _known(voce["name"], PREFERENCES)
    PS(f"Set-MpPreference -{nome} {PREFERENCES[nome][_known(voce['value'], PREFERENCES[nome])]}")


def _write_profile(voce: dict) -> None:
    PS(f"Set-NetFirewallProfile -Name {_known(voce['name'], PROFILES)} -Enabled {_known(voce['value'], SWITCH)}")


def _write_tuning(voce: dict) -> None:
    PS(f"netsh int tcp set global autotuninglevel={_known(voce['value'], TUNING).lower()}")


undo.OTHER_READERS.update(defender=_preference, firewall_profile=lambda voce: _profiles().get(voce["name"]), autotuning=_tuning)
undo.OTHER_RESTORERS.update(defender=_write_preference, firewall_profile=_write_profile, autotuning=_write_tuning)
undo.DECLARERS.update(DECLARERS)
