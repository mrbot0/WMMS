"""Copying and deleting a folder that other users of the PC may be changing meanwhile (2.20).

Everything is done on the file that was opened, never on its name alone: while a file is open here nobody can rename,
replace or write it, and Windows says where it really is, so a link put on the way is noticed. The permissions of the
copy are those read from the same file as the data."""
from __future__ import annotations

import concurrent.futures as cf
import ctypes
import os
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Dict, List

from . import acl
from .acl import long

WORKERS = 8
_READ_CONTROL, _DELETE, _READ_DATA, _READ_ATTRIBUTES = 0x20000, 0x10000, 0x1, 0x80
_SHARE_READ, _SHARE_ALL = 1, 7
_OPEN = 0x02000000 | 0x00200000  # folders too, and the link itself instead of what it points to
_INVALID = ctypes.c_void_p(-1).value


class _Info(ctypes.Structure):  # BY_HANDLE_FILE_INFORMATION
    _fields_ = [("attributes", wintypes.DWORD), ("created", wintypes.FILETIME), ("accessed", wintypes.FILETIME), ("written", wintypes.FILETIME), ("volume", wintypes.DWORD),
                ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD), ("links", wintypes.DWORD), ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD)]


def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    p, d, w = ctypes.c_void_p, wintypes.DWORD, wintypes.LPCWSTR
    k.CreateFileW.argtypes, k.CreateFileW.restype = [w, d, d, p, d, d, p], p
    k.CloseHandle.argtypes = [p]
    k.GetFinalPathNameByHandleW.argtypes = [p, wintypes.LPWSTR, d, d]
    k.GetFileInformationByHandle.argtypes = [p, p]
    k.SetFileInformationByHandle.argtypes = [p, ctypes.c_int, p, d]
    k.SetFileTime.argtypes = [p, p, p, p]
    k.CopyFileExW.argtypes = [w, w, p, p, p, d]
    return k


K = _kernel()


def _place(p: Path) -> str:
    """Where it really is, without following the folder itself when it is a link."""
    return os.path.join(os.path.realpath(Path(p).parent), Path(p).name)


class Opened:
    """A file or folder open under the name it should have; refused when it is somewhere else."""

    def __init__(self, percorso: str, accesso: int, condivisi: int):
        self.path = percorso
        self.handle = K.CreateFileW(long(percorso), accesso, condivisi, None, 3, _OPEN, None)
        if self.handle == _INVALID:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            vero = ctypes.create_unicode_buffer(32768)
            self.info = _Info()
            if not K.GetFinalPathNameByHandleW(self.handle, vero, len(vero), 0) or not K.GetFileInformationByHandle(self.handle, ctypes.byref(self.info)):
                raise ctypes.WinError(ctypes.get_last_error())
            if os.path.normcase(vero.value) != os.path.normcase(long(percorso)):
                raise OSError(f"There is a link inside: {percorso}")
        except OSError:
            self.close()
            raise

    @property
    def link(self) -> bool:
        return bool(self.info.attributes & 0x400)

    def close(self) -> None:
        K.CloseHandle(self.handle)

    def __enter__(self) -> "Opened":
        return self

    def __exit__(self, *_) -> None:
        self.close()


def _times(percorso: str, info: _Info) -> None:
    m = K.CreateFileW(long(percorso), 0x100, _SHARE_ALL, None, 3, _OPEN, None)  # FILE_WRITE_ATTRIBUTES
    if m != _INVALID:
        K.SetFileTime(m, ctypes.byref(info.created), ctypes.byref(info.accessed), ctypes.byref(info.written))
        K.CloseHandle(m)


def copy(da: Path, a: Path, ferma: threading.Event) -> Dict[str, str]:
    """Copies what is in `da` into the empty folder `a`; {name inside: its permissions}, the folder itself as ""."""
    radice, meta = _place(da), _place(a)
    permessi: Dict[str, str] = {}
    cartelle: Dict[str, _Info] = {}
    annulla = wintypes.BOOL(0)

    def uno(rel: str) -> None:
        if ferma.is_set():
            return
        with Opened(os.path.join(radice, rel), _READ_CONTROL | _READ_ATTRIBUTES | _READ_DATA, _SHARE_READ) as f:
            if f.link:
                raise OSError(f"There is a link inside: {rel}")
            permessi[rel] = acl.sddl_of(f.handle)
            nuovo = os.path.join(meta, rel)
            if not K.CopyFileExW(long(f.path), long(nuovo), None, None, ctypes.byref(annulla), 1):  # fails if it exists
                raise ctypes.WinError(ctypes.get_last_error())
            _times(nuovo, f.info)

    with cf.ThreadPoolExecutor(WORKERS, thread_name_prefix="wmm-copy") as pool:
        futuri: List[cf.Future] = []
        try:
            pila = [""]
            while pila and not ferma.is_set():
                rel = pila.pop()
                with Opened(os.path.join(radice, rel) if rel else radice, _READ_CONTROL | _READ_ATTRIBUTES | _READ_DATA, 1 | 2) as c:
                    if c.link:
                        raise OSError(f"There is a link inside: {rel or radice}")
                    permessi[rel], cartelle[rel] = acl.sddl_of(c.handle), c.info
                    voci = list(os.scandir(long(c.path)))
                if rel:
                    os.mkdir(long(os.path.join(meta, rel)))
                for v in voci:
                    dentro = os.path.join(rel, v.name)
                    if v.is_dir(follow_symlinks=False):
                        pila.append(dentro)
                    else:
                        futuri.append(pool.submit(uno, dentro))
            attesi = set(futuri)
            while attesi:
                fatti, attesi = cf.wait(attesi, timeout=0.5, return_when=cf.FIRST_EXCEPTION)
                if ferma.is_set():
                    annulla.value = 1
                for f in fatti:
                    f.result()
        except OSError:
            annulla.value = 1
            for f in futuri:
                f.cancel()
            raise
    for rel in sorted(cartelle, key=len, reverse=True):
        _times(os.path.join(meta, rel) if rel else meta, cartelle[rel])
    return permessi


def is_link(v: os.DirEntry) -> bool:
    return bool(getattr(v.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)


def erase(cartella: Path) -> List[str]:
    """Deletes a folder with everything in it; each name is opened first and deleted only if it is still inside. What stays is listed."""
    rimasti: List[str] = []
    flag = wintypes.DWORD(0x1 | 0x2 | 0x10)  # delete, at once, read-only files too

    def via(percorso: str) -> None:
        try:
            with Opened(percorso, _DELETE | _READ_ATTRIBUTES, _SHARE_ALL) as f:
                if not K.SetFileInformationByHandle(f.handle, 21, ctypes.byref(flag), 4):  # FileDispositionInfoEx
                    raise ctypes.WinError(ctypes.get_last_error())
        except FileNotFoundError:
            pass
        except OSError:
            rimasti.append(percorso)

    def svuota(percorso: str) -> None:
        try:
            voci = [(v.path[4:], v.is_dir(follow_symlinks=False) and not is_link(v)) for v in os.scandir(long(percorso))]
        except OSError:
            voci = []
        for figlio, dentro in voci:
            (svuota if dentro else via)(figlio)
        via(percorso)
    svuota(_place(cartella))
    return rimasti

