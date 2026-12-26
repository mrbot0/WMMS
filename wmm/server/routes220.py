"""2.20, performance and disk: the slowdown recorder, the profiles, the measures (speed, games, stress), the electricity,
moving heavy folders, locked files, earlier versions and the file search. AgentSpeed is mixed into Agent, HandlerSpeed
into Handler (api.py); permissions.py merges RULES.

Reading needs the page; measuring and switching profiles run.performance.safe or moderate; looking for names of files
anywhere on the PC run.storage.safe; writing a file again run.storage.moderate; moving folders and deleting a locked
file run.storage.high. Every change is written in History."""
from __future__ import annotations

import ctypes
import os
import subprocess
import threading
import time
from typing import Any, Optional

from ..agent import filesearch, frames, hardware, locks, mover, processes, profiles, recorder, shadows, speed, stress
from .errors import ApiError

ERRORS = (recorder.RecorderError, profiles.ProfileError, speed.SpeedError, frames.FramesError, stress.StressError, mover.MoveError, locks.LockError,
          shadows.ShadowError, filesearch.SearchError)


class _Power(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_byte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]


def has_battery() -> bool:
    p = _Power()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p))) and p.flag not in (128, 255)


def as_system() -> bool:
    """The background agent runs as SYSTEM: the settings of the signed-in user are not its own."""
    return os.environ.get("USERNAME", "").endswith("$") or os.path.normcase(os.path.expanduser("~")).endswith("systemprofile")


class AgentSpeed:
    """Mixed into Agent: the parts are made the first time they are used, so nothing runs that nobody asked for."""

    def _part(self, nome: str, crea):
        agente: Any = self
        parti = agente.__dict__.setdefault("_speed_parts", {})
        with agente.__dict__.setdefault("_speed_lock", threading.RLock()):
            if nome not in parti:
                parti[nome] = crea()
            return parti[nome]

    @property
    def recorder(self) -> recorder.Recorder:
        agente: Any = self
        return self._part("recorder", lambda: recorder.Recorder(agente.data_dir))

    @property
    def stress(self) -> stress.StressTest:
        agente: Any = self
        return self._part("stress", lambda: stress.StressTest(lambda: agente.hardware.sensors(fresh=True)))

    @property
    def capture(self) -> frames.Capture:
        return self._part("capture", frames.Capture)

    @property
    def mover(self) -> mover.Mover:
        agente: Any = self
        return self._part("mover", lambda: mover.Mover(agente.data_dir))

    @property
    def file_search(self) -> filesearch.FileSearch:
        agente: Any = self
        return self._part("search", lambda: filesearch.FileSearch(agente.admin))

    @property
    def watcher(self) -> profiles.Watcher:
        agente: Any = self
        return self._part("watcher", lambda: profiles.Watcher(agente.data_dir, lambda p, exe: self.profile_on(p, exe), self.profile_off))

    def start_speed(self) -> None:
        """Called by the program when it starts to serve, not by the tests: the recorder and the programs linked to a profile."""
        agente: Any = self
        if self.recorder.enabled():
            self.recorder.start()
        if agente.admin and not agente.preview:
            self.watcher.start()

    def speed_tick(self) -> None:
        parti = self.__dict__.get("_speed_parts") or {}
        if "search" in parti:
            parti["search"].tick()

    # ---------- profiles ----------

    def profiles_view(self) -> dict:
        agente: Any = self
        dati = profiles.load(agente.data_dir)
        attivo = dati["active"]
        if attivo:
            corsa = agente.store.run_undo(int(attivo.get("run_id") or 0))
            if corsa is None or corsa["undone"]:  # ended from History
                profiles.set_active(agente.data_dir, None)
                attivo = None
        return {"profiles": [{"id": k, "title": p["title"], "text": p["text"], "does": p["does"]} for k, p in profiles.PROFILES.items()], "active": attivo,
                "triggers": dati["triggers"], "error": self.watcher.error, "watching": agente.admin and not agente.preview}

    def profile_on(self, profilo: str, exe: str = "") -> dict:
        agente: Any = self
        if profilo not in profiles.PROFILES:
            raise ApiError(400, "Unknown profile.")
        with self._part("profile_lock", threading.RLock):
            if self.profiles_view()["active"]:
                self.profile_off()
            titolo = profiles.PROFILES[profilo]["title"]
            esito = agente._logged_change("performance.profile", f"{titolo} profile on" + (f" (started by {exe})" if exe else ""), lambda: profiles.apply(profilo, system=as_system()))
            if not esito.get("preview"):
                profiles.set_active(agente.data_dir, {"profile": profilo, "since": time.strftime("%Y-%m-%dT%H:%M:%S"), "run_id": esito["run_id"], "exe": exe, "system": as_system()})
            return esito

    def profile_off(self) -> dict:
        agente: Any = self
        with self._part("profile_lock", threading.RLock):
            attivo = self.profiles_view()["active"]
            if not attivo:
                raise ApiError(409, "No profile is on.")
            if as_system() and not attivo.get("system") and profiles.PROFILES[attivo["profile"]]["registry"]:
                raise ApiError(409, "This profile also changed settings of the signed-in user: end it from the console opened as administrator.")
            voci = (agente.store.run_undo(int(attivo["run_id"])) or {}).get("entries")
            esito = agente.undo_run(int(attivo["run_id"])) if voci else {"restored": 0, "errors": [], "entries": 0}  # everything was already so
            if attivo.get("exe"):
                self.watcher.dismissed.add(attivo["exe"].lower())  # ended by hand: not turned on again while the program is open
            profiles.set_active(agente.data_dir, None)
            return dict(esito, profile=attivo["profile"])

    # ---------- measures ----------

    def energy_view(self) -> dict:
        portatile = has_battery()
        schede = [g for g in hardware._nvidia() if g.get("power")] if self.recorder.rows(time.time() - 86400 * recorder.KEEP_DAYS, time.time()) else []
        watt = sum(float(g["power"]) for g in schede)
        return dict(self.recorder.energy(12.0 if portatile else 35.0, watt), laptop=portatile, gpu_watts=round(watt, 1), recording=self.recorder.enabled())

    def capture_view(self) -> dict:
        agente: Any = self
        righe = agente.procs.processes()["processes"]
        visti: dict = {}
        for r in righe:
            nome = r["name"]
            if r["path"] and not r["critical"] and "\\windows\\" not in r["path"].lower() and nome.lower().endswith(".exe"):
                visti[nome] = visti.get(nome, 0) + r["memory_mb"]
        return dict(agente.capture.status(), programs=sorted(visti, key=lambda n: -visti[n])[:40], admin=agente.admin)

    # ---------- moving folders ----------

    def move_view(self) -> dict:
        agente: Any = self
        return {"state": self.mover.status(), "disks": mover.disks(), "moved": mover.moved(agente.data_dir), "system": os.environ.get("SystemDrive", "C:")[0].upper()}

    def _moving(self, descrizione: str, avvia) -> dict:
        """One row in History for the whole move, closed when it ends."""
        agente: Any = self
        agente._guard_changes()
        if agente.preview:
            corsa = agente.store.open_run(agente.machine_id, "storage.move", "manual")
            agente.store.close_run(corsa, "preview", f"{descrizione} (preview: nothing changed)", 0, "")
            return {"preview": True}
        corsa = agente.store.open_run(agente.machine_id, "storage.move", "manual")

        def finito(s: dict) -> None:
            nota = f"{descrizione}: {s['error']}" if s["error"] else descrizione + (f" · {len(s['left_behind'])} file(s) in use stayed in the old folder" if s["left_behind"] else "")
            agente.store.close_run(corsa, "error" if s["error"] else "ok", nota[:500], 0 if s["error"] or s["back"] else s["bytes"], "")
        try:
            return avvia(finito)
        except (mover.MoveError, OSError) as errore:
            agente.store.close_run(corsa, "error", f"{descrizione}: {errore}"[:500], 0, "")
            raise


class HandlerSpeed:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _body: Any
    _json: Any
    _check_change: Any

    def _try(self, funzione, *a, **k):
        try:
            return funzione(*a, **k)
        except ERRORS as errore:
            raise ApiError(getattr(errore, "status", 409), str(errore)) from None
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(502, (getattr(errore, "strerror", None) or str(errore))[:300]) from None

    def _change(self, action_id: str, descrizione: str, cambia) -> dict:
        """A change written in History; the refusals of the modules are closed there as errors too."""
        def protetto() -> dict:
            try:
                return cambia()
            except ERRORS as errore:
                raise processes.ControlError(str(errore)) from None
        return self.agent._logged_change(action_id, descrizione, protetto)

    def _confirmed(self, corpo: dict, action_id: str = "", risk: str = "") -> None:
        if corpo.get("confirmed") is not True:
            raise ApiError(400, "Confirmation is required.")
        if action_id:
            self._check_change(action_id, action_id.split(".")[0], risk, corpo)

    # ---------- recorder and electricity ----------
    def recorder_get(self, query):
        self._json(200, self._try(self.agent.recorder.day, query.get("day") or None))

    def recorder_at(self, query):
        self._json(200, self._try(self.agent.recorder.at, str(query.get("t", ""))[:40]))

    def recorder_put(self, query):
        corpo = self._body()
        if "enabled" in corpo:
            if not isinstance(corpo["enabled"], bool):
                raise ApiError(400, "'enabled' must be true or false.")
            self.agent.recorder.set_enabled(corpo["enabled"])
        if "price" in corpo:
            self._try(self.agent.recorder.set_price, corpo["price"])
        self._json(200, {"enabled": self.agent.recorder.enabled(), "price": self.agent.recorder.price()})

    def recorder_clear(self, query):
        self._json(200, {"deleted": self.agent.recorder.clear()})

    def energy_get(self, query):
        self._json(200, self._try(self.agent.energy_view))

    # ---------- profiles ----------
    def profiles_get(self, query):
        self._json(200, self.agent.profiles_view())

    def profiles_on(self, query, profilo):
        self._json(200, self.agent.profile_on(profilo))

    def profiles_off(self, query):
        self._json(200, self.agent.profile_off())

    def profiles_triggers(self, query):
        self.agent._guard_changes()
        self._json(200, {"triggers": self._try(profiles.set_triggers, self.agent.data_dir, self._body().get("triggers"))})

    # ---------- measures ----------
    def speed_get(self, query):
        voci = speed.history(self.agent.data_dir)
        self._json(200, {"history": voci, "compare": speed.compare(voci[-2], voci[-1]) if len(voci) >= 2 else None, "reference": 1000})

    def speed_post(self, query):
        voce = self._try(speed.measure, self.agent.data_dir, str(self._body().get("label") or "")[:40])
        voci = speed.history(self.agent.data_dir)
        self._json(200, dict(voce, compare=speed.compare(voci[-2], voci[-1]) if len(voci) >= 2 else None))

    def stress_get(self, query):
        self._json(200, self.agent.stress.status())

    def stress_start(self, query):
        corpo = self._body()
        self._confirmed(corpo)
        self._json(202, self._try(self.agent.stress.start, corpo.get("minutes"), corpo.get("limit"), corpo.get("memory") is True))

    def stress_stop(self, query):
        self._json(200, self.agent.stress.stop())

    def frames_get(self, query):
        self._json(200, self.agent.capture_view() if query.get("programs") == "1" else self.agent.capture.status())

    def frames_start(self, query):
        if not self.agent.admin:
            raise ApiError(409, "Administrator rights are required. Restart Windows Maintenance Manager as administrator.")
        corpo = self._body()
        self._json(202, self._try(self.agent.capture.start, str(corpo.get("program") or ""), corpo.get("seconds")))

    def frames_install(self, query):
        self._confirmed(self._body(), "performance.frame_tool", "moderate")
        self._json(200, self._change("performance.frame_tool", "Install PresentMon", lambda: {"path": frames.install()}))

    # ---------- moving folders ----------
    def move_get(self, query):
        self._json(200, self._try(self.agent.move_view))

    def move_candidates(self, query):
        self._json(200, {"folders": self._try(mover.candidates, self.agent.data_dir)})

    def move_check(self, query):
        corpo = self._body()
        self._json(200, self._try(self.agent.mover.check, str(corpo.get("path") or ""), str(corpo.get("disk") or "")))

    def move_start(self, query):
        corpo = self._body()
        self._confirmed(corpo, "storage.move", "high")
        percorso, disco = str(corpo.get("path") or ""), str(corpo.get("disk") or "")
        self._try(self.agent.mover.check, percorso, disco)
        self._json(202, self._try(self.agent._moving, f"Move {percorso} to {disco.strip(':').upper()}:", lambda fine: self.agent.mover.start(percorso, disco, fine)))

    def move_back(self, query, ident):
        self._confirmed(self._body(), "storage.move", "high")
        voce = next((v for v in mover.moved(self.agent.data_dir) if v["id"] == ident), None)
        if voce is None:
            raise ApiError(404, "This folder is not in the list.")
        self._json(202, self._try(self.agent._moving, f"Move {voce['from']} back", lambda fine: self.agent.mover.back(ident, fine)))

    def move_stop(self, query):
        self._json(200, self.agent.mover.stop())

    # ---------- files ----------
    def files_search(self, query):
        # POST, so the key of the console is always needed: as administrator the names are those of every user of the PC.
        corpo = self._body()
        self._json(200, self._try(self.agent.file_search.search, str(corpo.get("q") or "")[:200], str(corpo.get("kind") or "")[:20]))

    def files_locks(self, query):
        self._json(200, self._try(locks.who, str(self._body().get("path") or "")))

    def files_delete_later(self, query):
        corpo = self._body()
        self._confirmed(corpo, "storage.delete_later", "high")
        percorso = str(self._try(locks.check_path, str(corpo.get("path") or "")))
        self._json(200, self._change("storage.delete_later", f"Delete {percorso} at the next restart", lambda: locks.delete_at_restart(percorso, self.agent.data_dir)))

    def files_versions(self, query):
        self.agent._guard_changes()  # reading the restore points needs an administrator
        self._json(200, self._try(shadows.versions, str(self._body().get("path") or "")))

    def files_restore(self, query):
        corpo = self._body()
        self._check_change("storage.version_restore", "storage", "moderate", corpo)
        percorso, copia = str(corpo.get("path") or ""), str(corpo.get("copy") or "")[:30]
        self._json(200, self._change("storage.version_restore", f"Copy the version of {copia.replace('T', ' ')} of {percorso}",
                                     lambda: shadows.restore(percorso, copia, self.agent.data_dir)))

    def files_reveal(self, query):
        percorso = self._try(locks.check_path, str(self._body().get("path") or ""))
        subprocess.Popen(["explorer.exe", "/select,", str(percorso)])
        self._json(200, {"ok": True})


SPEED_ROUTES = [
    ("GET", "/recorder", HandlerSpeed.recorder_get),
    ("GET", "/recorder/at", HandlerSpeed.recorder_at),
    ("PUT", "/recorder", HandlerSpeed.recorder_put),
    ("DELETE", "/recorder", HandlerSpeed.recorder_clear),
    ("GET", "/energy", HandlerSpeed.energy_get),
    ("GET", "/profiles", HandlerSpeed.profiles_get),
    ("PUT", "/profiles/triggers", HandlerSpeed.profiles_triggers),
    ("POST", "/profiles/off", HandlerSpeed.profiles_off),
    ("POST", "/profiles/(game|work|quiet)/on", HandlerSpeed.profiles_on),
    ("GET", "/speed", HandlerSpeed.speed_get),
    ("POST", "/speed", HandlerSpeed.speed_post),
    ("GET", "/stress", HandlerSpeed.stress_get),
    ("POST", "/stress", HandlerSpeed.stress_start),
    ("POST", "/stress/stop", HandlerSpeed.stress_stop),
    ("GET", "/frames", HandlerSpeed.frames_get),
    ("POST", "/frames", HandlerSpeed.frames_start),
    ("POST", "/frames/install", HandlerSpeed.frames_install),
    ("GET", "/move", HandlerSpeed.move_get),
    ("POST", "/move/candidates", HandlerSpeed.move_candidates),
    ("POST", "/move/check", HandlerSpeed.move_check),
    ("POST", "/move", HandlerSpeed.move_start),
    ("POST", "/move/stop", HandlerSpeed.move_stop),
    ("POST", "/move/([0-9a-f]{8})/back", HandlerSpeed.move_back),
    ("POST", "/files/search", HandlerSpeed.files_search),
    ("POST", "/files/locks", HandlerSpeed.files_locks),
    ("POST", "/files/delete-later", HandlerSpeed.files_delete_later),
    ("POST", "/files/versions", HandlerSpeed.files_versions),
    ("POST", "/files/restore", HandlerSpeed.files_restore),
    ("POST", "/files/reveal", HandlerSpeed.files_reveal),
]

_P, _S = "view.performance", "view.storage"
RULES = {
    "recorder_get": _P, "recorder_at": _P, "energy_get": _P, "profiles_get": _P, "speed_get": _P, "stress_get": _P, "frames_get": _P, "move_get": _S,
    "recorder_put": (_P, "run.performance.safe"), "recorder_clear": (_P, "run.performance.moderate"),
    "profiles_on": (_P, "run.performance.safe"), "profiles_off": (_P, "run.performance.safe"), "profiles_triggers": (_P, "run.performance.moderate"),
    "speed_post": (_P, "run.performance.safe"), "stress_start": (_P, "run.performance.moderate"), "stress_stop": (_P, "run.performance.moderate"),
    "frames_start": (_P, "run.performance.moderate"), "frames_install": (_P, "run.performance.moderate"),
    # The names of every file of the PC, of other users too: more than looking at the page.
    "files_search": (_S, "run.storage.safe"), "files_locks": (_S, "run.storage.safe"), "files_reveal": (_S, "run.storage.safe"), "files_versions": (_S, "run.storage.safe"),
    "files_restore": (_S, "run.storage.moderate"), "move_candidates": (_S, "run.storage.safe"),
    "move_check": (_S, "run.storage.high"), "move_start": (_S, "run.storage.high"), "move_back": (_S, "run.storage.high"), "move_stop": (_S, "run.storage.high"),
    "files_delete_later": (_S, "run.storage.high"),
}
