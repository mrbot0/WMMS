"""Turning on another PC of the house from here (2.21), and whether this one can be turned on in the same way.

The "magic packet" is a small broadcast with the hardware address (MAC) of the PC repeated sixteen times: its network card,
still powered, recognises it. It works on the same network only, nearly always with a cable."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import subprocess
import threading
import time
from typing import Callable, Dict, List, Optional

from . import undo
from .netscan import ping
from .tools import powershell_command

WAIT = 150  # seconds: an old PC takes a couple of minutes to answer
SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$svegliano = @(powercfg /devicequery wake_armed)
$voci = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | ForEach-Object {
  $p = Get-NetAdapterPowerManagement -Name $_.Name -ErrorAction SilentlyContinue
  @{ name = $_.Name; description = $_.InterfaceDescription; mac = $_.MacAddress; up = ($_.Status -eq 'Up'); wifi = ($_.PhysicalMediaType -like '*802.11*')
     magic = [string]$p.WakeOnMagicPacket; armed = ($svegliano -contains $_.InterfaceDescription) } })
$veloce = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -ErrorAction SilentlyContinue).HiberbootEnabled
ConvertTo-Json -Compress -Depth 3 @{ adapters = $voci; fast = [bool]$veloce }
"""
SCRIPT_SET = r"""
$ErrorActionPreference = 'Stop'
$s = Get-NetAdapter -Name $env:WMM_ADAPTER
Set-NetAdapterPowerManagement -Name $s.Name -WakeOnMagicPacket $env:WMM_MAGIC
if ($env:WMM_ARMED -eq '1') { powercfg /deviceenablewake $s.InterfaceDescription } else { powercfg /devicedisablewake $s.InterfaceDescription }
exit $LASTEXITCODE
"""


class WakeError(ValueError):
    status = 409


def check_mac(testo: str) -> str:
    pulito = re.sub(r"[^0-9A-Fa-f]", "", str(testo or ""))
    if len(pulito) != 12 or not re.fullmatch(r"[0-9A-Fa-f:.\- ]+", str(testo)):
        raise WakeError("The hardware address has twelve figures, for example 1C-69-7A-12-34-56.")
    mac = "-".join(pulito[i:i + 2] for i in range(0, 12, 2)).upper()
    if int(mac[:2], 16) & 1 or mac == "00-00-00-00-00-00":
        raise WakeError("This hardware address does not belong to a PC.")
    return mac


def packet(mac: str) -> bytes:
    return b"\xff" * 6 + bytes.fromhex(mac.replace("-", "")) * 16


def own_addresses() -> List[str]:
    """The IPv4 addresses of this PC on private networks: the packet leaves from each of them."""
    fuori = []
    for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
        ip = str(info[4][0])
        a = ipaddress.ip_address(ip)
        if a.is_private and not a.is_loopback and not a.is_link_local and ip not in fuori:
            fuori.append(ip)
    return fuori


def send(mac: str, da: Optional[List[str]] = None) -> int:
    dati, quanti = packet(mac), 0
    for ip in da if da is not None else own_addresses():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            try:
                s.bind((ip, 0))
                for porta in (9, 7):
                    s.sendto(dati, ("255.255.255.255", porta))
                quanti += 1
            except OSError:
                continue
    if not quanti:
        raise WakeError("This PC is not connected to a home network.")
    return quanti


class Waker:
    """One PC at a time: the packet is repeated while the PC is asked whether it is there."""

    def __init__(self, invia: Callable[[str], int] = send, chiedi: Callable[[str], Optional[int]] = lambda ip: ping(ip, 800), attesa: float = 3.0, limite: float = WAIT):
        self._send, self._ping, self._pause, self._limit = invia, chiedi, attesa, limite
        self._lock = threading.Lock()
        self._state: Dict = {"active": False}

    def status(self) -> dict:
        with self._lock:
            return dict(self._state, seconds=round(time.time() - self._state["at"]) if self._state.get("active") else self._state.get("seconds", 0))

    def start(self, mac: str, ip: str = "", nome: str = "") -> dict:
        mac = check_mac(mac)
        if ip:
            try:
                if not ipaddress.IPv4Address(ip).is_private:
                    raise ValueError
            except ValueError:
                raise WakeError("The address must be one of the home network.") from None
        with self._lock:
            if self._state.get("active"):
                raise WakeError("Another PC is being turned on: wait for it to answer.")
            self._send(mac)
            self._state = {"active": bool(ip), "mac": mac, "ip": ip, "name": str(nome)[:60], "at": time.time(), "answered": False, "seconds": 0}
        if ip:
            threading.Thread(target=self._wait, name="wmm-wake", daemon=True).start()
        return self.status()

    def _wait(self) -> None:
        s = self._state
        risposto = False
        while not risposto and time.time() - s["at"] < self._limit:
            time.sleep(self._pause)
            risposto = self._ping(s["ip"]) is not None
            if not risposto:
                try:
                    self._send(s["mac"])
                except (OSError, WakeError):
                    continue
        with self._lock:
            s.update(active=False, answered=risposto, seconds=round(time.time() - s["at"]))


# ---------- can this PC be turned on ----------

def _powershell(script: str, **ambiente: str) -> subprocess.CompletedProcess:
    return subprocess.run(powershell_command(script), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, env=dict(os.environ, **ambiente),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _read() -> dict:
    esito = _powershell(SCRIPT)
    righe = [r for r in esito.stdout.splitlines() if r.strip().startswith("{")]
    if not righe:
        raise WakeError("Windows did not describe the network cards.")
    return json.loads(righe[-1])


def _write(nome: str, magico: str, armata: bool) -> None:
    esito = _powershell(SCRIPT_SET, WMM_ADAPTER=nome, WMM_MAGIC=magico, WMM_ARMED="1" if armata else "0")
    if esito.returncode:
        raise OSError((esito.stderr or esito.stdout).strip()[:300] or "Windows refused the change")


READ, WRITE = _read, _write  # replaced in tests


def _rows() -> List[dict]:
    d = READ()
    return [dict(a, mac=str(a.get("mac") or ""), ready=a.get("magic") == "Enabled" and bool(a.get("armed")), possible=a.get("magic") in ("Enabled", "Disabled"), unknown=not a.get("magic"), fast=bool(d.get("fast")))
            for a in d.get("adapters") or []]


def this_pc() -> dict:
    righe = _rows()
    return {"adapters": righe, "fast": any(r["fast"] for r in righe)}


def _state_of(voce: dict) -> Optional[dict]:
    r = next((r for r in _rows() if r["name"] == voce["name"]), None)
    return {"magic": r["magic"], "armed": bool(r["armed"])} if r else None


def _restore(voce: dict) -> None:
    v = voce.get("value") or {}
    if v.get("magic") in ("Enabled", "Disabled"):
        WRITE(str(voce["name"]), v["magic"], bool(v.get("armed")))


undo.OTHER_READERS["wake"] = _state_of
undo.OTHER_RESTORERS["wake"] = _restore


def set_this_pc(nome: str, acceso: bool) -> dict:
    r = next((r for r in _rows() if r["name"] == nome), None)
    if r is None:
        raise WakeError("This network card is no longer there.")
    if not r["possible"]:
        raise WakeError("This network card cannot turn the PC on. Some can after a change in the BIOS (Wake on LAN).")
    diario = undo._journal()
    if diario is not None:
        diario.record_other("wake", {"name": nome}, {"magic": r["magic"], "armed": bool(r["armed"])})
    WRITE(nome, "Enabled" if acceso else "Disabled", acceso)
    return {"name": nome, "on": acceso}
