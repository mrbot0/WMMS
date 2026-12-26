"""Earlier versions of a file (2.20), from the restore points: Windows keeps a copy of the disk as it was that day, and a
file changed or deleted by mistake is often still there. A version is only copied next to the original with another
name: nothing is ever replaced. Reading the restore points needs an administrator."""
from __future__ import annotations

import ctypes
import json
import msvcrt
import os
import re
import shutil
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Callable, List, Optional

from . import acl

SHADOW = re.compile(r"\\\\\?\\GLOBALROOT\\Device\\HarddiskVolumeShadowCopy\d{1,6}")
LIST = r"""@(Get-CimInstance Win32_ShadowCopy -ErrorAction Stop | ForEach-Object {
 [pscustomobject]@{ device = $_.DeviceObject; volume = $_.VolumeName; date = $_.InstallDate.ToString('yyyy-MM-ddTHH:mm:ss') } }) | ConvertTo-Json -Compress"""


class ShadowError(ValueError):
    status = 409


def _query() -> List[dict]:
    from .restore import _powershell
    r = _powershell(LIST, 60)
    if r.returncode != 0:
        raise ShadowError("Windows did not list the restore points: administrator rights are needed.")
    testo = r.stdout if isinstance(r.stdout, str) else r.stdout.decode("utf-8", "replace")
    dati = json.loads(testo) if testo.strip() else []
    return [dati] if isinstance(dati, dict) else list(dati or [])


def volume_name(lettera: str) -> str:
    nome = ctypes.create_unicode_buffer(64)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(wintypes.LPCWSTR(lettera + ":\\"), nome, 64):
        return ""
    return nome.value


def copies(lettera: str, query: Callable[[], List[dict]] = _query, name: Callable[[str], str] = volume_name) -> List[dict]:
    """The copies of one disk, newest first."""
    volume = name(lettera).lower()
    voci = [v for v in query() if volume and str(v.get("volume") or "").lower() == volume and SHADOW.fullmatch(str(v.get("device") or ""))]
    return sorted(({"device": v["device"], "date": str(v["date"])} for v in voci), key=lambda v: v["date"], reverse=True)


def _split(percorso: str) -> tuple:
    p = Path(os.path.normpath(str(percorso or "").strip().strip('"')))
    if not re.fullmatch(r"[A-Za-z]:", p.drive) or not p.root or len(p.parts) < 2 or ".." in p.parts:
        raise ShadowError("Write the whole path of a file, for example C:\\Users\\Anna\\Documents\\budget.xlsx.")
    return p, str(p)[3:]


def versions(percorso: str, disponibili: Optional[List[dict]] = None) -> dict:
    """The different versions of a file, or what a folder contained that is no longer there."""
    p, relativo = _split(percorso)
    tutte = copies(p.drive[0].upper()) if disponibili is None else disponibili
    adesso = p.stat() if p.is_file() else None
    if p.is_dir():
        return dict(_missing(p, relativo, tutte), copies=len(tutte), path=str(p), folder=True, versions=[])
    viste, voci = set(), []
    for c in tutte:
        try:
            s = os.stat(os.path.join(c["device"], relativo))
        except OSError:
            continue
        chiave = (s.st_size, int(s.st_mtime))
        if chiave in viste:
            continue  # the same version in more than one copy: the newest is enough
        viste.add(chiave)
        voci.append({"copy": c["date"], "modified": datetime.fromtimestamp(s.st_mtime).isoformat(timespec="seconds"), "size": s.st_size,
                     "same": bool(adesso and adesso.st_size == s.st_size and int(adesso.st_mtime) == int(s.st_mtime))})
    return {"path": str(p), "folder": False, "exists": adesso is not None, "copies": len(tutte), "versions": voci, "missing": []}


def _missing(p: Path, relativo: str, tutte: List[dict], massimo: int = 200) -> dict:
    """Files that were in a folder and are gone, each with its most recent version."""
    presenti = {n.lower() for n in os.listdir(p)}
    persi: dict = {}
    for c in tutte:
        try:
            voci = list(os.scandir(os.path.join(c["device"], relativo)))
        except OSError:
            continue
        for v in voci:
            if v.name.lower() in presenti or v.name.lower() in persi or len(persi) >= massimo:
                continue
            try:
                if v.is_file(follow_symlinks=False):
                    s = v.stat(follow_symlinks=False)
                    persi[v.name.lower()] = {"name": v.name, "path": str(p / v.name), "copy": c["date"], "size": s.st_size,
                                             "modified": datetime.fromtimestamp(s.st_mtime).isoformat(timespec="seconds")}
            except OSError:
                continue
    return {"exists": True, "missing": sorted(persi.values(), key=lambda v: v["modified"], reverse=True)}


def _access(percorso: str) -> bytes:
    """Who can open that version, ready for a new file: nothing is added from the folder where it goes."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.GetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    serve = wintypes.DWORD()
    adv.GetFileSecurityW(percorso, 4, None, 0, ctypes.byref(serve))  # DACL_SECURITY_INFORMATION
    dati = ctypes.create_string_buffer(serve.value or 1)
    if not adv.GetFileSecurityW(percorso, 4, dati, serve.value, ctypes.byref(serve)):
        raise OSError(ctypes.get_last_error(), "The access rights of the file could not be read.")
    controllo = int.from_bytes(dati.raw[2:4], "little")
    if not controllo & 0x4 or not int.from_bytes(dati.raw[16:20], "little"):
        raise OSError("This version has no list of who can open it: it is not restored from here.")
    return dati.raw[:2] + (controllo | 0x1000).to_bytes(2, "little") + dati.raw[4:]  # SE_DACL_PROTECTED


def _new_file(percorso: str, accesso: bytes) -> BinaryIO:
    """A new file with these rights from its first moment, that nobody else can open while it is written."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    descrittore = ctypes.create_string_buffer(accesso, len(accesso))
    attributi = acl._Attributes(ctypes.sizeof(acl._Attributes), ctypes.cast(descrittore, ctypes.c_void_p), 0)
    maniglia = k32.CreateFileW(percorso, 0x40000000, 0, ctypes.byref(attributi), 1, 0x80, None)  # GENERIC_WRITE, no sharing, CREATE_NEW
    if maniglia == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(maniglia, os.O_BINARY | os.O_WRONLY), "wb")


def restore(percorso: str, copia: str, data_dir: Path, disponibili: Optional[List[dict]] = None) -> dict:
    """Copies a version next to the original as "name (2026-12-20 10.30).ext"; an existing file is never replaced."""
    p, relativo = _split(percorso)
    from .mover import _forbidden, _inside, _norm
    if any(_inside(_norm(p.parent), d) for d in _forbidden(data_dir)[0]):
        raise ShadowError("Files of Windows and of this console are not restored from here: use System Restore.")
    if not p.parent.is_dir():
        raise ShadowError("The folder of this file is gone: create it again, then restore the file.")
    tutte = copies(p.drive[0].upper()) if disponibili is None else disponibili
    scelta = next((c for c in tutte if c["date"] == copia), None)
    if scelta is None:
        raise ShadowError("This copy of the disk is no longer there: Windows deletes the oldest when it needs room.")
    origine = os.path.join(scelta["device"], relativo)
    if not os.path.isfile(origine):
        raise ShadowError("This version is no longer there.")
    s = os.stat(origine)
    if shutil.disk_usage(p.parent).free < s.st_size + (1 << 30):
        raise ShadowError("There is not enough free space for the copy.")
    accesso = _access(origine)
    quando = datetime.fromtimestamp(s.st_mtime).strftime("%Y-%m-%d %H.%M")
    for n in range(100):
        destinazione = p.with_name(f"{p.stem} ({quando}{f', {n + 1}' if n else ''}){p.suffix}")
        try:
            uscita = _new_file(str(destinazione), accesso)
        except FileExistsError:
            continue
        break
    else:
        raise ShadowError("There are already too many copies of this version in the folder.")
    try:
        with uscita, open(origine, "rb") as f:
            shutil.copyfileobj(f, uscita, 4 << 20)
        os.utime(destinazione, (s.st_atime, s.st_mtime))
    except OSError:
        try:
            os.unlink(destinazione)  # the unfinished copy, made here
        except OSError:
            pass
        raise
    return {"path": str(destinazione), "size": s.st_size}
