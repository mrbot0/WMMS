"""Encrypted DNS (2.21): the names of the sites you open travel inside HTTPS, so the network in between cannot read or change them.

The settings are read and written with the functions of Windows 11 made for it (GetInterfaceDnsSettings and
SetInterfaceDnsSettings), the same that Settings > Network uses. Before the change the server is asked over HTTPS from this
network; after it, names must still resolve, or everything goes back as it was."""
from __future__ import annotations

import ctypes
import http.client
import json
import socket
import ssl
import struct
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from typing import Dict, List
from uuid import UUID

from . import undo
from .tools import powershell_command

SERVERS: Dict[str, dict] = {
    "cloudflare": {"name": "Cloudflare", "host": "cloudflare-dns.com", "template": "https://cloudflare-dns.com/dns-query",
                   "v4": ["1.1.1.1", "1.0.0.1"], "v6": ["2606:4700:4700::1111", "2606:4700:4700::1001"], "about": "The fastest almost everywhere; it deletes its logs within a day."},
    "quad9": {"name": "Quad9", "host": "dns.quad9.net", "template": "https://dns.quad9.net/dns-query",
              "v4": ["9.9.9.9", "149.112.112.112"], "v6": ["2620:fe::fe", "2620:fe::9"], "about": "It also blocks known dangerous sites. A Swiss foundation, no logs of who asks."},
    "google": {"name": "Google", "host": "dns.google", "template": "https://dns.google/dns-query",
               "v4": ["8.8.8.8", "8.8.4.4"], "v6": ["2001:4860:4860::8888", "2001:4860:4860::8844"], "about": "Fast and dependable; it keeps part of the logs for a day or two."},
}
IPV6, NAMESERVER, DOH = 0x1, 0x2, 0x1000
ENABLE_AUTO, ENABLE, FALLBACK = 1, 2, 4
SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$g = @(Get-NetRoute -DestinationPrefix '0.0.0.0/0','::/0' -ErrorAction SilentlyContinue | ForEach-Object { $_.InterfaceIndex })
ConvertTo-Json -Compress -InputObject @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and $g -contains $_.ifIndex } | ForEach-Object {
  @{ guid = [string]$_.InterfaceGuid; name = $_.Name; description = $_.InterfaceDescription; physical = [bool]$_.HardwareInterface } })
"""


class DohError(ValueError):
    status = 409


class _Guid(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]


class _DohSettings(ctypes.Structure):
    _fields_ = [("Template", wintypes.LPWSTR), ("Flags", ctypes.c_uint64)]


class _Property(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ServerIndex", wintypes.ULONG), ("Type", ctypes.c_int), ("Doh", ctypes.POINTER(_DohSettings))]


class _Settings(ctypes.Structure):  # DNS_INTERFACE_SETTINGS3
    _fields_ = [("Version", wintypes.ULONG), ("Flags", ctypes.c_uint64), ("Domain", wintypes.LPWSTR), ("NameServer", wintypes.LPWSTR), ("SearchList", wintypes.LPWSTR),
                ("RegistrationEnabled", wintypes.ULONG), ("RegisterAdapterName", wintypes.ULONG), ("EnableLLMNR", wintypes.ULONG), ("QueryAdapterName", wintypes.ULONG),
                ("ProfileNameServer", wintypes.LPWSTR), ("DisableUnconstrainedQueries", wintypes.ULONG), ("SupplementalSearchList", wintypes.LPWSTR),
                ("cServerProperties", wintypes.ULONG), ("ServerProperties", ctypes.POINTER(_Property)),
                ("cProfileServerProperties", wintypes.ULONG), ("ProfileServerProperties", ctypes.POINTER(_Property))]


def _guid(testo: str) -> _Guid:
    return _Guid((ctypes.c_ubyte * 16)(*UUID(testo).bytes_le))


def supported() -> bool:
    return sys.getwindowsversion().build >= 22000


def read(guid: str, v6: bool) -> dict:
    """{"servers": [addresses set by hand], "doh": {position: [template, flags]}} of one adapter, for IPv4 or IPv6."""
    api = ctypes.WinDLL("iphlpapi")
    s = _Settings(Version=3, Flags=(IPV6 if v6 else 0))
    codice = api.GetInterfaceDnsSettings(_guid(guid), ctypes.byref(s))
    if codice:
        raise OSError(codice, "the DNS settings of this adapter cannot be read")
    try:
        doh = {}
        for i in range(s.cServerProperties):
            p = s.ServerProperties[i]
            if p.Type == 1 and p.Doh:
                doh[str(p.ServerIndex)] = [p.Doh.contents.Template or "", int(p.Doh.contents.Flags)]
        return {"servers": [x for x in (s.NameServer or "").replace(",", " ").split() if x], "doh": doh}
    finally:
        api.FreeInterfaceDnsSettings(ctypes.byref(s))


def write(guid: str, v6: bool, voluto: dict) -> None:
    api = ctypes.WinDLL("iphlpapi")
    server, doh = [str(x) for x in voluto["servers"]], voluto.get("doh") or {}
    proprieta = (_Property * max(1, len(doh)))()
    vivi = []  # what the pointers point to must live until the call ends
    for n, (indice, (modello, bandiere)) in enumerate(sorted(doh.items())):
        impostazioni = _DohSettings(modello or None, int(bandiere))
        vivi.append(impostazioni)
        proprieta[n] = _Property(1, int(indice), 1, ctypes.pointer(impostazioni))
    s = _Settings(Version=3, Flags=NAMESERVER | DOH | (IPV6 if v6 else 0), NameServer=",".join(server), cServerProperties=len(doh),
                  ServerProperties=ctypes.cast(proprieta, ctypes.POINTER(_Property)) if doh else None)
    codice = api.SetInterfaceDnsSettings(_guid(guid), ctypes.byref(s))
    if codice:
        raise OSError(codice, f"Windows refused the DNS settings (error {codice})")


READ, WRITE = read, write  # replaced in tests


def adapters() -> List[dict]:
    """The adapters that reach the internet now."""
    esito = subprocess.run(powershell_command(SCRIPT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    righe = [r for r in esito.stdout.splitlines() if r.strip().startswith("[")]
    return [dict(a, guid=str(UUID(a["guid"]))) for a in json.loads(righe[-1])] if righe else []


# ---------- does the network let it through ----------

def _question(nome: str) -> bytes:
    return struct.pack(">6H", 0, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode("ascii") for p in nome.split(".")) + b"\0" + struct.pack(">2H", 1, 1)


def ask(server: dict, ip: str, nome: str = "www.microsoft.com") -> bool:
    """One question over HTTPS to that address, with the certificate checked: what Windows will do from now on."""
    with socket.create_connection((ip, 443), timeout=5) as grezza:
        with ssl.create_default_context().wrap_socket(grezza, server_hostname=server["host"]) as sicura:
            c = http.client.HTTPSConnection(server["host"], timeout=5)
            c.sock = sicura
            c.request("POST", "/dns-query", _question(nome), {"Content-Type": "application/dns-message", "Accept": "application/dns-message"})
            r = c.getresponse()
            corpo = r.read(4096)
    if r.status == 505:  # Quad9 answers only in HTTP/2, as Windows asks: it is reachable, and names_work does the real check
        return True
    return r.status == 200 and len(corpo) > 12 and corpo[3] & 0xF == 0 and struct.unpack(">H", corpo[6:8])[0] > 0


def names_work(nomi=("www.microsoft.com", "example.com", "www.wikipedia.org"), limite: float = 12.0) -> bool:
    """Names resolve again after the change (Windows takes a moment to use the new servers)."""
    dns, fine = ctypes.WinDLL("dnsapi"), time.monotonic() + limite
    while time.monotonic() < fine:
        time.sleep(1)
        dns.DnsFlushResolverCache()
        for nome in nomi:
            try:
                socket.getaddrinfo(nome, 443, socket.AF_INET)
                return True
            except OSError:
                continue
    return False


ASK, NAMES, ADAPTERS = ask, names_work, adapters  # replaced in tests


# ---------- state and change ----------

def company() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters") as k:
            return bool(str(winreg.QueryValueEx(k, "Domain")[0]).strip())
    except OSError:
        return False


def _describe(voce: dict, v6: bool) -> dict:
    """Which service these addresses belong to, and whether every one of them is asked over HTTPS."""
    server = voce["servers"]
    if not server:
        return {"servers": [], "service": "", "encrypted": False, "strict": False}
    servizio = next((k for k, s in SERVERS.items() if set(server) <= set(s["v6" if v6 else "v4"])), "other")
    attive = [voce["doh"].get(str(i), ["", 0])[1] & (ENABLE | ENABLE_AUTO) for i in range(len(server))]
    cade = [voce["doh"].get(str(i), ["", 0])[1] & FALLBACK for i in range(len(server))]
    return {"servers": server, "service": servizio, "encrypted": all(attive), "strict": all(attive) and not any(cade)}


def state() -> dict:
    ok = supported()
    fuori = []
    for a in ADAPTERS() if ok else []:
        try:
            v4, v6 = _describe(READ(a["guid"], False), False), _describe(READ(a["guid"], True), True)
        except OSError as e:
            fuori.append(dict(a, error=e.strerror or str(e)))
            continue
        # Without IPv6 servers of its own Windows may still ask the router over IPv6, in clear.
        fuori.append(dict(a, v4=v4, v6=v6, encrypted=v4["encrypted"] and (v6["encrypted"] or not v6["servers"])))
    return {"supported": ok, "company": company(), "adapters": fuori,
            "services": [{"id": k, "name": s["name"], "about": s["about"], "servers": s["v4"]} for k, s in SERVERS.items()]}


def _undo_read(voce: dict) -> dict:
    return READ(voce["guid"], bool(voce["v6"]))


def _undo_restore(voce: dict) -> None:
    valore = voce.get("value") or {}
    pulito = {"servers": [str(x) for x in valore.get("servers", [])][:8], "doh": {str(k): [str(v[0])[:300], int(v[1])] for k, v in (valore.get("doh") or {}).items()}}
    try:
        guid = str(UUID(voce["guid"]))
    except ValueError:
        raise OSError("invalid network adapter") from None
    WRITE(guid, bool(voce["v6"]), pulito)


undo.OTHER_READERS["dns"] = _undo_read
undo.OTHER_RESTORERS["dns"] = _undo_restore


def _apply(voluti: Dict[bool, dict]) -> List[str]:
    """Writes both families on every connected adapter; all of it goes back when names stop working."""
    schede = ADAPTERS()
    if not schede:
        raise DohError("No connected network adapter was found.")
    prima = [(a["guid"], v6, READ(a["guid"], v6)) for a in schede for v6 in (False, True)]
    diario = undo._journal()
    if diario is not None:
        for guid, v6, voce in prima:
            diario.record_other("dns", {"guid": guid, "v6": v6}, voce)
    try:
        for guid, v6, _ in prima:
            WRITE(guid, v6, voluti[v6])
        if not NAMES():
            raise DohError("With these servers the names of the sites did not resolve: everything was put back as it was.")
    except (DohError, OSError):
        for guid, v6, voce in prima:
            try:
                WRITE(guid, v6, voce)
            except OSError:
                continue
        raise
    return [a["name"] for a in schede]


def turn_on(servizio: str, stretto: bool = False) -> dict:
    s = SERVERS.get(servizio)
    if s is None:
        raise DohError("Unknown DNS service.")
    if not supported():
        raise DohError("Encrypted DNS needs Windows 11.")
    passa = False
    for ip in s["v4"]:
        try:
            passa = ASK(s, ip)
        except (OSError, http.client.HTTPException):
            continue
        if passa:
            break
    if not passa:
        raise DohError(f"This network does not let {s['name']} answer over HTTPS: nothing was changed.")
    bandiere = ENABLE | (0 if stretto else FALLBACK)
    voluti = {v6: {"servers": s["v6" if v6 else "v4"], "doh": {str(i): [s["template"], bandiere] for i in range(2)}} for v6 in (False, True)}
    return {"service": servizio, "adapters": _apply(voluti), "strict": stretto}


def turn_off() -> dict:
    """The servers given by the router again."""
    if not supported():
        raise DohError("Encrypted DNS needs Windows 11.")
    return {"service": "", "adapters": _apply({v6: {"servers": [], "doh": {}} for v6 in (False, True)})}
