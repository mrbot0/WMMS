"""The slowdown recorder (2.20): "what happened at 15:32?".

While the console or its background agent runs, one light sample every ten seconds (Windows performance counters, no
PowerShell); one row per minute goes to `dati\\recorder.db`, with the worst moment of that minute and the programs that
were busiest then. Seven days are kept. Nothing leaves this PC: only names of programs and figures are written.
From the same rows come the slow moments, the answer for a given time and the electricity used."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

EVERY = 10          # seconds between two samples
KEEP_DAYS = 7
GAP = 150           # seconds without rows: the PC was off, asleep or the console closed
CPU_HIGH, DISK_HIGH, MEM_HIGH = 85, 90, 90
SCHEMA = """CREATE TABLE IF NOT EXISTS minutes (t INTEGER PRIMARY KEY, cpu REAL, cpu_max REAL, mem REAL, disk REAL, disk_max REAL, net REAL, watts REAL, n INTEGER, top TEXT);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)"""
# Part of Windows: said by what it does, not only by its file name.
KNOWN = {"msmpeng": "Microsoft Defender is checking files", "tiworker": "Windows is installing updates", "trustedinstaller": "Windows is installing updates",
         "searchindexer": "Windows Search is indexing files", "compattelrunner": "Windows collects compatibility data", "mscorsvw": "Windows is preparing .NET programs",
         "wuauclt": "Windows Update", "dism": "Windows is checking its own files", "sfc": "Windows is checking its own files", "onedrive": "OneDrive is syncing files",
         "robocopy": "a copy of files", "system": "Windows and its drivers", "memory compression": "Windows compresses memory: it is short of it"}


class RecorderError(ValueError):
    status = 400


class Reader:
    """One sample from the counters: totals, watts of the processor when the PC reports them, busiest programs."""

    def __init__(self):
        from .inventory import memory_status
        from .live import _Pdh
        self._memory, self.cpus = memory_status, os.cpu_count() or 1
        self.pdh = _Pdh()
        self.cpu = self._add(r"\Processor Information(_Total)\% Processor Utility") or self._add(r"\Processor(_Total)\% Processor Time")
        self.idle = self._add(r"\PhysicalDisk(_Total)\% Idle Time")
        self.net = self._add(r"\Network Interface(*)\Bytes Total/sec")
        self.power = self._add(r"\Energy Meter(*)\Power")
        self.p_cpu, self.p_io, self.p_mem = (self._add(rf"\Process(*)\{n}") for n in ("% Processor Time", "IO Data Bytes/sec", "Working Set - Private"))
        self.pdh.collect()  # rates need two readings
        time.sleep(0.25)

    def _add(self, percorso: str):
        try:
            return self.pdh.add(percorso)
        except OSError:
            return None

    def _value(self, contatore) -> Optional[float]:
        return self.pdh.value(contatore) if contatore is not None else None

    def _array(self, contatore) -> Dict[str, float]:
        return self.pdh.array(contatore) if contatore is not None else {}

    def __call__(self) -> dict:
        self.pdh.collect()
        fermo = self._value(self.idle)
        watt = package_watts(self._array(self.power))
        return {"cpu": min(100.0, self._value(self.cpu) or 0.0), "mem": float(self._memory()["load_pct"]),
                "disk": max(0.0, min(100.0, 100.0 - fermo)) if fermo is not None else 0.0, "net": sum(self._array(self.net).values()), "watts": watt,
                "top": busiest(self._array(self.p_cpu), self._array(self.p_io), self._array(self.p_mem), self.cpus)}


def package_watts(contatori: Dict[str, float]) -> Optional[float]:
    """The processor package (RAPL, in milliwatts); None when this PC does not report it."""
    pacchetti = [v for k, v in contatori.items() if k.upper().endswith("_PKG")]
    return round(sum(pacchetti) / 1000, 1) if pacchetti and sum(pacchetti) > 0 else None


def busiest(cpu: Dict[str, float], io: Dict[str, float], mem: Dict[str, float], cpus: int, n: int = 3) -> dict:
    """The three programs that use most processor, disk and memory, copies of the same program together."""
    def somma(valori: Dict[str, float]) -> List:
        totali: Dict[str, float] = {}
        for nome, v in valori.items():
            base = nome.split("#")[0]
            if base not in ("_Total", "Idle"):
                totali[base] = totali.get(base, 0.0) + max(0.0, v)
        return sorted(totali.items(), key=lambda x: -x[1])[:n]
    return {"cpu": [[k, round(v / max(1, cpus), 1)] for k, v in somma(cpu) if v / max(1, cpus) >= 1],
            "io": [[k, int(v)] for k, v in somma(io) if v >= 100_000], "mem": [[k, int(v / 1048576)] for k, v in somma(mem)]}


class Recorder:
    def __init__(self, data_dir: Path, reader: Optional[Callable[[], dict]] = None, clock: Callable[[], float] = time.time):
        self.path = Path(data_dir) / "recorder.db"
        self._reader, self.clock = reader, clock
        self._buffer: List[dict] = []
        self._minute = 0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.error = ""

    # ---------- storage ----------

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.executescript(SCHEMA)
        return db

    def _meta(self, chiave: str, valore: Optional[str] = None) -> Optional[str]:
        db = self._db()
        try:
            with db:
                if valore is not None:
                    db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (chiave, valore))
                    return valore
                riga = db.execute("SELECT v FROM meta WHERE k = ?", (chiave,)).fetchone()
                return riga[0] if riga else None
        finally:
            db.close()

    def enabled(self) -> bool:
        return self._meta("enabled") != "0"

    def set_enabled(self, acceso: bool) -> None:
        self._meta("enabled", "1" if acceso else "0")
        if acceso:
            self.start()
        else:
            self._stop.set()

    def price(self) -> float:
        return float(self._meta("price") or 0.30)

    def set_price(self, valore) -> float:
        try:
            euro = round(float(str(valore).replace(",", ".")), 4)
        except ValueError:
            raise RecorderError("The price is a number, for example 0.30.") from None
        if not 0 < euro <= 5:
            raise RecorderError("The price is between 0 and 5 euro per kWh.")
        self._meta("price", str(euro))
        return euro

    def clear(self) -> int:
        db = self._db()
        try:
            with db:
                return db.execute("DELETE FROM minutes").rowcount
        finally:
            db.close()

    # ---------- recording ----------

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive() and not self._stop.is_set():
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), name="wmm-recorder", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def _run(self, fermo: threading.Event) -> None:
        guasti = 0
        while not fermo.wait(EVERY):
            try:
                if self._reader is None:
                    self._reader = Reader()
                self.add(self._reader())
                guasti, self.error = 0, ""
            except Exception as errore:  # noqa: BLE001 - counters can be missing or broken: say so, try again later
                guasti, self.error = guasti + 1, str(errore)[:200]
                if guasti >= 5:
                    self._reader = None
                    if fermo.wait(300):
                        return

    def add(self, campione: dict) -> None:
        """A sample: it closes the minute before when a new one starts."""
        minuto = int(self.clock() // 60) * 60
        if self._buffer and minuto != self._minute:
            self._write(self._minute, self._buffer)
            self._buffer = []
        self._minute = minuto
        self._buffer.append(campione)

    def _write(self, minuto: int, campioni: List[dict]) -> None:
        peggiore = max(campioni, key=lambda c: max(c["cpu"] / CPU_HIGH, c["disk"] / DISK_HIGH))
        media = lambda k: round(sum(c[k] for c in campioni) / len(campioni), 1)  # noqa: E731
        watt = [c["watts"] for c in campioni if c.get("watts") is not None]
        db = self._db()
        try:
            with db:
                db.execute("INSERT OR REPLACE INTO minutes VALUES (?,?,?,?,?,?,?,?,?,?)", (
                    minuto, media("cpu"), round(max(c["cpu"] for c in campioni), 1), media("mem"), media("disk"), round(max(c["disk"] for c in campioni), 1),
                    media("net"), round(sum(watt) / len(watt), 1) if watt else None, len(campioni), json.dumps(peggiore["top"], ensure_ascii=False)))
                if minuto % 3600 == 0:
                    db.execute("DELETE FROM minutes WHERE t < ?", (minuto - KEEP_DAYS * 86400,))
        finally:
            db.close()

    # ---------- reading ----------

    def rows(self, dal: float, al: float) -> List[dict]:
        db = self._db()
        try:
            righe = db.execute("SELECT t, cpu, cpu_max, mem, disk, disk_max, net, watts, top FROM minutes WHERE t >= ? AND t <= ? ORDER BY t", (int(dal), int(al))).fetchall()
        finally:
            db.close()
        return [dict(zip(("t", "cpu", "cpu_max", "mem", "disk", "disk_max", "net", "watts"), r[:8]), top=json.loads(r[8] or "{}")) for r in righe]

    def day(self, giorno: Optional[str] = None) -> dict:
        """The rows of a day (YYYY-MM-DD, local time) and its slow moments."""
        try:
            inizio = datetime.fromisoformat(giorno) if giorno else datetime.fromtimestamp(self.clock())
        except ValueError:
            raise RecorderError("The day is a date such as 2026-12-26.") from None
        inizio = inizio.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        righe = self.rows(inizio.timestamp(), (inizio + timedelta(days=1)).timestamp() - 1)
        db = self._db()
        try:
            primo = db.execute("SELECT MIN(t), COUNT(*) FROM minutes").fetchone()
        finally:
            db.close()
        return {"day": inizio.date().isoformat(), "enabled": self.enabled(), "running": self.running(), "error": self.error, "keep_days": KEEP_DAYS,
                "first": primo[0], "minutes": primo[1], "moments": moments(righe), "rows": [{k: r[k] for k in ("t", "cpu", "mem", "disk")} for r in righe]}

    def at(self, quando: str) -> dict:
        """What the PC was doing around a time ("2026-12-26T15:32")."""
        try:
            centro = datetime.fromisoformat(quando).timestamp()
        except (TypeError, ValueError):
            raise RecorderError("The time is such as 2026-12-26T15:32.") from None
        righe = self.rows(centro - 180, centro + 180)
        if not righe:
            return {"time": quando, "found": False, "text": "Nothing was recorded at that time: the PC was off or asleep, or the console was closed.", "rows": []}
        vicina = max(righe, key=lambda r: max(r["cpu_max"] / CPU_HIGH, r["disk_max"] / DISK_HIGH))
        causa = explain(vicina)
        return dict(causa, time=quando, found=True, rows=righe, at=vicina["t"])

    def energy(self, base_watts: Optional[float] = None, gpu_watts: float = 0.0) -> dict:
        """Electricity from what was recorded: an estimate. The processor is measured when the PC reports its watts;
        board, memory, disks and fans are a fixed amount, the screen is not counted."""
        adesso = self.clock()
        righe = self.rows(adesso - KEEP_DAYS * 86400, adesso)
        if not righe:
            return {"hours": 0, "price": self.price(), "measured": False, "days": 0}
        base = 35.0 if base_watts is None else base_watts
        misurati = [r for r in righe if r["watts"] is not None]
        medio_cpu = sum(r["watts"] for r in misurati) / len(misurati) if misurati else sum(8 + 0.65 * r["cpu"] for r in righe) / len(righe)
        watt = (medio_cpu + base + gpu_watts) / 0.88  # the power supply loses about 12 %
        ore = len(righe) / 60
        giorni = max(1.0, (adesso - righe[0]["t"]) / 86400)
        al_giorno = watt * ore / giorni / 1000
        prezzo = self.price()
        return {"hours": round(ore, 1), "days": round(giorni, 1), "hours_day": round(ore / giorni, 1), "watts": round(watt), "cpu_watts": round(medio_cpu, 1), "measured": bool(misurati),
                "kwh_day": round(al_giorno, 2), "kwh_month": round(al_giorno * 30, 1), "cost_month": round(al_giorno * 30 * prezzo, 2),
                "cost_year": round(al_giorno * 365 * prezzo, 2), "price": prezzo, "idle_hours_day": round(sum(1 for r in righe if r["cpu"] < 5 and r["disk"] < 5) / 60 / giorni, 1)}


def explain(riga: dict) -> dict:
    """One minute in words: what was full, and which program did it."""
    top = riga.get("top") or {}
    cpu, disco, memoria = riga.get("cpu_max") or 0, riga.get("disk_max") or 0, riga.get("mem") or 0
    primo = lambda k: (top.get(k) or [[None, 0]])[0][0]  # noqa: E731
    if cpu >= CPU_HIGH and (cpu / CPU_HIGH >= disco / DISK_HIGH or not primo("io")):
        tipo, valore, chi = "cpu", cpu, primo("cpu")
    elif disco >= DISK_HIGH:
        tipo, valore, chi = "disk", disco, primo("io") or primo("cpu")
    elif memoria >= MEM_HIGH:
        tipo, valore, chi = "memory", memoria, primo("mem")
    else:
        return {"slow": False, "kind": "", "value": None, "program": "", "what": "", "text": "Nothing was slowing the PC down at that time."}
    nome = {"cpu": "The processor was full", "disk": "The disk was full of work", "memory": "The memory was almost full"}[tipo]
    noto = KNOWN.get(str(chi or "").lower(), "")
    return {"slow": True, "kind": tipo, "value": round(valore), "program": chi or "", "what": noto, "text": f"{nome} ({round(valore)}%)."}


def moments(righe: List[dict]) -> List[dict]:
    """Consecutive slow minutes become one moment: start, length, cause and the program that comes up most."""
    fuori: List[dict] = []
    aperto: List[dict] = []

    def chiudi() -> None:
        if not aperto:
            return
        peggiore = max(aperto, key=lambda r: max(r["cpu_max"] / CPU_HIGH, r["disk_max"] / DISK_HIGH, r["mem"] / MEM_HIGH))
        causa = explain(peggiore)
        nomi: Dict[str, int] = {}
        for r in aperto:
            chi = explain(r)["program"]
            if chi:
                nomi[chi] = nomi.get(chi, 0) + 1
        chi = max(nomi, key=lambda n: nomi[n]) if nomi else causa["program"]
        fuori.append(dict(causa, start=aperto[0]["t"], minutes=round((aperto[-1]["t"] - aperto[0]["t"]) / 60) + 1, program=chi, what=KNOWN.get(chi.lower(), "")))
        aperto.clear()

    for r in righe:
        # The memory alone is not a moment: it can stay full for hours without anything being slow.
        if r["cpu_max"] >= CPU_HIGH or r["disk_max"] >= DISK_HIGH:
            if aperto and r["t"] - aperto[-1]["t"] > GAP:
                chiudi()
            aperto.append(r)
        elif aperto and r["t"] - aperto[-1]["t"] > GAP:
            chiudi()
    chiudi()
    return fuori
