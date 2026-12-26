"""Profiles (2.20): Game, Work and Quiet change a few Windows settings with one click and put them back exactly as they
were when the profile ends. A profile can follow a program: it starts with it and ends with it.

What each profile changes goes through the undo journal of the run (wmm/agent/undo.py), so ending it is the undo of
that run and nothing else. No program is closed and no service is touched. The state is in `dati\\profile.json`, so a
profile left on by a crash or a restart of the console ends all the same."""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import threading
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

from . import undo

HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
CPU, SLEEP, VIDEO = "54533251-82be-4824-96c1-47b60b740d00", "238c9fa8-0aad-41ed-83f4-97be242c8f20", "7516b95f-f776-4464-8c53-06167f40cc99"
CPU_MAX, COOLING = "bc5038f7-23e0-4960-96da-33abaf5935ec", "94d3a615-a899-4ac5-ae2b-e4d8f634367f"
SLEEP_AFTER, VIDEO_OFF = "29f6c1db-86da-48c5-9fdb-f2b67b1f44da", "3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e"
TOASTS = (r"Software\Microsoft\Windows\CurrentVersion\PushNotifications", "ToastEnabled")
# plan: a power plan to switch to; power: (group, setting, value) on the active plan; registry: (key, name, DWORD) of the user.
# A profile has a plan or settings of the plan, never both: the settings would be put back on the wrong plan.
PROFILES: Dict[str, dict] = {
    "game": {"title": "Game", "text": "Everything for the game: full power, no background recording, no notifications.", "plan": HIGH, "power": (), "registry": (
        (r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1), (r"System\GameConfigStore", "GameDVR_Enabled", 0),
        (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0), TOASTS + (0,)),
        "does": ["High performance power plan", "Game Mode on", "Background recording off", "Notifications off"]},
    "work": {"title": "Work", "text": "The PC stays awake while you work: no sleep, the screen stays on for half an hour.", "plan": "", "power": (
        (SLEEP, SLEEP_AFTER, 0), (VIDEO, VIDEO_OFF, 1800)), "registry": (),
        "does": ["No sleep while the profile is on", "Screen off after 30 minutes"]},
    "quiet": {"title": "Quiet", "text": "Fans as slow as possible: the processor stops at 70% and slows down before the fans speed up.", "plan": "", "power": (
        (CPU, CPU_MAX, 70), (CPU, COOLING, 0)), "registry": (TOASTS + (0,),),
        "does": ["Processor at most 70%", "Slow down before speeding up the fans", "Notifications off"]},
}
EXE = re.compile(r"[^\\/:*?\"<>|]{1,80}\.exe", re.I)
_LOCK = threading.RLock()


class ProfileError(ValueError):
    status = 400


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / "profile.json"


def load(data_dir: Path) -> dict:
    try:
        d = json.loads(_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"active": d.get("active") or None, "triggers": [t for t in d.get("triggers") or [] if isinstance(t, dict) and t.get("profile") in PROFILES]}


def _save(data_dir: Path, dati: dict) -> None:
    f = _path(data_dir)
    nuovo = f.with_suffix(".tmp")
    nuovo.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
    os.replace(nuovo, f)


def set_triggers(data_dir: Path, voci) -> List[dict]:
    if not isinstance(voci, list) or len(voci) > 30:
        raise ProfileError("At most 30 programs.")
    pulite, visti = [], set()
    for v in voci:
        exe, profilo = str((v or {}).get("exe") or "").strip(), str((v or {}).get("profile") or "")
        if not EXE.fullmatch(exe):
            raise ProfileError("The program is a file name such as game.exe.")
        if profilo not in PROFILES:
            raise ProfileError("Unknown profile.")
        if exe.lower() not in visti:
            visti.add(exe.lower())
            pulite.append({"exe": exe, "profile": profilo})
    with _LOCK:
        dati = load(data_dir)
        dati["triggers"] = pulite
        _save(data_dir, dati)
    return pulite


def set_active(data_dir: Path, attivo: Optional[dict]) -> None:
    with _LOCK:
        dati = load(data_dir)
        dati["active"] = attivo
        _save(data_dir, dati)


def _powercfg(argomenti: List[str]) -> None:
    r = subprocess.run(["powercfg", *argomenti], capture_output=True, stdin=subprocess.DEVNULL, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).decode("oem", "replace").strip()[:200] or "powercfg failed")


def apply(profilo: str, powercfg: Callable[[List[str]], None] = _powercfg, write: Optional[Callable[[str, str, int], None]] = None, system: bool = False) -> dict:
    """Changes the settings of a profile; called inside a logged change, whose journal keeps what was there before.
    As SYSTEM (the background agent) the settings of the user are not reachable: only those of the power plan change."""
    p = PROFILES.get(profilo)
    if p is None:
        raise ProfileError("Unknown profile.")
    fatti, saltati = 0, []
    if p["plan"]:
        undo.before_plan()
        try:
            powercfg(["/setactive", p["plan"]])
            fatti += 1
        except OSError:  # PCs with modern standby only have the Balanced plan
            saltati.append("This PC has no High performance plan: the power plan stays as it is.")
    for gruppo, impostazione, valore in p["power"]:
        undo.before_power(gruppo, impostazione)
        try:
            for verbo in ("/setacvalueindex", "/setdcvalueindex"):
                powercfg([verbo, "SCHEME_CURRENT", gruppo, impostazione, str(valore)])
            fatti += 1
        except OSError:  # a hidden setting this PC does not have
            saltati.append("A power setting does not exist on this PC.")
    if p["power"]:
        try:
            powercfg(["/setactive", "SCHEME_CURRENT"])
        except OSError:
            saltati.append("The new power settings apply after the next restart.")
    if system and p["registry"]:
        saltati.append("The settings of the user change only when the console is open.")
    for chiave, nome, valore in () if system else p["registry"]:
        try:
            if write is None:
                from .tools import write_dword  # it records the value in the journal
                write_dword(undo.HKCU, chiave, nome, valore)
            else:
                write(chiave, nome, valore)
            fatti += 1
        except OSError:
            saltati.append("Windows refused one setting of the user.")
    if not fatti:
        raise OSError("nothing could be changed: " + " ".join(saltati))
    return {"profile": profilo, "changed": fatti, "skipped": saltati}


class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


def running_names() -> Set[str]:
    """File names of the programs running now, in lower case: about one millisecond."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for f in (k32.Process32FirstW, k32.Process32NextW):
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    foto = k32.CreateToolhelp32Snapshot(2, 0)
    if foto in (None, ctypes.c_void_p(-1).value):
        return set()
    voce, nomi = _Entry(), set()
    voce.dwSize = ctypes.sizeof(voce)
    try:
        ok = k32.Process32FirstW(foto, ctypes.byref(voce))
        while ok:
            nomi.add(voce.szExeFile.lower())
            ok = k32.Process32NextW(foto, ctypes.byref(voce))
    finally:
        k32.CloseHandle(foto)
    return nomi


def decide(dati: dict, nomi: Set[str]) -> Optional[tuple]:
    """What the watcher does now: ("on", profile, exe), ("off", exe) or nothing. A profile turned on by hand is never
    replaced or ended by a program, and one turned off by hand while its program runs stays off (see Watcher)."""
    attivo = dati["active"]
    if attivo:
        exe = str(attivo.get("exe") or "")
        return ("off", exe) if exe and exe.lower() not in nomi else None
    for t in dati["triggers"]:
        if t["exe"].lower() in nomi:
            return ("on", t["profile"], t["exe"])
    return None


class Watcher:
    """Looks at the running programs every five seconds, only when some program is linked to a profile."""

    def __init__(self, data_dir: Path, turn_on: Callable[[str, str], object], turn_off: Callable[[], object], names: Callable[[], Set[str]] = running_names):
        self.data_dir, self.turn_on, self.turn_off, self.names = data_dir, turn_on, turn_off, names
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.dismissed: Set[str] = set()  # ended by hand while the program is still open
        self.error = ""

    def tick(self) -> Optional[tuple]:
        dati = load(self.data_dir)
        if not dati["triggers"] and not (dati["active"] or {}).get("exe"):
            return None
        nomi = self.names()
        self.dismissed &= nomi
        scelta = decide(dict(dati, triggers=[t for t in dati["triggers"] if t["exe"].lower() not in self.dismissed]), nomi)
        if scelta is None:
            return None
        try:
            self.turn_on(scelta[1], scelta[2]) if scelta[0] == "on" else self.turn_off()
            self.error = ""
        except Exception as errore:  # noqa: BLE001 - said on the page; not tried again until the program is closed
            self.error = f"{datetime.now():%H:%M} {errore}"[:200]
            if scelta[0] == "on":
                self.dismissed.add(scelta[2].lower())
        return scelta

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), name="wmm-profiles", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self, fermo: threading.Event) -> None:
        while not fermo.wait(5):
            try:
                self.tick()
            except Exception as errore:  # noqa: BLE001
                self.error = str(errore)[:200]
