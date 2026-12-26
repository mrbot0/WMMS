"""Which program keeps a file or a folder locked (2.20). Windows answers itself, through the Restart Manager that the
installers use: names, numbers of the processes and whether a restart is needed. Only reading: closing the program goes
through the process routes, with their confirmations. A file nobody can free can be deleted at the next restart."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import acl

MAX_FILES = 3000
KIND = {3: "Service", 4: "Windows Explorer", 5: "Console"}


class LockError(ValueError):
    status = 409


class _Unique(ctypes.Structure):
    _fields_ = [("pid", wintypes.DWORD), ("start", wintypes.FILETIME)]


class _Info(ctypes.Structure):
    _fields_ = [("process", _Unique), ("name", wintypes.WCHAR * 256), ("service", wintypes.WCHAR * 64), ("type", ctypes.c_int),
                ("status", wintypes.ULONG), ("session", wintypes.DWORD), ("restartable", wintypes.BOOL)]


def _restart_manager(file: List[str]) -> List[dict]:
    rm = ctypes.WinDLL("rstrtmgr")
    sessione, chiave = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    if rm.RmStartSession(ctypes.byref(sessione), 0, chiave):
        raise OSError("the Restart Manager did not start")
    try:
        elenco = (wintypes.LPCWSTR * len(file))(*file)
        errore = rm.RmRegisterResources(sessione, len(file), elenco, 0, None, 0, None)
        if errore:
            raise OSError(f"Windows cannot check these files (error {errore})")
        servono, trovati, motivo = wintypes.UINT(), wintypes.UINT(0), wintypes.DWORD()
        voci = (_Info * 1)()
        for _ in range(5):  # the list can grow between the two calls
            errore = rm.RmGetList(sessione, ctypes.byref(servono), ctypes.byref(trovati), voci, ctypes.byref(motivo))
            if errore == 0:
                return [{"pid": v.process.pid, "name": v.name, "service": v.service, "type": v.type} for v in voci[:trovati.value]]
            if errore != 234:  # ERROR_MORE_DATA
                raise OSError(f"Windows did not answer (error {errore})")
            voci = (_Info * (servono.value + 5))()
            trovati = wintypes.UINT(servono.value + 5)
        return []
    finally:
        rm.RmEndSession(sessione)


def _files(cartella: Path) -> List[str]:
    fuori: List[str] = []
    pila = [str(cartella)]
    while pila and len(fuori) < MAX_FILES:
        try:
            voci = list(os.scandir(pila.pop()))
        except OSError:
            continue
        for v in voci:
            try:
                if getattr(v.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400:  # a link: its files are elsewhere
                    continue
                if v.is_dir(follow_symlinks=False):
                    pila.append(v.path)
                elif len(fuori) < MAX_FILES:
                    fuori.append(v.path)
            except OSError:
                continue
    return fuori


def check_path(percorso: str) -> Path:
    p = Path(str(percorso or "").strip().strip('"'))
    if not p.is_absolute() or str(p).startswith("\\\\"):
        raise LockError("Write the whole path of a file or a folder of this PC, for example C:\\Users\\Anna\\file.docx.")
    if not p.exists():
        raise LockError("This file or folder does not exist.")
    return p


def who(percorso: str, manager: Callable[[List[str]], List[dict]] = _restart_manager, inside: Optional[Callable[[Path], List[str]]] = None) -> dict:
    p = check_path(percorso)
    cartella = p.is_dir()
    file = _files(p) if cartella else [str(p)]
    trovati: Dict[int, dict] = {}
    for i in range(0, len(file), 500):
        for v in manager(file[i:i + 500]):
            trovati.setdefault(v["pid"], dict(v, kind=KIND.get(v["type"], "Program")))
    from .processes import CRITICAL_PROCESSES, image_path
    voci = []
    for pid, v in trovati.items():
        percorso_exe = image_path(pid) or ""
        exe = os.path.basename(percorso_exe) or v["name"]
        voci.append(dict(v, exe=exe, path=percorso_exe, own=pid == os.getpid(), critical=pid in (0, 4) or exe.lower().removesuffix(".exe") in CRITICAL_PROCESSES))
    if cartella and inside is None:
        from .mover import running_inside as inside  # type: ignore[assignment]
    da_qui = inside(p) if cartella and inside else []
    return {"path": str(p), "folder": cartella, "files": len(file), "partial": len(file) >= MAX_FILES, "programs": sorted(voci, key=lambda v: v["name"].lower()),
            "running": [n for n in da_qui if n.lower() not in {v["exe"].lower() for v in voci}]}


def delete_at_restart(percorso: str, data_dir: Path, move: Optional[Callable[[str], bool]] = None) -> dict:
    """One file, deleted by Windows before the next start. Files of Windows, of the programs and of this console: never."""
    p = check_path(percorso)
    if p.is_dir():
        raise LockError("Only a single file can be deleted at the next restart.")
    from .mover import _forbidden, _inside, _norm
    n = _norm(p)
    dentro, _ = _forbidden(data_dir)
    programmi = [_norm(x) for x in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")) if x]
    if any(_inside(n, d) for d in dentro + programmi) or len(p.parts) < 3:
        raise LockError("This file belongs to Windows, to an installed program or to this console: it is not deleted from here.")
    try:
        scambiabile = acl.replaceable(p)
    except OSError as e:
        raise LockError(f"Windows did not say who can change this folder: {e.strerror or e}") from None
    if scambiabile:  # Windows deletes by name, as SYSTEM: whoever can swap a folder on the way would choose the file
        raise LockError("Other users of this PC can change the folder of this file, or there is a link on the way: delete it by hand after a restart.")
    if move is None:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.MoveFileExW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]

        def move(file: str) -> bool:
            if not k32.MoveFileExW(file, None, 4):  # MOVEFILE_DELAY_UNTIL_REBOOT
                raise OSError(ctypes.get_last_error(), "Windows refused")
            return True
    move(str(p))
    return {"path": str(p), "restart": True}
