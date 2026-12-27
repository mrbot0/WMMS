"""Internet traffic of each program (2.21): how much in the last day, week or month, and how much right now.

The month comes from Windows itself (the same figures as Settings > Network > Data usage), so there is history from the
first time the page is opened and nothing has to be recorded here. "Now" reads the TCP counters of every connection,
which Windows gives only to an administrator; UDP (part of the video and of the calls) is not in them, and the page says so."""
from __future__ import annotations

import ctypes
import functools
import json
import os
import re
import socket
import struct
import subprocess
import threading
import time
import winreg
from ctypes import wintypes
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .tools import powershell_command

PERIODS = (1, 7, 30)
FRESH = 600  # seconds: reading a month takes about ten seconds
SHOW = 100

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$tipo = [System.Collections.Generic.IReadOnlyList[Windows.Networking.Connectivity.AttributedNetworkUsage]]
$stati = New-Object Windows.Networking.Connectivity.NetworkUsageStates
$profilo = [Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
if ($null -eq $profilo) { '{"network":"","programs":[]}'; exit 0 }
$fine = Get-Date
$op = $profilo.GetAttributedNetworkUsageAsync($fine.AddDays(-[int]$env:WMM_DAYS), $fine, $stati)
$k = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op))
if (-not $k.Wait(80000)) { throw 'Windows did not answer in time' }
$voci = @($k.Result | ForEach-Object { ,@([string]$_.AttributionId, [string]$_.AttributionName, [uint64]$_.BytesReceived, [uint64]$_.BytesSent) })
[Console]::OutputEncoding = [Text.Encoding]::UTF8
ConvertTo-Json -Compress -Depth 4 @{ network = $profilo.ProfileName; programs = $voci }
"""


class TrafficError(RuntimeError):
    status = 502


# ---------- the last day, week or month ----------

def _windows(giorni: int) -> dict:
    esito = subprocess.run(powershell_command(SCRIPT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100,
                           env=dict(os.environ, WMM_DAYS=str(int(giorni))), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    righe = [r for r in esito.stdout.splitlines() if r.strip().startswith("{")]
    if not righe:
        raise TrafficError("Windows did not give the traffic of the programs: " + (esito.stderr.strip().splitlines() or ["no answer"])[0][:200])
    return json.loads(righe[-1])


def drives() -> Dict[str, str]:
    """\\device\\harddiskvolume3 -> C: (Windows names the programs by device)."""
    k = ctypes.WinDLL("kernel32")
    mappa = {}
    for lettera in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        buffer = ctypes.create_unicode_buffer(512)
        if k.QueryDosDeviceW(lettera + ":", buffer, 512):
            mappa[buffer.value.lower()] = lettera + ":"
    return mappa


def real_path(ident: str, unita: Dict[str, str]) -> str:
    """The path with its drive letter and its own capitals; empty when it is not a file."""
    m = re.match(r"^(\\device\\[^\\]+)(\\.+)$", ident, re.I)
    if not m or m.group(1).lower() not in unita:
        return ""
    percorso = unita[m.group(1).lower()] + m.group(2)
    try:
        return os.path.realpath(percorso) if os.path.exists(percorso) else percorso
    except OSError:
        return percorso


def description(percorso: str) -> str:
    """The name a program gives itself (FileDescription), empty when it has none."""
    v = ctypes.WinDLL("version")
    n = v.GetFileVersionInfoSizeW(percorso, None)
    if not n:
        return ""
    dati = ctypes.create_string_buffer(n)
    p, lungo = ctypes.c_void_p(), wintypes.UINT()
    if not v.GetFileVersionInfoW(percorso, 0, n, dati) or not v.VerQueryValueW(dati, r"\VarFileInfo\Translation", ctypes.byref(p), ctypes.byref(lungo)) or lungo.value < 4:
        return ""
    lingua, codice = struct.unpack("<HH", ctypes.string_at(p.value or 0, 4))
    if not v.VerQueryValueW(dati, f"\\StringFileInfo\\{lingua:04x}{codice:04x}\\FileDescription", ctypes.byref(p), ctypes.byref(lungo)) or not lungo.value:
        return ""
    return ctypes.wstring_at(p.value or 0, lungo.value).split("\0")[0].strip()[:80]


def store_name(ident: str) -> str:
    """Microsoft.GamingApp_8wekyb3d8bbwe -> GamingApp; the maker's prefix and the signature say nothing to the reader."""
    nome = ident.split("_")[0].split("!")[0]
    return nome.split(".")[-1] if nome.count(".") else nome


PACKAGES = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"


def _resource(testo: str) -> str:
    fuori = ctypes.create_unicode_buffer(256)
    if ctypes.WinDLL("shlwapi").SHLoadIndirectString(ctypes.c_wchar_p(testo), fuori, 256, None):
        return ""
    return "" if fuori.value.startswith("ms-resource:") else fuori.value.strip()


def _package_name(completo: str, scritto: str) -> str:
    """The name that a package declares, almost always the address of a text inside it in the language of the person."""
    nome = _resource(scritto) if scritto.startswith("@") else ""
    if nome or not scritto.startswith(("@", "ms-resource:")):
        return nome or scritto.strip()
    resto = scritto[scritto.find("ms-resource:") + 12:].rstrip("}")
    corto = completo.split("_")[0]
    prove = [resto] if resto.startswith("//") else [f"//{corto}/{resto.lstrip('/')}", f"//{corto}/Resources/{resto.lstrip('/')}"]
    return next((n for n in (_resource(f"@{{{completo}?ms-resource:{p}}}") for p in prove) if n), "")


def store_names(famiglie: Iterable[str]) -> Dict[str, str]:
    """{family of a Store app: the name that Start shows}; those that Windows does not know keep a readable identifier."""
    nomi = {f: store_name(f) for f in famiglie}
    da_cercare = {f.split("!")[0].lower(): f for f in nomi}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PACKAGES) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                completo = winreg.EnumKey(k, i)
                pezzi = completo.split("_")
                f = da_cercare.get(f"{pezzi[0]}_{pezzi[-1]}".lower())
                if f is None:
                    continue
                with winreg.OpenKey(k, completo) as p:
                    try:
                        nome = _package_name(completo, str(winreg.QueryValueEx(p, "DisplayName")[0]))
                    except FileNotFoundError:
                        continue
                if nome:
                    nomi[f] = nome[:80]
                    del da_cercare[f.split("!")[0].lower()]
    except OSError:
        pass
    return nomi


def group(voci: List[list], unita: Dict[str, str], describe: Callable[[str], str] = description, names: Callable[[Iterable[str]], Dict[str, str]] = store_names) -> List[dict]:
    """One row per program: the versions of the same program (app-1.2.3, app-1.2.4) are added together."""
    righe: Dict[str, dict] = {}
    for ident, nome, giu, su in voci:
        ident = str(ident or "")
        percorso = real_path(ident, unita)
        if percorso:
            exe = os.path.basename(percorso)
            famiglia = re.sub(r"\\[^\\]*\d+(?:\.\d+)+[^\\]*(?=\\)", r"\\*", percorso.lower())
            r = righe.setdefault(famiglia, {"id": famiglia, "name": "", "exe": exe, "path": percorso, "kind": "program", "down": 0, "up": 0})
            if os.path.exists(percorso):
                r["path"] = percorso
        elif re.fullmatch(r"[\w.\-]+_[a-z0-9]{13}(?:!.*)?", ident):
            chiave = ident.split("!")[0].lower()
            r = righe.setdefault(chiave, {"id": chiave, "name": str(nome or ""), "exe": "", "path": "", "kind": "store", "down": 0, "up": 0})
        else:
            r = righe.setdefault("system", {"id": "system", "name": "Windows", "exe": "", "path": "", "kind": "system", "down": 0, "up": 0})
        r["down"] += int(giu or 0)
        r["up"] += int(su or 0)
    fuori = sorted((r for r in righe.values() if r["down"] + r["up"] > 0), key=lambda r: -(r["down"] + r["up"]))[:SHOW]
    nomi = names([r["id"] for r in fuori if r["kind"] == "store" and not r["name"]])
    for r in fuori:
        r["name"] = r["name"] or nomi.get(r["id"], "")
        if r["kind"] == "program":
            r["exists"] = os.path.exists(r["path"])
            if r["path"].lower().startswith(os.environ.get("SystemRoot", r"C:\Windows").lower() + "\\"):
                r["kind"] = "system"
            r["name"] = (describe(r["path"]) if r["exists"] else "") or os.path.splitext(r["exe"])[0]
    return fuori


class Usage:
    """Reads one period at a time in the background: the page asks again until it is ready."""

    def __init__(self, reader: Callable[[int], dict] = _windows, clock: Callable[[], float] = time.time):
        self._reader, self.clock = reader, clock
        self._lock = threading.Lock()
        self._ready: Dict[int, dict] = {}
        self._reading: Optional[int] = None

    def get(self, giorni: int, fresco: bool = False) -> dict:
        if giorni not in PERIODS:
            raise TrafficError("The period is 1, 7 or 30 days.")
        with self._lock:
            pronto = self._ready.get(giorni)
            if pronto and not fresco and self.clock() - pronto["at"] < FRESH:
                return dict(pronto, reading=False)
            if self._reading is None:
                self._reading = giorni
                threading.Thread(target=self._read, args=(giorni,), name="wmm-traffic", daemon=True).start()
            return dict(pronto or {"days": giorni, "programs": [], "network": "", "down": 0, "up": 0, "error": ""}, reading=True)

    def _read(self, giorni: int) -> None:
        esito: Dict[str, Any] = {"days": giorni, "programs": [], "network": "", "down": 0, "up": 0, "error": ""}
        try:
            grezzo = self._reader(giorni)
            voci = grezzo.get("programs") or []
            esito.update(network=str(grezzo.get("network") or ""), programs=group(voci, drives()), down=sum(int(v[2]) for v in voci), up=sum(int(v[3]) for v in voci))
        except (OSError, ValueError, IndexError, TypeError, TrafficError, subprocess.SubprocessError) as e:
            esito["error"] = str(e)[:300]
        finally:
            with self._lock:
                self._ready[giorni] = dict(esito, at=self.clock())
                self._reading = None


# ---------- right now ----------

_DATA = 1  # TcpConnectionEstatsData
_ROD = 96  # bytes of TCP_ESTATS_DATA_ROD_v0
_ESTABLISHED = 5


def _table(famiglia: int) -> bytes:
    ip = ctypes.WinDLL("iphlpapi")
    n = wintypes.DWORD(0)
    for _ in range(4):
        buffer = ctypes.create_string_buffer(max(n.value, 4))
        esito = ip.GetExtendedTcpTable(buffer, ctypes.byref(n), False, famiglia, 5, 0)  # TCP_TABLE_OWNER_PID_ALL
        if esito == 0:
            return buffer.raw
        if esito != 122:  # ERROR_INSUFFICIENT_BUFFER: the table has grown meanwhile
            raise OSError(f"the list of the connections cannot be read (error {esito})")
        n.value += 4096
    return b"\0\0\0\0"


def listeners(port: int) -> List[int]:
    """The processes that listen on a port of this PC (IPv4)."""
    dati, trovati = _table(socket.AF_INET), []
    for i in range(struct.unpack_from("<I", dati)[0]):
        stato, _, locale, _, _, pid = struct.unpack_from("<IIIIII", dati, 4 + i * 24)
        if stato == 2 and socket.ntohs(locale & 0xFFFF) == port:
            trovati.append(pid)
    return trovati


def connections() -> List[dict]:
    """Every established TCP connection: program, row for the counters, address of the other side."""
    fuori = []
    dati = _table(socket.AF_INET)
    for i in range(struct.unpack_from("<I", dati)[0]):
        campi = dati[4 + i * 24:4 + (i + 1) * 24]
        stato, _, _, remoto, _, pid = struct.unpack("<IIIIII", campi)
        if stato == _ESTABLISHED:
            fuori.append({"v6": False, "row": campi[:20], "pid": pid, "remote": socket.inet_ntoa(struct.pack("<I", remoto))})
    dati = _table(socket.AF_INET6)
    for i in range(struct.unpack_from("<I", dati)[0]):
        campi = dati[4 + i * 56:4 + (i + 1) * 56]
        stato, pid = struct.unpack_from("<II", campi, 48)
        if stato == _ESTABLISHED:
            fuori.append({"v6": True, "row": struct.pack("<I", stato) + campi[:48], "pid": pid, "remote": socket.inet_ntop(socket.AF_INET6, campi[24:40])})
    return fuori


def counters(v: dict, accendi: bool) -> Optional[Tuple[int, int]]:
    """Bytes received and sent by one connection since its counters are on; None when Windows refuses (not administrator)."""
    ip = ctypes.WinDLL("iphlpapi")
    leggi, scrivi = (ip.GetPerTcp6ConnectionEStats, ip.SetPerTcp6ConnectionEStats) if v["v6"] else (ip.GetPerTcpConnectionEStats, ip.SetPerTcpConnectionEStats)
    riga = ctypes.create_string_buffer(v["row"], len(v["row"]))
    if accendi:
        acceso = ctypes.c_ubyte(1)
        if scrivi(riga, _DATA, ctypes.byref(acceso), 0, 1, 0):
            return None
    rod = ctypes.create_string_buffer(_ROD)
    if leggi(riga, _DATA, None, 0, 0, None, 0, 0, rod, 0, _ROD):
        return None
    uscita, _, entrata = struct.unpack_from("<QQQ", rod.raw)
    return entrata, uscita


class Now:
    """The speed of each program between two requests of the page."""

    def __init__(self, admin: bool, elenco: Callable[[], List[dict]] = connections, conta: Callable[[dict, bool], Optional[Tuple[int, int]]] = counters,
                 name: Optional[Callable[[int], dict]] = None, clock: Callable[[], float] = time.monotonic):
        self.admin, self._list, self._count, self.clock = admin, elenco, conta, clock
        self._name = name or _program
        self._lock = threading.Lock()
        self._before: Dict[bytes, Tuple[int, int]] = {}
        self._at = 0.0

    def read(self) -> dict:
        with self._lock:
            ora, prima = self.clock(), self._before
            passati, nuovi = ora - self._at if self._at else 0.0, {}
            fermo = passati > 30  # the page was closed: old counters say nothing about now
            programmi: Dict[int, dict] = {}
            for v in self._list():
                if v["remote"].startswith("127.") or v["remote"] == "::1":
                    continue  # it stays inside this PC
                r = programmi.setdefault(v["pid"], {"down": 0.0, "up": 0.0, "connections": 0, "remotes": set()})
                r["connections"] += 1
                r["remotes"].add(v["remote"])
                if not self.admin:
                    continue
                letto = self._count(v, v["row"] not in prima)
                if letto is None:
                    continue
                nuovi[v["row"]] = letto
                if v["row"] in prima and passati > 0 and not fermo:
                    r["down"] += max(0, letto[0] - prima[v["row"]][0]) / passati
                    r["up"] += max(0, letto[1] - prima[v["row"]][1]) / passati
            self._before, self._at = nuovi, ora
            righe: Dict[str, dict] = {}
            for pid, r in programmi.items():
                p = self._name(pid)
                chiave = (p.get("path") or p["name"]).lower()
                t = righe.setdefault(chiave, {"name": p["name"], "path": p.get("path") or "", "down": 0, "up": 0, "connections": 0, "remotes": 0})
                t["down"] += int(r["down"])
                t["up"] += int(r["up"])
                t["connections"] += r["connections"]
                t["remotes"] += len(r["remotes"])
            elenco = sorted(righe.values(), key=lambda r: (-(r["down"] + r["up"]), -r["connections"]))
            return {"admin": self.admin, "ready": bool(prima) and not fermo, "programs": elenco[:40], "down": sum(r["down"] for r in elenco), "up": sum(r["up"] for r in elenco)}


@functools.lru_cache(maxsize=512)
def _title(percorso: str) -> str:
    return description(percorso) or os.path.splitext(os.path.basename(percorso))[0]


def _program(pid: int) -> dict:
    from .processes import image_path
    percorso = image_path(pid) if pid not in (0, 4) else ""
    if not percorso or percorso.lower().startswith(os.environ.get("SystemRoot", r"C:\Windows").lower() + "\\"):
        return {"name": "Windows", "path": ""}
    return {"name": _title(percorso), "path": percorso}
