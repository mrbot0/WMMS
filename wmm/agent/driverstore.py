"""Copy of the drivers of this PC, and putting them back (2.22): before Windows is installed again, or when a new driver is worse.

pnputil of Windows copies the drivers that did not come with Windows, each in its own folder with its signature. Putting one
back goes through pnputil too, so Windows checks the signature again: a driver changed meanwhile, on a USB drive for
example, is refused."""
from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import acl, treecopy

FOLDER = "WMM drivers"
NOTE = "wmm-drivers.json"
CLASSES = {"display": "Graphics", "net": "Network", "media": "Audio", "bluetooth": "Bluetooth", "hidclass": "Mouse, keyboard and controllers", "keyboard": "Keyboard", "mouse": "Mouse",
           "printer": "Printers", "usb": "USB", "system": "Motherboard", "scsiadapter": "Disks", "hdc": "Disks", "firmware": "Firmware", "camera": "Webcam", "image": "Webcam and scanner",
           "monitor": "Monitor", "ports": "Ports", "softwarecomponent": "Software", "extension": "Additions"}


class DriversError(RuntimeError):
    status = 409


def _pnputil(argomenti: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "pnputil.exe"), *argomenti], capture_output=True, text=True, encoding="oem", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


Run = Callable[[List[str]], subprocess.CompletedProcess]


def parse_inf(dati: bytes) -> dict:
    """Maker, kind, version and date that a driver declares; the texts between % are looked up at the end of the file."""
    testo = dati.decode("utf-16", "replace") if dati[:2] in (b"\xff\xfe", b"\xfe\xff") else dati.decode("utf-8-sig", "replace")
    sezioni: Dict[str, Dict[str, str]] = {}
    ora: Dict[str, str] = {}
    for riga in testo.splitlines():
        riga = riga.strip()
        m = re.match(r"\[([^\]]+)\]", riga)
        if m:
            ora = sezioni.setdefault(m[1].strip().lower(), {})
        elif "=" in riga and not riga.startswith(";"):
            chiave, valore = riga.split("=", 1)
            ora.setdefault(chiave.strip().strip('"').lower(), re.sub(r'\s*;[^"]*$', "", valore).strip().strip('"'))
    v, frasi = sezioni.get("version", {}), sezioni.get("strings", {})

    def testo_di(x: str) -> str:
        return re.sub(r"%([^%]+)%", lambda m: frasi.get(m[1].lower(), m[1]), x).strip()[:120]
    data, _, versione = v.get("driverver", "").partition(",")
    m = re.match(r"\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})", data)
    classe = testo_di(v.get("class", ""))
    return {"maker": testo_di(v.get("provider", "")), "class": classe, "kind": CLASSES.get(classe.lower(), classe), "version": versione.strip()[:40],
            "date": f"{m[3]}-{int(m[1]):02}-{int(m[2]):02}" if m else ""}


def _drives() -> List[Path]:
    """The disks and USB drives of this PC, the one of Windows excluded."""
    k = ctypes.WinDLL("kernel32")
    maschera, fuori = k.GetLogicalDrives(), []
    for i in range(26):
        lettera = chr(65 + i)
        if maschera >> i & 1 and k.GetDriveTypeW(ctypes.c_wchar_p(f"{lettera}:\\")) in (2, 3) and lettera != os.environ.get("SystemDrive", "C:")[0].upper():
            fuori.append(Path(f"{lettera}:\\"))
    return fuori


def places(dati: Path, dischi: Callable[[], List[Path]] = _drives) -> List[dict]:
    """Where a copy can go: with the data of the console, or on another disk, which survives a new installation of Windows."""
    fuori = [{"id": "here", "path": str(Path(dati) / "drivers"), "free": shutil.disk_usage(dati).free}]
    for d in dischi():
        try:
            fuori.append({"id": d.drive[0], "path": str(d / FOLDER), "free": shutil.disk_usage(d).free})
        except OSError:
            continue  # a card reader without a card
    return fuori


def _drivers_in(cartella: Path) -> List[dict]:
    fuori = []
    for inf in sorted(cartella.glob("*/*.inf")):
        try:
            fuori.append(dict(parse_inf(inf.read_bytes()[:2 << 20]), id=f"{inf.parent.name}/{inf.name}", name=inf.name))
        except OSError:
            continue
    return fuori


def backups(dati: Path, dischi: Callable[[], List[Path]] = _drives) -> List[dict]:
    """The copies found here and on the other disks, the last one first."""
    fuori = []
    for posto in places(dati, dischi):
        radice = Path(posto["path"])
        try:
            cartelle = [c for c in radice.iterdir() if c.is_dir() and (c / NOTE).is_file()]
        except OSError:
            continue
        for c in cartelle:
            try:
                nota = json.loads((c / NOTE).read_text(encoding="utf-8"))
                fuori.append({"id": f"{posto['id']}/{c.name}", "path": str(c), "date": str(nota.get("date") or ""), "pc": str(nota.get("pc") or "")[:80], "bytes": int(nota.get("bytes") or 0),
                              "drivers": [{k: str(d.get(k) or "")[:120] for k in ("id", "name", "maker", "kind", "version", "date")} for d in nota.get("drivers") or [] if isinstance(d, dict)][:1000]})
            except (OSError, ValueError, TypeError, AttributeError):
                continue
    return sorted(fuori, key=lambda b: b["date"], reverse=True)


def _place(dati: Path, posto: str, dischi: Callable[[], List[Path]]) -> Path:
    trovato = next((p for p in places(dati, dischi) if p["id"] == posto), None)
    if trovato is None:
        raise DriversError("This disk is no longer connected.")
    return Path(trovato["path"])


def _backup(dati: Path, ident: str, dischi: Callable[[], List[Path]]) -> Path:
    posto, _, nome = str(ident or "").partition("/")
    if not re.fullmatch(r"[\w .\-]{1,100}", nome) or nome.strip(". ") != nome:
        raise DriversError("This copy is no longer there.")
    c = _place(dati, posto, dischi) / nome
    if not (c / NOTE).is_file() or c.resolve() != Path(os.path.realpath(c.parent)) / nome:
        raise DriversError("This copy is no longer there.")
    return c


def export(dati: Path, posto: str = "here", run: Run = _pnputil, dischi: Callable[[], List[Path]] = _drives) -> dict:
    """Copies every driver that did not come with Windows. A minute or two."""
    radice = _place(dati, posto, dischi)
    radice.mkdir(parents=True, exist_ok=True)
    pc = re.sub(r"[^\w\-]", "", platform.node())[:40] or "PC"
    cartella = radice / f"{pc} {datetime.now().strftime('%Y-%m-%d %H.%M.%S')}"
    acl.new_folder(cartella) if posto == "here" else cartella.mkdir()  # exFAT has no permissions
    try:
        r = run(["/export-driver", "*", str(cartella)])
        trovati = _drivers_in(cartella)
        if not trovati:
            raise DriversError((r.stdout or r.stderr or "").strip()[-300:] or "Windows copied no driver.")
        peso = sum(f.stat().st_size for f in cartella.rglob("*") if f.is_file())
        (cartella / NOTE).write_text(json.dumps({"format": "wmm-drivers/1", "date": datetime.now().isoformat(timespec="seconds"), "pc": platform.node(), "windows": platform.version(), "bytes": peso,
                                                 "drivers": trovati}, ensure_ascii=False, indent=1), encoding="utf-8")
    except (OSError, DriversError, subprocess.SubprocessError):
        treecopy.erase(cartella)
        raise
    return {"path": str(cartella), "drivers": len(trovati), "bytes": peso}


def restore(dati: Path, ident: str, scelti: Optional[List[str]] = None, run: Run = _pnputil, dischi: Callable[[], List[Path]] = _drives) -> dict:
    """Puts back all the drivers of a copy, or some. Windows uses each one only for the devices it is for."""
    c = _backup(dati, ident, dischi)
    presenti = [d["id"] for d in _drivers_in(c)]
    voluti = presenti if scelti is None else [d for d in presenti if d in scelti]
    if not voluti:
        raise DriversError("Choose at least one driver of this copy.")
    fatti, errori, riavvio = 0, [], False
    for d in voluti:
        r = run(["/add-driver", str(c / d.replace("/", os.sep)), "/install"])
        codice = r.returncode & 0xFFFFFFFF
        if codice in (0, 3010, 259, 1641):  # done, restart, already the best one, restarting
            fatti, riavvio = fatti + 1, riavvio or codice in (3010, 1641)
        else:
            errori.append(f"{d.split('/')[-1]}: {next((x.strip() for x in reversed((r.stdout or '').splitlines()) if x.strip()), '') or hex(codice)}"[:300])
    if not fatti:
        raise DriversError("Windows accepted none of these drivers. " + errori[0])
    return {"done": fatti, "errors": errori[:20], "restart": riavvio}


def erase(dati: Path, ident: str, dischi: Callable[[], List[Path]] = _drives) -> dict:
    c = _backup(dati, ident, dischi)
    rimasti = treecopy.erase(c)
    if rimasti:
        raise DriversError(f"{len(rimasti)} file(s) of the copy could not be deleted.")
    return {"path": str(c)}
