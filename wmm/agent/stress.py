"""Stress test (2.20): full load on the processor and, on request, the memory, watching the temperatures.

It stops by itself: at the end of the time, when the temperature reaches the limit, at the first wrong calculation, or
when the page that started it is closed. Every result is compared with the known one, so an unstable overclock shows
as an error and not as a crash. When no temperature can be read it lasts three minutes at most."""
from __future__ import annotations

import ctypes
import os
import threading
import time
import zlib
from typing import Callable, Dict, List, Optional

MAX_MINUTES, BLIND_MINUTES = 30, 3
LIMIT = (70, 100)
TOO_SHORT = 40  # seconds: before that a test says nothing
PAGE_GONE = 45  # seconds without a request from the page
LOW_CLOCK = 0.80


class StressError(ValueError):
    status = 409


def hottest(sensori: dict) -> Dict[str, Optional[float]]:
    """The processor temperature (or the one of the board when that is all there is) and the one of the graphics card."""
    gruppi: Dict[str, List[float]] = {}
    for t in sensori.get("temperatures") or []:
        if t.get("celsius") is not None and 0 < t["celsius"] < 130:
            gruppi.setdefault(str(t.get("group")), []).append(float(t["celsius"]))
    cpu = gruppi.get("Processor") or gruppi.get("Motherboard / ACPI")
    return {"cpu": max(cpu) if cpu else None, "exact": "Processor" in gruppi, "gpu": max(gruppi["Graphics"]) if gruppi.get("Graphics") else None}


def _low_priority() -> None:
    """The load gives way to everything else: temperatures are read in time and the PC still answers."""
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentThread.restype = ctypes.c_void_p
    k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
    k.SetThreadPriority(k.GetCurrentThread(), -2)


class Clock:
    """Speed of the processor in percent of its base clock, and its watts when Windows reports them."""

    def __init__(self):
        from .live import _Pdh
        self.pdh = _Pdh()
        self.perf = self.pdh.add(r"\Processor Information(_Total)\% Processor Performance")
        try:
            self.power = self.pdh.add(r"\Energy Meter(*)\Power")
        except OSError:
            self.power = None
        self.pdh.collect()

    def __call__(self) -> dict:
        from .recorder import package_watts
        self.pdh.collect()
        valore = self.pdh.value(self.perf)
        return {"clock": round(valore, 1) if valore else None, "watts": package_watts(self.pdh.array(self.power)) if self.power is not None else None}


class StressTest:
    def __init__(self, sensors: Callable[[], dict], clock_reader: Optional[Callable[[], dict]] = None, now: Callable[[], float] = time.monotonic, every: float = 4.0):
        self._sensors, self._clock, self.now, self.every = sensors, clock_reader, now, every
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.state: dict = {"active": False}
        self._seen = 0.0
        self._counters: List[int] = []

    # ---------- control ----------

    def start(self, minuti: int, limite: int, memoria: bool = False) -> dict:
        if isinstance(minuti, bool) or not isinstance(minuti, int) or not 1 <= minuti <= MAX_MINUTES:
            raise StressError(f"The test lasts from 1 to {MAX_MINUTES} minutes.")
        if isinstance(limite, bool) or not isinstance(limite, int) or not LIMIT[0] <= limite <= LIMIT[1]:
            raise StressError(f"The temperature limit is between {LIMIT[0]} and {LIMIT[1]} °C.")
        with self._lock:
            if self.state.get("active"):
                raise StressError("A stress test is already running.")
            self._stop = threading.Event()
            self.state = {"active": True, "started": time.time(), "minutes": minuti, "limit": limite, "memory": bool(memoria), "samples": [], "errors": 0,
                          "stopped_by": "", "blind": False, "loaded": False, "verdict": None}
            self._seen = self.now()
        threading.Thread(target=self._run, args=(minuti, limite, bool(memoria)), name="wmm-stress", daemon=True).start()
        return self.status()

    def stop(self, motivo: str = "you") -> dict:
        if self.state.get("active") and not self.state["stopped_by"]:
            self.state["stopped_by"] = motivo
        self._stop.set()
        return self.status()

    def status(self) -> dict:
        self._seen = self.now()
        return dict(self.state, samples=list(self.state.get("samples") or []))

    # ---------- the load ----------

    def _load(self, dati: bytes, atteso: int) -> None:
        _low_priority()
        while not self._stop.is_set():
            if zlib.crc32(zlib.compress(dati, 6)) != atteso:
                self.state["errors"] += 1
                self.stop("errors")
            self._counters.append(1)

    def _load_memory(self, byte: int) -> None:
        """Half of the free memory, written with changing patterns and read back."""
        _low_priority()
        blocco = 32 << 20
        try:
            aree = [ctypes.create_string_buffer(blocco) for _ in range(max(1, byte // blocco))]
        except MemoryError:
            return
        modello, giro = ctypes.create_string_buffer(blocco), 0
        confronta = ctypes.cdll.msvcrt.memcmp
        confronta.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        while not self._stop.is_set():
            ctypes.memset(modello, (0x55, 0xAA, 0x00, 0xFF)[giro % 4], blocco)
            for passo in ("write", "read"):
                for area in aree:
                    if self._stop.is_set():
                        return
                    if passo == "write":
                        ctypes.memmove(area, modello, blocco)
                    elif confronta(area, modello, blocco) != 0:
                        self.state["errors"] += 1
                        self.stop("errors")
            giro += 1

    def _run(self, minuti: int, limite: int, memoria: bool) -> None:
        from .speed import _block
        s = self.state
        fili: List[threading.Thread] = []
        try:
            dati = _block()
            atteso = zlib.crc32(zlib.compress(dati, 6))
            if self._clock is None:
                try:
                    self._clock = Clock()
                except OSError:
                    self._clock = lambda: {"clock": None, "watts": None}
            letto = hottest(self._sensors())
            if letto["cpu"] is None:
                s["blind"] = True
                minuti = min(minuti, BLIND_MINUTES)
                s["minutes"] = minuti
            elif letto["cpu"] >= limite:
                self.stop("heat")
            fili = [threading.Thread(target=self._load, args=(dati, atteso), name="wmm-stress-cpu", daemon=True) for _ in range(os.cpu_count() or 1)]
            if memoria:
                from .inventory import memory_status
                fili.append(threading.Thread(target=self._load_memory, args=(int(memory_status()["free_gb"] * 1024 ** 3 / 2),), name="wmm-stress-memory", daemon=True))
            for f in fili:
                f.start()
            s["loaded"], inizio, muti = True, self.now(), 0
            while not self._stop.is_set():
                passati = self.now() - inizio
                if passati >= minuti * 60:
                    self.stop("time")
                    break
                if self.now() - self._seen > PAGE_GONE:
                    self.stop("page")
                    break
                if not s["blind"]:
                    letto = hottest(self._sensors())
                    muti = muti + 1 if letto["cpu"] is None else 0
                    if muti == 3:  # never at full load without knowing how hot it is
                        self.stop("sensors")
                        break
                s["samples"].append(dict(self._clock(), s=round(passati), cpu=letto["cpu"], gpu=letto["gpu"]))
                if letto["cpu"] is not None and letto["cpu"] >= limite:
                    self.stop("heat")
                    break
                self._stop.wait(self.every)
        except Exception as errore:  # noqa: BLE001 - never leave the PC under load
            s["stopped_by"], s["error"] = "error", str(errore)[:200]
        finally:
            self._stop.set()
            for f in fili:
                f.join(10)
            self._counters = []
            s["verdict"] = verdict(s)
            s["active"] = False


def verdict(s: dict) -> dict:
    """What the test says about this PC, in one sentence."""
    campioni = s.get("samples") or []
    caldi = [c["cpu"] for c in campioni if c.get("cpu") is not None]
    orologi = [c["clock"] for c in campioni if c.get("clock")]
    massimo = max(caldi) if caldi else None
    durata = campioni[-1]["s"] if campioni else 0
    # Slower at the end than at the start by a fifth: the processor protects itself from the heat.
    lento = len(orologi) >= 6 and sum(orologi[-3:]) / 3 < LOW_CLOCK * max(sum(orologi[:3]) / 3, 1)
    if s.get("errors"):
        tono, testo = "error", "Wrong calculations: the processor or the memory is not stable. Remove any overclock, then test the memory."
    elif s.get("stopped_by") == "heat":
        tono, testo = "error", f"Stopped at {massimo:.0f} °C: the cooling is not enough. Clean the dust and check the fans and the thermal paste." if massimo else "Stopped: too hot."
    elif s.get("stopped_by") == "sensors":
        tono, testo = "warning", "Stopped: the temperature could no longer be read."
    elif s.get("stopped_by") in ("you", "page") and durata < TOO_SHORT:
        tono, testo = "warning", "Stopped too early to say anything."
    elif s.get("stopped_by") == "error":
        tono, testo = "warning", "The test stopped by itself: " + str(s.get("error") or "")
    elif lento:
        tono, testo = "warning", "Stable, but the processor slows down to protect itself from the heat: better cooling makes it faster."
    elif massimo is None:
        tono, testo = "ok", "Stable. No temperature could be read: LibreHardwareMonitor (Hardware page) shows them."
    elif massimo >= 85:
        tono, testo = "warning", f"Stable, but hot: {massimo:.0f} °C at most. Clean the dust and check the fans."
    else:
        tono, testo = "ok", f"Stable and cool: {massimo:.0f} °C at most."
    return {"tone": tono, "text": testo, "max": massimo, "seconds": durata, "throttled": lento, "watts": max((c["watts"] for c in campioni if c.get("watts")), default=None)}
