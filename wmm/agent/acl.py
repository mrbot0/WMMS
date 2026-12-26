"""Folders that only administrators, SYSTEM and the account of the console can open (the private key of the HTTPS
certificate). The whole permission list is replaced through the Windows API, entries left by anyone else included, and
then read back: `restrict` answers True only for what is really in place."""
from __future__ import annotations

import ctypes
import os
import secrets
import subprocess
from pathlib import Path
from typing import List, Set, Tuple

from .autostart import current_user_sid

ADMINISTRATORS, SYSTEM = "S-1-5-32-544", "S-1-5-18"
FILE_OBJECT, SDDL_REVISION = 1, 1
OWNER, DACL, PROTECTED = 0x1, 0x4, 0x80000000
FULL_CONTROL = 0x1F01FF


def _api():
    advapi, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    p, d, w = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w, d, p, p]
    advapi.SetFileSecurityW.argtypes = [w, d, p]
    advapi.GetNamedSecurityInfoW.argtypes = [w, ctypes.c_int, d, p, p, p, p, p]
    advapi.ConvertSidToStringSidW.argtypes = [p, p]
    advapi.GetSecurityDescriptorControl.argtypes = [p, p, p]
    advapi.GetAce.argtypes = [p, d, p]
    kernel.LocalFree.argtypes = [p]
    return advapi, kernel


def _set(percorso: Path, sddl: str, cosa: int) -> bool:
    """On this file or folder only: SetNamedSecurityInfo would hand the change down to what is inside, links included."""
    advapi, kernel = _api()
    descrittore = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, SDDL_REVISION, ctypes.byref(descrittore), None):
        return False
    try:
        return bool(advapi.SetFileSecurityW(str(percorso), cosa, descrittore))
    finally:
        kernel.LocalFree(descrittore)


def read(percorso: Path) -> Tuple[str, bool, List[Tuple[str, int, int]]]:
    """(owner, protected from inheritance, [(SID, access mask, type of the entry: 0 = allow)])."""
    advapi, kernel = _api()
    padrone, dacl, descrittore = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    codice = advapi.GetNamedSecurityInfoW(str(percorso), FILE_OBJECT, OWNER | DACL, ctypes.byref(padrone), None, ctypes.byref(dacl), None, ctypes.byref(descrittore))
    if codice:
        raise OSError(codice, "the permissions could not be read", str(percorso))

    def testo(sid) -> str:
        s = ctypes.c_wchar_p()
        if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(s)):
            return ""
        valore = s.value or ""
        kernel.LocalFree(s)
        return valore
    try:
        if not dacl.value:  # no list at all: everyone has full access (also what FAT and exFAT drives answer)
            return testo(padrone) if padrone.value else "", False, [("S-1-1-0", FULL_CONTROL, 0)]
        controllo, revisione = ctypes.c_uint16(), ctypes.c_uint32()
        advapi.GetSecurityDescriptorControl(descrittore, ctypes.byref(controllo), ctypes.byref(revisione))
        voci, quante = [], ctypes.cast(dacl, ctypes.POINTER(ctypes.c_uint16))[2]  # ACL.AceCount
        for i in range(quante):
            ace = ctypes.c_void_p()
            if not advapi.GetAce(dacl, i, ctypes.byref(ace)) or not ace.value:
                raise OSError(f"the permissions of {percorso} could not be read")
            tipo = ctypes.cast(ace, ctypes.POINTER(ctypes.c_uint8))[0]
            maschera = ctypes.cast(ace, ctypes.POINTER(ctypes.c_uint32))[1]
            voci.append((testo(ctypes.c_void_p(ace.value + 8)), maschera, tipo))
        return testo(padrone), bool(controllo.value & 0x1000), voci  # SE_DACL_PROTECTED
    finally:
        kernel.LocalFree(descrittore)


def _only(percorso: Path, ammessi: Set[str], protetto: bool) -> bool:
    padrone, fermo, voci = read(percorso)
    return padrone in ammessi and (fermo or not protetto) and bool(voci) and all(sid in ammessi and tipo == 0 for sid, _, tipo in voci)


def _link(p: Path) -> bool:
    """A link, or a second name of a file that lives elsewhere: its permissions are those of the other file."""
    s = os.lstat(p)
    return bool(getattr(s, "st_file_attributes", 0) & 0x400) or (not os.path.isdir(p) and s.st_nlink > 1)


def write_new(percorso: Path, testo: str) -> None:
    """Always a new file: one that was already there may still be open in a program that was allowed to read it."""
    prova = percorso.with_name(f"{percorso.name}.{secrets.token_hex(8)}")
    try:
        with open(prova, "x", encoding="ascii") as f:
            f.write(testo)
        os.replace(prova, percorso)
    finally:
        prova.unlink(missing_ok=True)


def exposed(percorso: Path) -> bool:
    """Someone else owned or could open this file until now."""
    try:
        ammessi = {ADMINISTRATORS, SYSTEM, current_user_sid()}
        padrone, _, voci = read(percorso)
        return padrone not in ammessi or any(tipo == 0 and sid not in ammessi for sid, _, tipo in voci)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return False


def restrict(cartella: Path) -> bool:
    """Only administrators, SYSTEM and this account, on the folder and on every file in it. The folder first: from then on
    nobody else can add anything. Links found inside are removed (the link, never what it points to)."""
    if os.name != "nt":
        return False
    cartella = Path(cartella)
    try:
        ammessi = {ADMINISTRATORS, SYSTEM}
        try:
            io = current_user_sid()
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            io = ""
        if io:
            ammessi.add(io)

        def chiudi(p: Path, eredita: str) -> bool:
            if read(p)[0] not in ammessi and not _set(p, f"O:{ADMINISTRATORS}", OWNER) and io:
                _set(p, f"O:{io}", OWNER)  # an owner can always change the permissions back
            return _set(p, "D:P" + "".join(f"(A;{eredita};FA;;;{sid})" for sid in sorted(ammessi)), DACL | PROTECTED) and _only(p, ammessi, True)
        if _link(cartella) or not chiudi(cartella, "OICI"):
            return False
        tutti = True
        for p in list(cartella.iterdir()):  # every entry, whatever happened to the one before: a planted one must not leave the key open
            try:
                if _link(p):
                    p.rmdir() if os.path.isdir(p) else p.unlink()
                elif not os.path.isdir(p) and not chiudi(p, ""):
                    tutti = False  # a folder is left alone: no key lives there, and one still open elsewhere can become a link at any time
            except OSError:
                tutti = False
        return tutti
    except OSError:
        return False
