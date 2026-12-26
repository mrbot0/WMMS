"""Why a game stutters (2.20). PresentMon by Intel (open source, signed, installed with winget for all users) writes the
time of every frame of one program; here the times become frames per second, the worst moments, and what the PC was
doing in those moments: other programs, disk, processor or graphics card. It reads only: the game is not changed.

Like the sensor tool of the Hardware page, PresentMon runs with administrator rights, so only a copy in Program Files
that standard users cannot change is started."""
from __future__ import annotations

import csv
import io
import os
import shutil
import statistics
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .hardware import _folders_up_to

PACKAGE = "Intel.PresentMon.Console"
SECONDS = (30, 60, 120)
# The names of the columns changed between the versions of PresentMon.
FRAME = ("FrameTime", "MsBetweenAppStart", "MsBetweenPresents", "msBetweenPresents")
GPU = ("MsGPUBusy", "GPUBusy", "msGPUActive")
CPU = ("MsCPUBusy", "CPUBusy")


class FramesError(RuntimeError):
    status = 409


def tool_path() -> Optional[str]:
    programmi = os.environ.get("ProgramFiles", r"C:\Program Files")
    radice = Path(programmi) / "WinGet" / "Packages"
    try:
        cartelle = [c for c in radice.iterdir() if c.name.split("_")[0] == PACKAGE]
    except OSError:
        cartelle = []
    for c in cartelle:
        for f in sorted(c.rglob("*.exe")):
            if f.name.lower().startswith("presentmon"):
                return str(f)
    return None


def checked_tool() -> str:
    """The path of PresentMon, refused when a standard user could have replaced it."""
    percorso = tool_path()
    if not percorso:
        raise FramesError("PresentMon is not installed: use Install PresentMon first.")
    from .scheduler import unprotected_paths
    percorso, programmi = os.path.realpath(percorso), os.path.realpath(os.environ.get("ProgramFiles", r"C:\Program Files"))
    if os.path.normcase(os.path.commonpath([percorso, programmi])) != os.path.normcase(programmi):
        raise FramesError("PresentMon is outside Program Files: it is not started with administrator rights.")
    aperti = unprotected_paths(_folders_up_to(percorso, programmi))
    if aperti:
        raise FramesError("PresentMon is not started: standard users can change " + ", ".join(aperti[:3]) + ".")
    return percorso


def install() -> str:
    winget = shutil.which("winget")
    if not winget:
        raise FramesError("winget is not available on this PC: install App Installer from the Microsoft Store.")
    r = subprocess.run([winget, "install", "--id", PACKAGE, "-e", "--scope", "machine", "--silent", "--accept-source-agreements", "--accept-package-agreements",
                        "--disable-interactivity"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 and not tool_path():
        raise FramesError("winget could not install PresentMon: " + r.stdout.decode("utf-8", "replace").strip()[-300:])
    return tool_path() or ""


def _column(nomi: List[str], possibili: tuple) -> Optional[str]:
    return next((n for n in possibili if n in nomi), None)


def _number(testo) -> Optional[float]:
    try:
        return float(testo)
    except (TypeError, ValueError):
        return None  # "NA"


def analyze(testo: str, attivita: Optional[List[dict]] = None) -> dict:
    """Frames per second, slowest 1 % and the stutters. A stutter is a frame that takes more than twice the usual time of
    the frames around it and at least 8 ms more: what the eye sees as a jerk."""
    righe = csv.DictReader(io.StringIO(testo))
    nomi = [n for n in (righe.fieldnames or []) if n]
    colonna, gpu, cpu = _column(nomi, FRAME), _column(nomi, GPU), _column(nomi, CPU)
    if colonna is None:
        raise FramesError("PresentMon gave no frame times: update it with winget.")
    tempi: List[float] = []
    occupati: Dict[str, List[float]] = {"gpu": [], "cpu": []}
    for r in righe:
        t = _number(r.get(colonna))
        if t is None or not 0 < t < 10_000:
            continue
        tempi.append(t)
        for k, c in (("gpu", gpu), ("cpu", cpu)):
            v = _number(r.get(c)) if c else None
            if v is not None:
                occupati[k].append(v)
    if len(tempi) < 60:
        raise FramesError("Too few frames: keep the game in front, not paused and not minimized, while it is measured.")
    totale = sum(tempi)
    ordinati = sorted(tempi, reverse=True)
    peggiori = ordinati[:max(1, len(tempi) // 100)]
    scatti, trascorso, mediana = [], 0.0, statistics.median(tempi)
    for i, t in enumerate(tempi):
        vicini = tempi[max(0, i - 20):i] or [mediana]
        solito = statistics.median(vicini)
        if t > 2 * solito and t - solito > 8:
            scatti.append({"s": round(trascorso / 1000, 1), "ms": round(t, 1), "busy": _who(attivita or [], trascorso / 1000)})
        trascorso += t
    media_gpu, media_cpu = (sum(v) / len(v) if v else None for v in (occupati["gpu"], occupati["cpu"]))
    usuale = totale / len(tempi)
    limite = ""
    if media_gpu is not None and media_cpu is not None:
        limite = "gpu" if media_gpu >= 0.9 * usuale else "cpu" if media_cpu >= 0.9 * usuale else ""
    # A line of at most 240 points: the slowest frame of each slice, so no stutter disappears.
    passo = max(1, len(tempi) // 240)
    esito = {"frames": len(tempi), "seconds": round(totale / 1000, 1), "fps": round(1000 * len(tempi) / totale, 1), "low1": round(1000 / (sum(peggiori) / len(peggiori)), 1),
             "worst_ms": round(ordinati[0], 1), "usual_ms": round(mediana, 1), "stutters": scatti[:60], "stutter_count": len(scatti), "limit": limite,
             "line": [round(max(tempi[i:i + passo]), 1) for i in range(0, len(tempi), passo)]}
    esito["causes"] = causes(esito)
    return esito


def _who(attivita: List[dict], secondi: float) -> dict:
    """The sample taken closest to a moment of the capture."""
    vicino = min(attivita, key=lambda a: abs(a["s"] - secondi), default=None)
    if vicino is None or abs(vicino["s"] - secondi) > 3:
        return {}
    return {k: vicino.get(k) for k in ("cpu", "disk", "mem", "program")}


def causes(e: dict) -> List[dict]:
    """Why it stutters, most likely first; each cause says what to do."""
    voci, n = [], e["stutter_count"]
    if n:
        altri: Dict[str, int] = {}
        disco = memoria = 0
        for s in e["stutters"]:
            b = s["busy"]
            if b.get("program"):
                altri[b["program"]] = altri.get(b["program"], 0) + 1
            disco += (b.get("disk") or 0) >= 60
            memoria += (b.get("mem") or 0) >= 90
        visti = len(e["stutters"])
        nome = max(altri, key=lambda k: altri[k]) if altri else ""
        if nome and altri[nome] >= max(2, visti * 0.3):
            voci.append({"tone": "warning", "title": f"{nome} was working during the stutters", "text": "Close it before you play, or start the game with the Game profile."})
        if disco >= max(2, visti * 0.3):
            voci.append({"tone": "warning", "title": "The disk was busy during the stutters", "text": "The game loads data while you play: move it to an SSD, or pause downloads and updates."})
        if memoria >= max(2, visti * 0.3):
            voci.append({"tone": "warning", "title": "The memory was almost full", "text": "Windows moves data to the disk: close the browser and other programs, or add memory."})
        if not voci:
            voci.append({"tone": "info", "title": "The stutters come from the game itself", "text": "Nothing else was busy: often it prepares its graphics while you play, and the second time it goes better."})
    if e["limit"] == "gpu":
        voci.append({"tone": "info", "title": "The graphics card sets the speed", "text": "Lower the resolution, the shadows or the effects to get more frames."})
    elif e["limit"] == "cpu":
        voci.append({"tone": "info", "title": "The processor sets the speed", "text": "Lowering the resolution does not help: lower the view distance and the number of characters, and close other programs."})
    if e["low1"] < 0.5 * e["fps"] and not n:
        voci.append({"tone": "info", "title": "The speed changes a lot", "text": "Set a limit of frames per second just below what the PC reaches: the picture becomes smoother."})
    if not voci:
        voci.append({"tone": "ok", "title": "Smooth: no stutter", "text": "Frames came at a steady pace for the whole time."})
    return voci


class Capture:
    """One capture at a time: PresentMon writes the frames while the busiest programs are read once a second."""

    def __init__(self, runner: Callable[..., subprocess.CompletedProcess] = subprocess.run, reader: Optional[Callable[[], dict]] = None):
        self._run, self._reader = runner, reader
        self._lock = threading.Lock()
        self.state: dict = {"active": False}

    def status(self) -> dict:
        return dict(self.state, installed=tool_path() is not None)

    def start(self, programma: str, secondi: int) -> dict:
        from .profiles import EXE
        if not EXE.fullmatch(programma or ""):
            raise FramesError("The program is a file name such as game.exe.")
        if secondi not in SECONDS:
            raise FramesError("The capture lasts 30, 60 or 120 seconds.")
        strumento = checked_tool()
        with self._lock:
            if self.state.get("active"):
                raise FramesError("A capture is already running.")
            self.state = {"active": True, "program": programma, "seconds": secondi, "started": time.time(), "result": None, "error": ""}
        threading.Thread(target=self._capture, args=(strumento, programma, secondi), name="wmm-frames", daemon=True).start()
        return self.status()

    def _watch(self, programma: str, fermo: threading.Event, campioni: List[dict]) -> None:
        try:
            leggi = self._reader
            if leggi is None:
                from .recorder import Reader
                leggi = Reader()
            inizio, proprio = time.monotonic(), programma.lower().rsplit(".", 1)[0]
            while not fermo.wait(1):
                c = leggi()
                altri = [n for n, v in (c.get("top") or {}).get("cpu", []) if v >= 8 and n.lower() not in (proprio, "system", "dwm", "presentmon")]
                campioni.append({"s": time.monotonic() - inizio, "cpu": c["cpu"], "disk": c["disk"], "mem": c["mem"], "program": altri[0] if altri else ""})
        except Exception:  # noqa: BLE001 - without the counters the frames are still worth reading
            pass

    def _capture(self, strumento: str, programma: str, secondi: int) -> None:
        fermo, campioni = threading.Event(), []  # type: ignore[var-annotated]
        cartella = Path(tempfile.mkdtemp(prefix="wmm-frames-"))
        file = cartella / "frames.csv"
        try:
            threading.Thread(target=self._watch, args=(programma, fermo, campioni), name="wmm-frames-watch", daemon=True).start()
            r = self._run([strumento, "--process_name", programma, "--output_file", str(file), "--timed", str(secondi), "--terminate_after_timed", "--stop_existing_session",
                           "--no_console_stats"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=secondi + 60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not file.exists():
                uscita = (r.stdout or b"").decode("utf-8", "replace").strip()
                raise FramesError(f"No frame of {programma} was seen: open the game, keep it in front and try again." + (f" ({uscita[-200:]})" if "error" in uscita.lower() else ""))
            self.state["result"] = analyze(file.read_text(encoding="utf-8-sig", errors="replace"), campioni)
        except (FramesError, OSError, subprocess.SubprocessError) as errore:
            self.state["error"] = str(errore)[:300]
        finally:
            fermo.set()
            for f in (file, cartella):
                try:
                    f.rmdir() if f.is_dir() else f.unlink()
                except OSError:
                    pass
            self.state["active"] = False
