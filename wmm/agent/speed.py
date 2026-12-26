"""The speed of this PC, measured (2.20): processor, memory, disk and how long a program takes to start, in about twelve
seconds. 1000 points is a good mid-range PC. The results stay in `dati\\speed.json`, so a measure before Boost and one
after say what really changed. Work done in C (zlib, memmove, unbuffered disk access), so Python does not slow it."""
from __future__ import annotations

import ctypes
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
import zlib
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

KEEP = 60
# 1000 points each: about a desktop with six fast cores and an NVMe disk (set from a Ryzen 7 5800X, which gets 1050-1200).
BUSY = 35
REFERENCE = {"cpu_one": 42.0, "cpu_all": 340.0, "memory": 15.0, "disk_read": 2500.0, "disk_write": 2000.0, "disk_small": 48.0, "start_ms": 28.0}
WEIGHT = {"cpu_one": 3, "cpu_all": 2, "memory": 1, "disk_read": 1, "disk_write": 1, "disk_small": 3, "start_ms": 2}
LOWER_IS_BETTER = {"start_ms"}
_LOCK = threading.Lock()


class SpeedError(RuntimeError):
    status = 409


def _block() -> bytes:
    """One megabyte that compresses like real data: words, always the same."""
    caso = random.Random(7)
    parole = [bytes(caso.choice(b"abcdefghijklmnopqrstuvwxyz ") for _ in range(caso.randint(3, 9))) for _ in range(4000)]
    dati = b"".join(caso.choice(parole) for _ in range(190_000))
    return dati[:1 << 20]


def cpu(secondi: float = 1.5, thread: int = 1, blocco: Optional[bytes] = None) -> float:
    """Megabytes compressed per second (zlib frees the interpreter, so the threads really run together)."""
    dati, fatti = blocco or _block(), [0] * thread
    fine = time.perf_counter() + secondi

    def lavora(i: int) -> None:
        while time.perf_counter() < fine:
            zlib.compress(dati, 6)
            fatti[i] += 1
    inizio = time.perf_counter()
    fili = [threading.Thread(target=lavora, args=(i,)) for i in range(thread)]
    for f in fili:
        f.start()
    for f in fili:
        f.join()
    return sum(fatti) * len(dati) / 1e6 / (time.perf_counter() - inizio)


def memory(secondi: float = 1.0) -> float:
    """Gigabytes per second copied between two areas larger than any cache."""
    n = 128 << 20
    a, b = ctypes.create_string_buffer(n), ctypes.create_string_buffer(n)
    ctypes.memset(a, 7, n)
    ctypes.memset(b, 1, n)
    inizio, fatti = time.perf_counter(), 0
    while time.perf_counter() - inizio < secondi:
        ctypes.memmove(b, a, n)
        fatti += 1
    return fatti * n / 1e9 / (time.perf_counter() - inizio)


def disk(cartella: Path, mb: int = 256, secondi: float = 1.5) -> Dict[str, float]:
    """Large and small transfers on one temporary file, past the Windows cache (deleted at the end, also on error)."""
    if shutil.disk_usage(cartella).free < (mb + 1024) << 20:
        raise SpeedError("There is too little free space to measure the disk: free at least 2 GB.")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype, k32.CreateFileW.argtypes = wintypes.HANDLE, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.VirtualAlloc.restype, k32.VirtualAlloc.argtypes = wintypes.LPVOID, [wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    k32.VirtualFree.argtypes = [wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD]
    for f in (k32.ReadFile, k32.WriteFile):
        f.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    k32.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_int64, wintypes.LPVOID, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    pezzo, piccolo, fatti = 4 << 20, 4096, wintypes.DWORD()
    memoria = k32.VirtualAlloc(None, pezzo, 0x3000, 0x04)  # unbuffered access needs aligned memory
    if not memoria:
        raise OSError("no memory for the disk test")
    ctypes.memmove(memoria, os.urandom(1 << 20) * 4, pezzo)  # data that a disk cannot compress
    file = Path(tempfile.mkdtemp(prefix="wmm-speed-", dir=cartella)) / "test.bin"
    # No cache, write through, delete when closed.
    maniglia = k32.CreateFileW(str(file), 0xC0000000, 0, None, 1, 0x20000000 | 0x80000000 | 0x04000000, None)
    if maniglia in (None, ctypes.c_void_p(-1).value):
        k32.VirtualFree(memoria, 0, 0x8000)
        file.parent.rmdir()
        raise OSError(f"the disk test could not start (error {ctypes.get_last_error()})")

    def passa(funzione, byte: int) -> None:
        if not funzione(maniglia, memoria, byte, ctypes.byref(fatti), None) or fatti.value != byte:
            raise OSError(f"the disk test stopped (error {ctypes.get_last_error()})")
    try:
        esito = {}
        for nome, funzione in (("disk_write", k32.WriteFile), ("disk_read", k32.ReadFile)):
            k32.SetFilePointerEx(maniglia, 0, None, 0)
            inizio = time.perf_counter()
            for _ in range(mb // 4):
                passa(funzione, pezzo)
            esito[nome] = mb * 1.048576 / (time.perf_counter() - inizio)
        caso, letti, blocchi = random.Random(11), 0, (mb << 20) // piccolo
        inizio = time.perf_counter()
        while time.perf_counter() - inizio < secondi:
            k32.SetFilePointerEx(maniglia, caso.randrange(blocchi) * piccolo, None, 0)
            passa(k32.ReadFile, piccolo)
            letti += 1
        esito["disk_small"] = letti * piccolo / 1e6 / (time.perf_counter() - inizio)
        return esito
    finally:
        k32.CloseHandle(maniglia)
        k32.VirtualFree(memoria, 0, 0x8000)
        try:
            file.parent.rmdir()
        except OSError:
            pass


def start_time(volte: int = 9) -> float:
    """Milliseconds to start and end a small Windows program (the middle one of nine: an antivirus shows here)."""
    programma = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "where.exe")
    tempi = []
    for _ in range(volte):
        inizio = time.perf_counter()
        subprocess.run([programma, "/?"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tempi.append(1000 * (time.perf_counter() - inizio))
    return sorted(tempi)[len(tempi) // 2]


def busy(secondi: float = 0.7) -> int:
    """How much of the processor other programs are using, in percent: above BUSY a measure says little."""
    def tempi() -> Tuple[int, int]:
        fermo, nucleo, utente = (ctypes.c_uint64() for _ in range(3))
        if not ctypes.WinDLL("kernel32").GetSystemTimes(ctypes.byref(fermo), ctypes.byref(nucleo), ctypes.byref(utente)):
            return 0, 0
        return fermo.value, nucleo.value + utente.value  # the kernel time includes the idle time
    f0, t0 = tempi()
    time.sleep(secondi)
    f1, t1 = tempi()
    return max(0, min(100, round(100 * (1 - (f1 - f0) / (t1 - t0))))) if t1 > t0 else 0


def points(valori: Dict[str, float]) -> Dict[str, int]:
    fuori = {}
    for k, v in valori.items():
        if v and v > 0:
            fuori[k] = round(1000 * (REFERENCE[k] / v if k in LOWER_IS_BETTER else v / REFERENCE[k]))
    return fuori


def score(punti: Dict[str, int]) -> int:
    """Geometric mean: one very fast part does not hide a slow one."""
    if not punti:
        return 0
    peso = sum(WEIGHT[k] for k in punti)
    return round(math.exp(sum(WEIGHT[k] * math.log(max(1, p)) for k, p in punti.items()) / peso))


def history(data_dir: Path) -> List[dict]:
    try:
        d = json.loads((Path(data_dir) / "speed.json").read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def measure(data_dir: Path, label: str = "", parti: Optional[Dict[str, Callable[[], dict]]] = None) -> dict:
    """One measure at a time; what cannot be read is left out and said."""
    if not _LOCK.acquire(blocking=False):
        raise SpeedError("A measure is already running.")
    try:
        blocco, n = _block(), os.cpu_count() or 1
        lavori = parti or {"cpu_one": lambda: {"cpu_one": cpu(1.5, 1, blocco)}, "cpu_all": lambda: {"cpu_all": cpu(1.5, n, blocco)}, "memory": lambda: {"memory": memory()},
                           "disk": lambda: disk(Path(data_dir)), "start_ms": lambda: {"start_ms": start_time()}}
        occupato = busy()
        valori, errori = {}, []
        for nome, lavoro in lavori.items():
            try:
                valori.update(lavoro())
            except (OSError, SpeedError, subprocess.SubprocessError, MemoryError) as e:
                errori.append(f"{nome}: {e}")
        if not valori:
            raise SpeedError("Nothing could be measured: " + "; ".join(errori))
        punti = points(valori)
        voce = {"t": datetime.now().isoformat(timespec="seconds"), "label": label[:40], "score": score(punti), "points": punti, "busy": occupato,
                "values": {k: round(v, 1) for k, v in valori.items()}, "errors": errori}
        tutte = (history(data_dir) + [voce])[-KEEP:]
        file = Path(data_dir) / "speed.json"
        nuovo = file.with_suffix(".tmp")
        nuovo.write_text(json.dumps(tutte), encoding="utf-8")
        os.replace(nuovo, file)
        return voce
    finally:
        _LOCK.release()


def compare(prima: dict, dopo: dict) -> dict:
    """Difference in percent; under 3 % it is noise, and it is said."""
    def diff(a, b):
        return round(100 * (b - a) / a, 1) if a else 0.0
    totale = diff(prima["score"], dopo["score"])
    voci = {k: diff(prima["points"][k], dopo["points"][k]) for k in dopo["points"] if k in prima["points"]}
    return {"total": totale, "parts": voci, "same": abs(totale) < 3, "busy": max(prima.get("busy", 0), dopo.get("busy", 0)) > BUSY}
