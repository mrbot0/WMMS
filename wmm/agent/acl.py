"""Folders that only administrators, SYSTEM and the account of the console can open (the private key of the HTTPS
certificate). The whole permission list is replaced through the Windows API, entries left by anyone else included, and
then read back: `restrict` answers True only for what is really in place."""
from __future__ import annotations

import contextlib
import ctypes
import os
import re
import secrets
import subprocess
from pathlib import Path
from typing import Iterator, List, Set, Tuple

from .autostart import current_user_sid

ADMINISTRATORS, SYSTEM = "S-1-5-32-544", "S-1-5-18"
TRUSTED_INSTALLER, CREATOR_OWNER, OWNER_RIGHTS = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464", "S-1-3-0", "S-1-3-4"
FILE_OBJECT, SDDL_REVISION = 1, 1
OWNER, DACL, PROTECTED, UNPROTECTED = 0x1, 0x4, 0x80000000, 0x20000000
FULL_CONTROL = 0x1F01FF
# Delete, change the permissions or the owner, delete what is inside, everything: enough to put another folder in its place.
REPLACE = 0x10000 | 0x40000 | 0x80000 | 0x40 | 0x10000000
WRITE = REPLACE | 0x2 | 0x4 | 0x40000000  # and add files or folders
_INHERIT_ONLY = 0x8


def long(percorso) -> str:
    """Names longer than 260 characters are normal inside a game: Windows takes them written like this."""
    p = str(percorso)
    return "\\\\?\\" + p if re.match(r"[A-Za-z]:\\", p) else p


def _api():
    advapi, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    p, d, w = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w, d, p, p]
    advapi.SetFileSecurityW.argtypes = [w, d, p]
    advapi.GetNamedSecurityInfoW.argtypes = [w, ctypes.c_int, d, p, p, p, p, p]
    advapi.ConvertSidToStringSidW.argtypes = [p, p]
    advapi.GetSecurityDescriptorControl.argtypes = [p, p, p]
    advapi.GetAce.argtypes = [p, d, p]
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [p, d, d, p, p]
    kernel.LocalFree.argtypes = [p]
    return advapi, kernel


def _set(percorso: Path, sddl: str, cosa: int) -> bool:
    """On this file or folder only: SetNamedSecurityInfo would hand the change down to what is inside, links included."""
    advapi, kernel = _api()
    descrittore = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, SDDL_REVISION, ctypes.byref(descrittore), None):
        return False
    try:
        return bool(advapi.SetFileSecurityW(long(percorso), cosa, descrittore))
    finally:
        kernel.LocalFree(descrittore)


def read(percorso: Path) -> Tuple[str, bool, List[Tuple[str, int, int]]]:
    """(owner, protected from inheritance, [(SID, access mask, type of the entry: 0 = allow)])."""
    padrone, fermo, voci = entries(percorso)
    return padrone, fermo, [v[:3] for v in voci]


def entries(percorso: Path) -> Tuple[str, bool, List[Tuple[str, int, int, int]]]:
    """Like `read`, with the inheritance flags of every entry."""
    advapi, kernel = _api()
    padrone, dacl, descrittore = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    codice = advapi.GetNamedSecurityInfoW(long(percorso), FILE_OBJECT, OWNER | DACL, ctypes.byref(padrone), None, ctypes.byref(dacl), None, ctypes.byref(descrittore))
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
            return testo(padrone) if padrone.value else "", False, [("S-1-1-0", FULL_CONTROL, 0, 0)]
        controllo, revisione = ctypes.c_uint16(), ctypes.c_uint32()
        advapi.GetSecurityDescriptorControl(descrittore, ctypes.byref(controllo), ctypes.byref(revisione))
        voci, quante = [], ctypes.cast(dacl, ctypes.POINTER(ctypes.c_uint16))[2]  # ACL.AceCount
        for i in range(quante):
            ace = ctypes.c_void_p()
            if not advapi.GetAce(dacl, i, ctypes.byref(ace)) or not ace.value:
                raise OSError(f"the permissions of {percorso} could not be read")
            tipo, eredita = ctypes.cast(ace, ctypes.POINTER(ctypes.c_uint8))[0], ctypes.cast(ace, ctypes.POINTER(ctypes.c_uint8))[1]
            maschera = ctypes.cast(ace, ctypes.POINTER(ctypes.c_uint32))[1]
            voci.append((testo(ctypes.c_void_p(ace.value + 8)), maschera, tipo, eredita))
        return testo(padrone), bool(controllo.value & 0x1000), voci  # SE_DACL_PROTECTED
    finally:
        kernel.LocalFree(descrittore)


def open_to_others(percorso: Path, diritti: int = WRITE) -> bool:
    """Someone who is not an administrator, Windows or this account can do this to the folder itself."""
    if len(Path(percorso).parts) == 1:
        diritti &= ~0x10000  # nobody can delete or rename the root of a disk, whatever its list says
    fidati = {ADMINISTRATORS, SYSTEM, TRUSTED_INSTALLER, CREATOR_OWNER, OWNER_RIGHTS, current_user_sid()}
    padrone, _, voci = entries(percorso)
    # S-1-15-…: Store apps, which also need the rights of the person who runs them.
    return padrone not in fidati or any(tipo == 0 and sid not in fidati and not sid.startswith("S-1-15-") and maschera & diritti and not eredita & _INHERIT_ONLY for sid, maschera, tipo, eredita in voci)


def replaceable(percorso: Path) -> bool:
    """On the way to this file there is a link, or a folder that someone else can swap for another one."""
    p = Path(percorso)
    if _link(p):
        return True
    for n, cartella in enumerate(p.parents):
        if len(cartella.parts) > 1 and _link(cartella):
            return True
        if open_to_others(cartella, WRITE if n == 0 else REPLACE):
            return True
    return False


def sddl(percorso: Path) -> str:
    """The permission list as text, inherited entries included."""
    advapi, _ = _api()
    descrittore = ctypes.c_void_p()
    codice = advapi.GetNamedSecurityInfoW(long(percorso), FILE_OBJECT, DACL, None, None, None, None, ctypes.byref(descrittore))
    return _text(codice, descrittore, str(percorso))


def sddl_of(maniglia: int) -> str:
    """The same, of a file already open."""
    advapi, _ = _api()
    descrittore = ctypes.c_void_p()
    advapi.GetSecurityInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32] + [ctypes.c_void_p] * 5
    codice = advapi.GetSecurityInfo(maniglia, FILE_OBJECT, DACL, None, None, None, None, ctypes.byref(descrittore))
    return _text(codice, descrittore, "")


def _text(codice: int, descrittore: ctypes.c_void_p, percorso: str) -> str:
    advapi, kernel = _api()
    testo = ctypes.c_wchar_p()
    if codice:
        raise OSError(codice, "the permissions could not be read", percorso)
    try:
        if not advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descrittore, SDDL_REVISION, DACL, ctypes.byref(testo), None):
            raise OSError(ctypes.get_last_error(), "the permissions could not be read", percorso)
        valore = testo.value or ""
        kernel.LocalFree(testo)
        return valore
    finally:
        kernel.LocalFree(descrittore)


class _Attributes(ctypes.Structure):  # SECURITY_ATTRIBUTES
    _fields_ = [("nLength", ctypes.c_uint32), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", ctypes.c_int)]


def new_folder(percorso: Path, altri: str = "") -> None:
    """Made already closed, in one step: only administrators and SYSTEM, plus the entries in `altri`. Fails if it is there."""
    advapi, kernel = _api()
    kernel.CreateDirectoryW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p]
    admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    ammessi = [ADMINISTRATORS, SYSTEM] + ([] if admin else [current_user_sid()])  # without rights it would close itself out
    testo = (f"O:{ADMINISTRATORS}" if admin else "") + "D:P" + "".join(f"(A;OICI;FA;;;{sid})" for sid in ammessi) + altri
    descrittore = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(testo, SDDL_REVISION, ctypes.byref(descrittore), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        attributi = _Attributes(ctypes.sizeof(_Attributes), descrittore, 0)
        if not kernel.CreateDirectoryW(str(percorso), ctypes.byref(attributi)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.LocalFree(descrittore)


@contextlib.contextmanager
def held(*cartelle: Path) -> Iterator[None]:
    """While they are held, these folders and the ones above them cannot be renamed, deleted or replaced. A link on the way is refused."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.GetFinalPathNameByHandleW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    maniglie = []
    try:
        for c in cartelle:
            voluto = os.path.normcase(os.path.realpath(c))
            # FILE_LIST_DIRECTORY, shared for reading and writing but not for deleting; the link itself, not where it goes.
            m = k.CreateFileW(str(c), 1, 1 | 2, None, 3, 0x02000000 | 0x00200000, None)
            if m == ctypes.c_void_p(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            maniglie.append(m)
            vero = ctypes.create_unicode_buffer(32768)
            k.GetFinalPathNameByHandleW(m, vero, len(vero), 0)
            if _link(Path(c)) or os.path.normcase(vero.value.removeprefix("\\\\?\\")) != voluto:
                raise OSError(f"{c} is a link to another place")
        yield
    finally:
        for m in maniglie:
            k.CloseHandle(m)


def renewed(testo: str, vicino: Path) -> str:
    """The same permissions for a folder that comes back: what it inherits is taken again from the folder it goes in."""
    if testo.startswith("D:P"):
        return testo
    prova = vicino.with_name(f"{vicino.name}.{secrets.token_hex(4)}")
    prova.mkdir()
    try:
        ereditate = [v for v in re.findall(r"\([^)]*\)", sddl(prova)) if "ID" in re.findall("..", v.split(";")[1])]
    finally:
        prova.rmdir()
    proprie = [v for v in re.findall(r"\([^)]*\)", testo) if "ID" not in re.findall("..", v.split(";")[1])]
    return "D:AI" + "".join(proprie + ereditate)


def explicit(testo: str) -> str:
    """The same permissions without the ones above: what was inherited becomes its own, nothing new comes in."""
    voci = re.sub(r"^D:[A-Z_]*", "", testo)
    return "D:P" + re.sub(r"\((\w+);((?:[A-Z]{2})*);", lambda m: f"({m[1]};{''.join(f for f in re.findall('..', m[2]) if f != 'ID')};", voci)


def set_list(percorso: Path, testo: str) -> None:
    protetta = testo.startswith("D:P")
    if testo.startswith("D:AI"):
        testo = "D:AR" + testo[2:]  # without the request Windows forgets that the entries follow the folder above
    if not testo.startswith("D:") or not _set(Path(percorso), testo, DACL | (PROTECTED if protetta else UNPROTECTED)):
        raise OSError(ctypes.get_last_error(), "the permissions could not be set", str(percorso))


def set_list_of(maniglia: int, testo: str) -> None:
    """The same on a file already open (with the right to change its permissions): whatever has its name meanwhile."""
    advapi, kernel = _api()
    advapi.SetKernelObjectSecurity.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    protetta, descrittore = testo.startswith("D:P"), ctypes.c_void_p()
    if testo.startswith("D:AI"):
        testo = "D:AR" + testo[2:]
    if not testo.startswith("D:") or not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(testo, SDDL_REVISION, ctypes.byref(descrittore), None):
        raise OSError("the permissions could not be read")
    try:
        if not advapi.SetKernelObjectSecurity(maniglia, DACL | (PROTECTED if protetta else UNPROTECTED), descrittore):
            raise ctypes.WinError(ctypes.get_last_error())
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
