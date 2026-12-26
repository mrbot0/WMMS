"""Process analysis: which running programs of this PC can be closed, and what is lost.

A process is judged with its family, not by its name alone: who started it, what it started and whether any of them has
a window. Only whole families are proposed, from the first process down, so no program is left half closed.

- low impact: extras of Windows nobody is looking at (Widgets, Game Bar) and Edge kept in memory without a window.
  The action performance.close_unused closes only these;
- high impact: updaters, helpers, makers' utilities, launchers, chat and music apps in the background, browsers without
  a window, tools left behind by a program that is gone, programs that do not respond. Each one needs the user's
  confirmation: end() refuses otherwise.

Never proposed: anything with a window on screen, Windows itself, services (see service_audit), security, backup, VPN,
virtual machines, drivers, Store apps (Windows draws their windows for them) and this console with its own family."""
from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

import ottimizza_pc as op

from . import processes
from .service_audit import KEEP_ALWAYS, KEEP_DRIVERS, VENDOR

LABELS = {
    "extra": "Windows extra", "preload": "Kept in memory", "updater": "Updater", "helper": "Helper", "vendor": "Maker's utility",
    "launcher": "Game launcher", "background": "In the background", "orphan": "Left behind", "hung": "Not responding",
}
EXTRAS = {
    "widgets.exe": "The Widgets board, kept ready even if you never open it.",
    "widgetboard.exe": "The Widgets board, kept ready even if you never open it.",
    "widgetservice.exe": "The Widgets board, kept ready even if you never open it.",
    "gamebar.exe": "The Xbox Game Bar, waiting for Win+G.",
    "gamebarftserver.exe": "The Xbox Game Bar, waiting for Win+G.",
    "gamebarpresencewriter.exe": "The Xbox Game Bar, waiting for Win+G.",
}
BROWSERS = {"chrome.exe", "brave.exe", "opera.exe", "vivaldi.exe", "firefox.exe"}
LAUNCHERS = {"steam.exe", "epicgameslauncher.exe", "battle.net.exe", "eadesktop.exe", "origin.exe", "upc.exe", "ubisoftconnect.exe",
             "galaxyclient.exe", "riotclientservices.exe", "rockstarservice.exe", "launcher.exe"}
CHAT_MUSIC = {"discord.exe", "slack.exe", "skype.exe", "telegram.exe", "spotify.exe", "teams.exe", "ms-teams.exe", "whatsapp.exe", "zoom.exe",
              "itunes.exe", "viber.exe", "signal.exe"}
CONSOLE_TOOLS = {"node.exe", "python.exe", "pythonw.exe", "cmd.exe", "bash.exe", "sh.exe", "powershell.exe", "pwsh.exe", "deno.exe", "bun.exe",
                 "ruby.exe", "php.exe", "uv.exe", "uvx.exe", "java.exe"}
UPDATER = re.compile(r"updat|upgrad|^jusched|^adobearm|^sdxhelper", re.I)
HELPER = re.compile(r"helper|assistant|companion|agent|launcher|tray|notif", re.I)
# Parents that start programs on behalf of the user or of Windows: a child of theirs is the first of its family.
STARTERS = {"explorer.exe", "svchost.exe", "services.exe", "sihost.exe", "userinit.exe", "winlogon.exe", "runtimebroker.exe", "taskhostw.exe",
            "wininit.exe", "system"}
ORPHAN_AGE_S = 1800
ORPHAN_CPU = 0.5
SMALLEST_MB = 5
TH32CS_SNAPPROCESS = 0x2
DWMWA_CLOAKED = 14


class ConfirmationNeeded(ValueError):
    """High-impact programs were asked for without confirming each of them."""

    def __init__(self, findings: List[dict]):
        self.findings = findings
        super().__init__("Confirm each of these programs first: " + ", ".join(f["name"] for f in findings) + ".")


class _ProcessEntry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


def read_parents() -> Dict[int, int]:
    """PID -> PID of the process that started it (that one may be gone, and its number reused)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    foto = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    voce = _ProcessEntry()
    voce.dwSize = ctypes.sizeof(voce)
    genitori: Dict[int, int] = {}
    try:
        altro = k32.Process32FirstW(foto, ctypes.byref(voce))
        while altro:
            genitori[voce.th32ProcessID] = voce.th32ParentProcessID
            altro = k32.Process32NextW(foto, ctypes.byref(voce))
    finally:
        k32.CloseHandle(foto)
    return genitori


def read_windows() -> Tuple[Set[int], Set[int]]:
    """The PIDs with a window the user can see (minimized ones included) and those whose window does not respond."""
    u32 = ctypes.WinDLL("user32")
    dwm = ctypes.WinDLL("dwmapi")
    visti: Set[int] = set()
    bloccati: Set[int] = set()
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def guarda(finestra, _):
        if not u32.IsWindowVisible(finestra) or not u32.GetWindowTextLengthW(finestra):
            return True
        nascosta = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(wintypes.HWND(finestra), DWMWA_CLOAKED, ctypes.byref(nascosta), 4)
        if nascosta.value:
            return True
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(wintypes.HWND(finestra), ctypes.byref(pid))
        visti.add(pid.value)
        if u32.IsHungAppWindow(wintypes.HWND(finestra)):
            bloccati.add(pid.value)
        return True
    u32.EnumWindows(tipo(guarda), 0)
    return visti, bloccati


class _Families:
    """Who started whom, trusting a parent only when it is older than its child (process numbers are reused)."""

    def __init__(self, righe: List[dict], genitori: Dict[int, int]):
        self.rows = {r["pid"]: r for r in righe}
        self.parent: Dict[int, int] = {}
        self.children: Dict[int, List[int]] = {}
        for pid, riga in self.rows.items():
            padre = self.rows.get(genitori.get(pid, 0))
            if padre is not None and padre["pid"] != pid and padre["uptime_s"] >= riga["uptime_s"] - 1:
                self.parent[pid] = padre["pid"]
                self.children.setdefault(padre["pid"], []).append(pid)

    def tree(self, pid: int) -> List[int]:
        albero, coda = [], [pid]
        while coda:
            p = coda.pop()
            if p not in albero:
                albero.append(p)
                coda.extend(self.children.get(p, []))
        return albero

    def ancestors(self, pid: int) -> List[int]:
        catena: List[int] = []
        while pid in self.parent and self.parent[pid] not in catena:
            pid = self.parent[pid]
            catena.append(pid)
        return catena


def _judge(riga: dict, senza_padre: bool) -> Optional[Tuple[str, str, str, bool]]:
    """(category, why, what is lost, high impact) for the first process of a family without windows."""
    nome, percorso = riga["name"].lower(), str(riga.get("path") or "")
    testo = f"{nome} {percorso}"
    if nome in EXTRAS:
        return "extra", EXTRAS[nome], "Nothing: it opens again when you use it.", False
    if KEEP_ALWAYS.search(testo) or not percorso:
        return None
    if nome == "msedge.exe":
        return "preload", "Edge has no window open: it stays in memory to open faster.", "Nothing: Edge opens normally, a moment later the first time.", False
    if nome in CONSOLE_TOOLS:
        if senza_padre and riga["uptime_s"] >= ORPHAN_AGE_S:
            return ("orphan", "Started by a program that is gone, without a window and doing nothing.",
                    "If it is a server or a script you left running on purpose, it stops.", True)
        return None
    if re.match(r"^[a-z]:\\windows\\", percorso, re.I) or "\\windowsapps\\" in percorso.lower():
        return None
    if UPDATER.search(nome):
        return "updater", "Looks for new versions of its program.", "An update in progress stops; the program looks for it again later.", True
    if nome in BROWSERS:
        return "background", "The browser has no window open but keeps running.", "Extensions, notifications and downloads in the background stop.", True
    if nome in CHAT_MUSIC:
        return "background", "Open without a window, near the clock.", "Messages, calls and music stop until you open it again.", True
    if nome in LAUNCHERS:
        return "launcher", "Open without a window, and no game started from it is running.", "Game downloads and friends' messages stop until you open it again.", True
    if KEEP_DRIVERS.search(testo):
        return None
    if VENDOR.search(testo):
        return "vendor", "A utility of the maker of a device: lights, profiles, keys or fans.", "Lights, profiles, special keys or fan curves may stop working.", True
    if HELPER.search(nome):
        return "helper", "Helps another program that is not open.", "Its program may lose some functions until you open it again.", True
    return None


def analyze(righe: List[dict], genitori: Dict[int, int], finestre: Set[int], bloccate: Set[int], miei: Iterable[int] = ()) -> dict:
    """Families of processes that can be closed, grouped by program. Without any visible window the desktop cannot be
    read (the console runs outside the user's session): nothing is judged then."""
    totale = {"processes": len(righe), "memory_mb": round(sum(r["memory_mb"] for r in righe))}
    if not finestre:
        return dict(totale, findings=[], readable=False)
    fam = _Families(righe, genitori)
    intoccabili: Set[int] = set()
    for pid in miei:  # this console, what started it and what it started
        intoccabili.update(fam.tree(pid))
        intoccabili.update(fam.ancestors(pid))
    gruppi: Dict[str, dict] = {}

    def aggiungi(riga: dict, albero: List[int], categoria: str, motivo: str, conseguenza: str, alto: bool) -> None:
        chiave = f"{categoria}:{riga['name'].lower()}"
        g = gruppi.setdefault(chiave, {
            "id": chiave, "name": riga["name"], "path": riga.get("path") or "", "category": categoria, "label": LABELS[categoria], "reason": motivo,
            "consequence": conseguenza, "impact": "high" if alto else "low", "selected": not alto, "roots": [], "pids": [], "memory_mb": 0.0, "cpu": 0.0,
            "uptime_s": 0})
        g["roots"].append(riga["pid"])
        g["pids"] += albero
        g["memory_mb"] += sum(fam.rows[p]["memory_mb"] for p in albero)
        g["cpu"] += sum(fam.rows[p]["cpu"] for p in albero)
        g["uptime_s"] = max(g["uptime_s"], riga["uptime_s"])

    for pid, riga in fam.rows.items():
        if pid in intoccabili or riga["critical"] or riga["services"] or pid in (0, 4):
            continue
        albero = fam.tree(pid)
        # conhost is only the console of a program: it closes with it.
        if any(p in intoccabili or fam.rows[p]["services"] or (fam.rows[p]["critical"] and fam.rows[p]["name"].lower() != "conhost.exe") for p in albero):
            continue
        if pid in bloccate:
            if not re.match(r"^[a-z]:\\windows\\", str(riga.get("path") or ""), re.I):
                aggiungi(riga, albero, "hung", "Its window does not respond.", "Unsaved work in this program is lost.", True)
            continue
        if finestre & set(albero):
            continue
        padre = fam.parent.get(pid)
        if padre is not None and fam.rows[padre]["name"].lower() not in STARTERS:
            continue  # part of a program that is running: judged with it, never alone
        giudizio = _judge(riga, padre is None)
        if giudizio is None or (giudizio[0] == "orphan" and sum(fam.rows[p]["cpu"] for p in albero) >= ORPHAN_CPU):
            continue
        aggiungi(riga, albero, *giudizio)

    risultati = [g for g in gruppi.values() if g["memory_mb"] >= SMALLEST_MB or g["category"] == "hung"]
    for g in risultati:
        g["memory_mb"], g["cpu"], g["count"] = round(g["memory_mb"]), round(g["cpu"], 1), len(g["pids"])
    risultati.sort(key=lambda g: (g["impact"] == "high", -g["memory_mb"]))
    return dict(totale, findings=risultati, readable=True)


def collect(righe: Optional[List[dict]] = None) -> dict:
    if righe is None:
        righe = processes.ProcessMonitor().processes()["processes"]
    finestre, bloccate = read_windows()
    return analyze(righe, read_parents(), finestre, bloccate, [os.getpid()])


def end(findings: Iterable[dict], ids: Optional[Iterable[str]] = None, confirmed: Iterable[str] = (),
        kill: Callable[[int, bool], str] = processes.end_process, alive: Callable[[], Iterable[int]] = read_parents) -> dict:
    """Closes the low-impact programs, or the named ones, each with everything it started. A high-impact program must
    also be in `confirmed`: otherwise nothing at all is closed. Counts only what is really gone afterwards."""
    tutti = list(findings)
    richiesti = set(ids) if ids is not None else None
    scelti = [f for f in tutti if (f["impact"] == "low" if richiesti is None else f["id"] in richiesti)]
    confermati = set(confirmed)
    da_confermare = [f for f in scelti if f["impact"] != "low" and f["id"] not in confermati]
    if da_confermare:
        raise ConfirmationNeeded(da_confermare)
    errori: List[str] = []
    for f in scelti:
        for pid in f["roots"]:
            try:
                kill(pid, True)
            except (OSError, ValueError) as errore:
                errori.append(f"{f['name']} ({pid}): {errore}")
    vivi = set(alive())
    chiusi = [dict(f, closed=not (set(f["pids"]) & vivi)) for f in scelti]
    return {"closed": [f["name"] for f in chiusi if f["closed"]], "failed": [f["name"] for f in chiusi if not f["closed"]],
            "processes": sum(1 for f in chiusi for p in f["pids"] if p not in vivi),
            "freed_mb": sum(f["memory_mb"] for f in chiusi if f["closed"]), "errors": errori[:10]}


def close_unused(ctx) -> op.Esito:
    """The action "Close programs you are not using": only the low-impact ones, whoever starts it."""
    analisi = collect()
    if not analisi["readable"]:
        return op.Esito(op.Stato.SALTATO, "the desktop cannot be read from here: nothing was closed")
    bassi = [f for f in analisi["findings"] if f["impact"] == "low"]
    alti = [f for f in analisi["findings"] if f["impact"] != "low"]
    if alti:
        ctx.scrivi(f"  Not closed, they need your confirmation in Task Manager: {', '.join(f['name'] for f in alti)}")
    da_chiudere = [f for f in bassi if ctx.modifica(f"Close {f['name']} ({f['count']} processes, {f['memory_mb']} MB)")]
    if ctx.anteprima:
        return op.Esito(op.Stato.ANTEPRIMA)
    if not da_chiudere:
        return op.Esito(op.Stato.OK, "nothing to close")
    esito = end(da_chiudere)
    nota = f"{esito['processes']} processes closed, {esito['freed_mb']} MB of memory freed"
    return op.Esito(op.Stato.AVVISO if esito["failed"] else op.Stato.OK, nota)
