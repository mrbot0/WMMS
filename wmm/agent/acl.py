"""Folders that only administrators, SYSTEM and the account of the console can open (the private key of the HTTPS
certificate). The whole permission list is replaced through the Windows API, entries left by anyone else included, and
then read back: `restrict` answers True only for what is really in place."""
from __future__ import annotations

import ctypes
import os
import secrets
from pathlib import Path
from typing import List, Set, Tuple

from .autostart import current_user_sid

ADMINISTRATORS, SYSTEM = "S-1-5-32-544", "S-1-5-18"
FILE_OBJECT, SDDL_REVISION = 1, 1
OWNER, DACL, PROTECTED, UNPROTECTED = 0x1, 0x4, 0x80000000, 0x20000000
FULL_CONTROL = 0x1F01FF


def _api():
    advapi, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    p, d, w = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w, d, p, p]
    advapi.GetSecurityDescriptorDacl.argtypes = [p, p, p, p]
    advapi.GetSecurityDescriptorOwner.argtypes = [p, p, p]
    advapi.SetNamedSecurityInfoW.argtypes = [w, ctypes.c_int, d, p, p, p, p]
    advapi.GetNamedSecurityInfoW.argtypes = [w, ctypes.c_int, d, p, p, p, p, p]
    advapi.ConvertSidToStringSidW.argtypes = [p, p]
    advapi.GetSecurityDescriptorControl.argtypes = [p, p, p]
    advapi.GetAce.argtypes = [p, d, p]
    kernel.LocalFree.argtypes = [p]
    return advapi, kernel


def _set(percorso: Path, sddl: str, cosa: int) -> bool:
    advapi, kernel = _api()
    descrittore, dacl, padrone, c, e = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int(), ctypes.c_int()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, SDDL_REVISION, ctypes.byref(descrittore), None):
        return False
    try:
        if cosa & DACL:
            advapi.GetSecurityDescriptorDacl(descrittore, ctypes.byref(c), ctypes.byref(dacl), ctypes.byref(e))
        else:
            advapi.GetSecurityDescriptorOwner(descrittore, ctypes.byref(padrone), ctypes.byref(e))
        return advapi.SetNamedSecurityInfoW(str(percorso), FILE_OBJECT, cosa, padrone, None, dacl, None) == 0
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


def _plain(p: Path) -> bool:
    """Not a link: changing the permissions of a link changes those of the file it points to, anywhere on the PC."""
    s = os.lstat(p)
    return not getattr(s, "st_file_attributes", 0) & 0x400 and (os.path.isdir(p) or s.st_nlink <= 1)


def write_new(percorso: Path, testo: str) -> None:
    """Always a new file: one that was already there may still be open in a program that was allowed to read it."""
    prova = percorso.with_name(f"{percorso.name}.{secrets.token_hex(8)}")
    try:
        with open(prova, "x", encoding="ascii") as f:
            f.write(testo)
        os.replace(prova, percorso)
    finally:
        prova.unlink(missing_ok=True)


def restrict(cartella: Path) -> bool:
    """Only administrators, SYSTEM and this account, on the folder and on every file in it."""
    if os.name != "nt":
        return False
    cartella = Path(cartella)
    try:
        ammessi = {ADMINISTRATORS, SYSTEM}
        try:
            io = current_user_sid()
        except (OSError, RuntimeError, ValueError):
            io = ""
        if io:
            ammessi.add(io)
        tutto = "".join(f"(A;OICI;FA;;;{sid})" for sid in sorted(ammessi))

        def padrone(p: Path) -> None:  # an owner can always change the permissions back
            if read(p)[0] not in ammessi and not _set(p, f"O:{ADMINISTRATORS}", OWNER) and io:
                _set(p, f"O:{io}", OWNER)
        if not _plain(cartella) or not all(_plain(p) for p in cartella.iterdir()):  # Windows hands the change down to what is inside
            return False
        padrone(cartella)
        if not _set(cartella, "D:P" + tutto, DACL | PROTECTED) or not _only(cartella, ammessi, True):
            return False
        for p in cartella.iterdir():  # from here on nobody else can add files
            if not _plain(p):
                return False
            padrone(p)
            _set(p, "D:", DACL | UNPROTECTED)  # nothing of its own: only what the folder gives
        return _only(cartella, ammessi, True) and all(_only(p, ammessi, False) for p in cartella.iterdir())
    except OSError:
        return False
