"""Suspicious programs put where they cannot start (2.22), and back if it was a mistake.

The file is written scrambled in a folder that only administrators can open, then the original is deleted: while it is read
nobody can change it, and only the same file that was read is deleted. What started it (a value of the registry, a task, a
service) stays: without the file it does nothing, and with the file back everything works as before."""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import json
import msvcrt
import os
import re
import secrets
import sys
import threading
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Callable, Dict, Iterator, List, Optional, Tuple

from . import acl, treecopy, undo

MAX_BYTES = 500 << 20
_LOCK = threading.RLock()
_IDENT = re.compile(r"[0-9a-f]{12}")
MOVED = "The folder of this program is now a link to another place: it was not put back."


class QuarantineError(ValueError):
    status = 409


def folder(dati: Path) -> Path:
    return Path(dati) / "quarantine"


def _index(cartella: Path) -> List[dict]:
    try:
        voci = json.loads((cartella / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [v for v in voci if isinstance(v, dict) and _IDENT.fullmatch(str(v.get("id"))) and isinstance(v.get("path"), str)] if isinstance(voci, list) else []


def _save(cartella: Path, voci: List[dict]) -> None:
    prova = cartella / "index.tmp"
    prova.write_text(json.dumps(voci, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(prova, cartella / "index.json")


def entries(dati: Path) -> List[dict]:
    """What is inside, the last one first; never the key that puts the file together again."""
    return [{k: v.get(k) for k in ("id", "path", "name", "sha256", "bytes", "date", "why")} for v in reversed(_index(folder(dati)))]


def _scramble(dati: bytes, chiave: bytes) -> bytes:
    """Not a secret, the key is beside it: it only keeps Windows and the antivirus from taking the copy for a program."""
    n = len(dati)
    lunga = (chiave * (n // len(chiave) + 1))[:n]
    return (int.from_bytes(dati, "big") ^ int.from_bytes(lunga, "big")).to_bytes(n, "big") if n else b""


def _stream(origine, uscita, chiave: bytes) -> tuple:
    impronta_prima, impronta_dopo, peso = hashlib.sha256(), hashlib.sha256(), 0
    while True:
        pezzo = origine.read(1 << 20)
        if not pezzo:
            return impronta_prima.hexdigest(), impronta_dopo.hexdigest(), peso
        altro = _scramble(pezzo, chiave)
        impronta_prima.update(pezzo)
        impronta_dopo.update(altro)
        uscita.write(altro)
        peso += len(pezzo)


def check(percorso: str) -> str:
    """The real path of a program that may be taken away; refused when the PC or this console needs it."""
    p = str(percorso or "")
    if not re.fullmatch(r"[A-Za-z]:\\[^<>\"|?*\x00-\x1f]{1,400}", p) or ".." in p.split("\\"):
        raise QuarantineError("Choose a program from the list of the last check.")
    if not os.path.isfile(p):
        raise QuarantineError("This program is no longer there.")
    vero = os.path.normcase(os.path.realpath(p))
    finestre = os.path.normcase(os.path.realpath(os.environ.get("SystemRoot", r"C:\Windows")))
    if vero.startswith(finestre + os.sep) and not vero.startswith(finestre + os.sep + "temp" + os.sep):
        raise QuarantineError("This file is in the folder of Windows: taking it away can stop the PC. Run a scan with Microsoft Defender instead.")
    propri = {os.path.normcase(os.path.realpath(x)) for x in (sys.executable, getattr(sys, "_base_executable", "") or sys.executable)}
    if vero in propri or vero.startswith(os.path.normcase(str(Path(__file__).resolve().parents[2])) + os.sep):
        raise QuarantineError("This is the program that runs this console.")
    return os.path.realpath(p)


def running(percorso: str) -> List[int]:
    """The processes started from this file."""
    from .processes import image_path
    k = ctypes.WinDLL("psapi")
    pid, usati = (wintypes.DWORD * 4096)(), wintypes.DWORD()
    if not k.EnumProcesses(ctypes.byref(pid), ctypes.sizeof(pid), ctypes.byref(usati)):
        return []
    voluto, trovati = os.path.normcase(percorso), []
    for i in range(usati.value // ctypes.sizeof(wintypes.DWORD)):
        try:
            if pid[i] and os.path.normcase(image_path(pid[i])) == voluto:
                trovati.append(int(pid[i]))
        except OSError:
            continue
    return trovati


def _end(pid: int) -> None:
    from .processes import end_process
    end_process(pid, False)


def _delete(percorso: str, info) -> None:
    """Deletes the file that was read, not another one that took its name meanwhile."""
    with treecopy.Opened(percorso, 0x10000 | 0x80, 7) as f:
        if (f.info.volume, f.info.index_high, f.info.index_low) != (info.volume, info.index_high, info.index_low):
            raise QuarantineError("The file changed while it was being copied: check the programs again.")
        flag = wintypes.DWORD(0x1 | 0x2 | 0x10)
        if not treecopy.K.SetFileInformationByHandle(f.handle, 21, ctypes.byref(flag), 4):
            raise ctypes.WinError(ctypes.get_last_error())


@contextlib.contextmanager
def _new_file(percorso: Path) -> Iterator[Tuple[BinaryIO, int]]:
    """A new file nobody else can open until it is closed. If something goes wrong this file goes away, not the one that has its name by then."""
    m = treecopy.K.CreateFileW(acl.long(percorso), 0x40000000 | 0x40000 | 0x20000 | 0x10000, 0, None, 1, 0x80 | 0x00200000, None)  # write, permissions, delete; CREATE_NEW
    if m == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    with open(msvcrt.open_osfhandle(m, os.O_BINARY), "wb") as f:
        try:
            vero = ctypes.create_unicode_buffer(32768)
            if not treecopy.K.GetFinalPathNameByHandleW(m, vero, len(vero), 0) or os.path.normcase(vero.value) != os.path.normcase(acl.long(percorso)):
                raise QuarantineError(MOVED)  # a folder on the way is now a link: it would end up somewhere else, with the rights of the console
            yield f, m
        except BaseException:
            via = wintypes.BOOL(1)
            treecopy.K.SetFileInformationByHandle(m, 4, ctypes.byref(via), 4)  # FileDispositionInfo
            raise


def isolate(dati: Path, percorso: str, impronta: str, perche: str = "", trova: Callable[[str], List[int]] = running, chiudi: Callable[[int], None] = _end) -> dict:
    """Stops the program and puts its file in quarantine. `impronta` is the one of the check: another file is refused."""
    p = check(percorso)
    cartella = folder(dati)
    with _LOCK:
        if not cartella.exists():
            acl.new_folder(cartella)
        ident, chiave = secrets.token_hex(6), secrets.token_bytes(32)
        magazzino = cartella / f"{ident}.wmmq"
        diario = undo._journal()
        if diario is not None:
            diario.record_other("quarantine", {"path": p, "qid": ident, "folder": str(cartella)}, "in place")
        chiusi = []
        for pid in trova(p):
            try:
                chiudi(pid)
                chiusi.append(pid)
            except OSError:
                pass  # still running: the deletion below says so
        try:
            with treecopy.Opened(p, 0x20000 | 0x80 | 0x1, 1) as f:  # nobody can write, rename or delete it meanwhile
                if f.link or f.info.links > 1:
                    raise QuarantineError("This file has more than one name on the disk: it cannot be put in quarantine.")
                if (f.info.size_high << 32 | f.info.size_low) > MAX_BYTES:
                    raise QuarantineError("This file is too large for the quarantine.")
                permessi = acl.sddl_of(f.handle)
                with open(acl.long(p), "rb") as origine, open(magazzino, "xb") as uscita:
                    letta, _, peso = _stream(origine, uscita, chiave)
                info = f.info
            if letta != str(impronta or "").lower():
                raise QuarantineError("The file is not the one of the last check: check the programs again.")
            voci = _index(cartella)
            voci.append({"id": ident, "path": p, "name": os.path.basename(p), "sha256": letta, "bytes": peso, "access": permessi, "key": chiave.hex(),
                         "date": datetime.now().isoformat(timespec="seconds"), "why": str(perche)[:300]})
            _save(cartella, voci)
            try:
                _delete(p, info)
            except (OSError, QuarantineError):
                _save(cartella, [v for v in voci if v["id"] != ident])
                raise
        except (OSError, QuarantineError) as e:
            magazzino.unlink(missing_ok=True)
            if isinstance(e, PermissionError):
                raise QuarantineError("Windows does not let this file go: it is still in use, or it needs the console as administrator.") from None
            raise
    return {"id": ident, "name": os.path.basename(p), "stopped": len(chiusi)}


def restore(dati: Path, ident: str) -> dict:
    """Puts the file back in its place with its own permissions. Never over another file."""
    return _restore(folder(dati), ident)


def _restore(cartella: Path, ident: str) -> dict:
    with _LOCK:
        voci = _index(cartella)
        voce = next((v for v in voci if v["id"] == ident), None)
        if voce is None:
            raise QuarantineError("This program is no longer in the quarantine.")
        meta = Path(voce["path"])
        if not meta.parent.is_dir():
            raise QuarantineError(f"The folder {meta.parent} is no longer there.")
        if os.path.normcase(os.path.realpath(meta.parent)) != os.path.normcase(str(meta.parent)):  # it was written without links when it was put here
            raise QuarantineError(MOVED)
        with acl.held(meta.parent):
            if os.path.lexists(meta):
                raise QuarantineError(f"Another file is now in its place: {meta}")
            with open(cartella / f"{ident}.wmmq", "rb") as origine, _new_file(meta) as (uscita, maniglia):
                _, letta, _ = _stream(origine, uscita, bytes.fromhex(voce["key"]))
                if letta != voce["sha256"]:
                    raise QuarantineError("The copy in the quarantine is damaged.")
                uscita.flush()
                acl.set_list_of(maniglia, voce["access"])
        _save(cartella, [v for v in voci if v["id"] != ident])
        (cartella / f"{ident}.wmmq").unlink(missing_ok=True)
        return {"name": voce["name"], "path": voce["path"]}


def erase(dati: Path, ident: str) -> dict:
    """Deletes it for good."""
    cartella = folder(dati)
    with _LOCK:
        voci = _index(cartella)
        voce = next((v for v in voci if v["id"] == ident), None)
        if voce is None:
            raise QuarantineError("This program is no longer in the quarantine.")
        (cartella / f"{ident}.wmmq").unlink(missing_ok=True)
        _save(cartella, [v for v in voci if v["id"] != ident])
        return {"name": voce["name"]}


def _undo_folder(voce: Dict) -> Optional[Path]:
    c = Path(str(voce.get("folder") or ""))
    return c if c.name == "quarantine" and (c / "index.json").is_file() else None


def _undo_read(voce: Dict) -> str:
    c = _undo_folder(voce)
    return "in quarantine" if c and any(v["id"] == voce.get("qid") for v in _index(c)) else "in place"


def _undo_restore(voce: Dict) -> None:
    c = _undo_folder(voce)
    if c is None:
        raise OSError("This program is no longer in the quarantine.")
    try:
        _restore(c, str(voce.get("qid")))
    except QuarantineError as e:
        raise OSError(str(e)) from None


undo.OTHER_READERS["quarantine"] = _undo_read
undo.OTHER_RESTORERS["quarantine"] = _undo_restore
