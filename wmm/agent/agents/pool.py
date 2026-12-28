"""The models we suggest for the agents, and their download through Ollama (2.30). Nothing is downloaded until a person asks for one of
this list: a name that is not here is refused, so the page cannot be used to fill the disk with something else.

Sizes and licences come from the catalog of Ollama (December 2026). The memory is our own estimate: the model, its context and Windows."""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import appsettings, inventory
from . import models, observe

GET_OLLAMA = "https://ollama.com/download"
GB = 1000 ** 3              # as Ollama writes the sizes
SPARE = 2 * GB              # free space left on the disk after a download
SILENCE_SECONDS = 180       # without a word from Ollama
MAX_LINE = 64 * 1024
APACHE = "Apache 2.0"


def _model(ident: str, name: str, size: int, memory: int, context: int, about: str, needs: str = "") -> dict:
    return {"id": ident, "name": name, "bytes": size, "memory_gb": memory, "context_k": context, "licence": APACHE, "about": about, "needs": needs, "page": f"https://ollama.com/library/{ident.split(':')[0]}"}


# From the lightest to the heaviest.
RECOMMENDED: List[dict] = [
    _model("granite4.2:3b", "Granite 4.2 3B", 2244023965, 8, 128, "The lightest one: for a PC with little memory. Its maker, IBM, names Italian among its languages."),
    _model("qwen3.5:4b", "Qwen 3.5 4B", 3324173934, 8, 256, "Small, and it thinks before it answers, so it takes longer. Its maker declares 201 languages."),
    _model("granite4.2:8b", "Granite 4.2 8B", 5347929757, 16, 128, "Made for agents that use tools, and still small. Its maker, IBM, names Italian among its languages."),
    _model("ministral-3:8b", "Ministral 3 8B", 6022236616, 16, 256, "From Mistral, in Europe. Its maker names Italian among its languages.", "0.13.1"),
    _model("qwen3.5:9b", "Qwen 3.5 9B", 6550825550, 16, 256, "It thinks before it answers, so it takes longer. Its maker declares 201 languages."),
    _model("gemma4:12b", "Gemma 4 12B", 8021618941, 24, 256, "From Google. It thinks before it answers, so it takes longer."),
    _model("ministral-3:14b", "Ministral 3 14B", 9082537546, 24, 256, "The big sister of Ministral 3 8B, for a PC with more memory.", "0.13.1"),
    _model("gpt-oss:20b", "gpt-oss 20B", 13793441566, 32, 128, "From OpenAI, open. The heaviest of the list: for a PC with a lot of memory."),
]
BY_ID: Dict[str, dict] = {m["id"]: m for m in RECOMMENDED}
SUGGESTED = ("granite4.2:8b", "granite4.2:3b")  # the first one that fits


def memory_gb() -> float:
    return float(inventory.memory_status()["total_gb"])


def fits(m: dict, memory: float) -> bool:
    return memory >= m["memory_gb"] - 1  # a PC of 16 GB says 15.8, or less when the graphics card takes some


def best(memory: float) -> str:
    return next((i for i in SUGGESTED if fits(BY_ID[i], memory)), "")


def _base() -> str:
    return re.sub(r"/v1$", "", models.PROVIDERS["ollama"].url)


def ollama_version() -> str:
    """Empty when Ollama is not running on this PC."""
    if "ollama" not in models.PROVIDERS:
        return ""
    try:
        return str(models._ask("ollama", _base() + "/api/version", "", models.FIND_SECONDS, "pc").get("version") or "")[:30]
    except models.ModelError:
        return ""


def _numbers(version: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version)[:3])


def view(pulls: "Pulls", servers: List[dict]) -> dict:
    """The list as the page shows it: what is already here, what this PC can hold, what is being downloaded."""
    memoria, versione = memory_gb(), ollama_version()
    qui = {m["id"].split("/", 1)[1] for s in servers if s["id"] == "ollama" for m in s["models"]}
    return {"ollama": versione, "get": GET_OLLAMA, "memory_gb": memoria, "best": best(memoria), "pull": pulls.state(),
            "models": [dict(m, installed=m["id"] in qui, fits=fits(m, memoria), old=bool(versione and m["needs"] and _numbers(versione) < _numbers(m["needs"]))) for m in RECOMMENDED]}


def _free() -> Optional[int]:
    """Free space where Ollama keeps its models. Nobody knows when the console runs as Windows itself: the folder is of a person."""
    if observe.as_system():
        return None
    dove = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    while not dove.exists() and dove != dove.parent:
        dove = dove.parent
    try:
        return shutil.disk_usage(dove).free
    except OSError:
        return None


def _error(testo: Any) -> str:
    return "Ollama: " + " ".join(str(testo).split())[:200]


class Pulls:
    """One download at a time, in the background. A stopped one goes on from where it was: Ollama keeps the pieces."""

    def __init__(self, data_dir: Path, preview: bool = False):
        self.data_dir, self.preview = data_dir, preview
        self._lock = threading.RLock()
        self._state: Optional[dict] = None
        self._stop = threading.Event()

    def state(self) -> Optional[dict]:
        with self._lock:
            return dict(self._state) if self._state else None

    def _set(self, **cose: Any) -> None:
        with self._lock:
            if self._state:
                self._state.update(cose)

    def start(self, ident: str) -> dict:
        m = BY_ID.get(ident)
        if m is None:
            raise models.ModelError("This model is not in the list.")
        if appsettings.load(self.data_dir)["offline"]:
            raise models.ModelError("Offline mode is on (Settings › Connections).")
        if not self.preview:
            if not ollama_version():
                raise models.ModelError("Ollama does not answer: open it, then try again.")
            libero = _free()
            if libero is not None and libero < m["bytes"] + SPARE:
                raise models.ModelError(f"Not enough space on the disk: it needs {(m['bytes'] + SPARE) / GB:.0f} GB free.")
        with self._lock:
            if self._state and self._state["status"] == "running":
                raise models.ModelError("Another model is being downloaded.")
            self._stop = threading.Event()
            self._state = {"model": ident, "name": m["name"], "status": "running", "step": "start", "done": 0, "total": m["bytes"], "error": "", "seconds_left": None,
                           "started": datetime.now().isoformat(timespec="seconds"), "preview": self.preview}
            threading.Thread(target=self._go, args=(m, self._stop), daemon=True, name="wmm-model-pull").start()
            return dict(self._state)

    def stop(self) -> None:
        with self._lock:
            if self._state and self._state["status"] == "running":
                self._stop.set()

    def _go(self, m: dict, ferma: threading.Event) -> None:
        esito, errore = "error", ""
        try:
            esito = self._pretend(m, ferma) if self.preview else self._pull(m, ferma)
        except models.ModelError as e:
            errore = str(e)
        except urllib.error.HTTPError as e:
            errore = _error(self._reason(e))
        except (OSError, http.client.HTTPException, ValueError):
            errore = "The download stopped: Ollama no longer answers. Start it again, it goes on from where it was."
        if ferma.is_set() and esito != "done":
            esito, errore = "stopped", ""
        models.forget_lists()
        self._set(status=esito, error=errore, seconds_left=None, **({"done": m["bytes"], "total": m["bytes"]} if esito == "done" else {}))

    @staticmethod
    def _reason(e: urllib.error.HTTPError) -> str:
        with e:
            try:
                return str(json.loads(e.read(MAX_LINE).decode("utf-8"))["error"])
            except (OSError, ValueError, KeyError, TypeError):
                return f"HTTP {e.code}"

    def _pull(self, m: dict, ferma: threading.Event) -> str:
        richiesta = urllib.request.Request(_base() + "/api/pull", data=json.dumps({"model": m["id"], "stream": True}).encode("utf-8"), headers={"Content-Type": "application/json", "User-Agent": "WMM"})
        pezzi: Dict[str, Tuple[int, int]] = {}
        inizio: Optional[Tuple[float, int]] = None
        with models.OPEN(richiesta, SILENCE_SECONDS, "pc") as r:
            while not ferma.is_set():
                riga = r.readline(MAX_LINE)
                if not riga:
                    raise ValueError("no end")  # closed before "success"
                if not riga.strip():
                    continue
                detto = json.loads(riga.decode("utf-8"))
                if not isinstance(detto, dict):
                    raise ValueError("not an answer")
                if detto.get("error"):
                    raise models.ModelError(_error(detto["error"]))
                passo = str(detto.get("status") or "")
                if passo == "success":
                    return "done"
                if detto.get("digest") and isinstance(detto.get("total"), int):
                    pezzi[str(detto["digest"])] = (detto["total"], detto["completed"] if isinstance(detto.get("completed"), int) else 0)
                    fatti, totale = sum(c for _, c in pezzi.values()), max(m["bytes"], sum(t for t, _ in pezzi.values()))
                    adesso = time.monotonic()
                    inizio = inizio or (adesso, fatti)
                    passati, scesi = adesso - inizio[0], fatti - inizio[1]
                    self._set(step="download", done=fatti, total=totale, seconds_left=round((totale - fatti) * passati / scesi) if passati > 3 and scesi > 0 else None)
                elif passo.startswith(("verifying", "writing", "removing")):
                    self._set(step="check", seconds_left=None)
        return "stopped"

    def _pretend(self, m: dict, ferma: threading.Event) -> str:
        for n in range(1, 11):
            if ferma.wait(0.3):
                return "stopped"
            self._set(step="download", done=m["bytes"] * n // 10, seconds_left=round((10 - n) * 0.3))
        return "done"
