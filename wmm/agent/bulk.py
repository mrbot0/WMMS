"""Several programs removed or installed one after the other (2.22), while the page shows where it is.

Removing: each program is removed by its own uninstaller, one at a time. An uninstaller often hands the work to a copy of
itself and ends at once, so everything it started is followed too; the program is gone when Windows no longer lists it.
Installing: winget, silent, one at a time; the packs are lists of programs that almost everyone puts on a new PC."""
from __future__ import annotations

import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple

from . import apps, deploy, process_audit

MAX_ITEMS = 60
PATIENCE = 8.0  # seconds after the last process of an uninstaller, for the list of Windows to change
LONGEST = 1800.0

PACKS: List[dict] = [
    {"id": "base", "name": "For everyone", "about": "Browser, videos, archives, PDF and documents.", "programs": [
        ("Mozilla.Firefox", "Firefox"), ("Google.Chrome", "Google Chrome"), ("VideoLAN.VLC", "VLC"), ("7zip.7zip", "7-Zip"), ("Adobe.Acrobat.Reader.64-bit", "Adobe Acrobat Reader"),
        ("TheDocumentFoundation.LibreOffice", "LibreOffice"), ("Bitwarden.Bitwarden", "Bitwarden")]},
    {"id": "talk", "name": "Talk and listen", "about": "Calls, messages and music.", "programs": [
        ("Zoom.Zoom", "Zoom"), ("Microsoft.Teams", "Microsoft Teams"), ("Telegram.TelegramDesktop", "Telegram"), ("Discord.Discord", "Discord"), ("Spotify.Spotify", "Spotify"),
        ("Mozilla.Thunderbird", "Thunderbird")]},
    {"id": "play", "name": "Games", "about": "The shops of the games.", "programs": [
        ("Valve.Steam", "Steam"), ("EpicGames.EpicGamesLauncher", "Epic Games"), ("GOG.Galaxy", "GOG Galaxy"), ("ElectronicArts.EADesktop", "EA app"), ("Ubisoft.Connect", "Ubisoft Connect")]},
    {"id": "create", "name": "Pictures, audio and video", "about": "Edit photos, drawings, sounds and films.", "programs": [
        ("GIMP.GIMP.3", "GIMP"), ("dotPDN.PaintDotNet", "paint.net"), ("Inkscape.Inkscape", "Inkscape"), ("KDE.Krita", "Krita"), ("Audacity.Audacity", "Audacity"), ("OBSProject.OBSStudio", "OBS Studio"),
        ("HandBrake.HandBrake", "HandBrake"), ("BlenderFoundation.Blender", "Blender")]},
    {"id": "work", "name": "Tools", "about": "Small programs that save time.", "programs": [
        ("Microsoft.PowerToys", "PowerToys"), ("voidtools.Everything", "Everything"), ("ShareX.ShareX", "ShareX"), ("Notepad++.Notepad++", "Notepad++"), ("CrystalDewWorld.CrystalDiskInfo", "CrystalDiskInfo"),
        ("Dropbox.Dropbox", "Dropbox"), ("Google.GoogleDrive", "Google Drive"), ("Obsidian.Obsidian", "Obsidian")]},
    {"id": "code", "name": "Programming", "about": "To write and run code.", "programs": [
        ("Microsoft.VisualStudioCode", "Visual Studio Code"), ("Git.Git", "Git"), ("Python.Python.3.13", "Python"), ("OpenJS.NodeJS.LTS", "Node.js"), ("Microsoft.WindowsTerminal", "Windows Terminal")]},
]


class BulkError(ValueError):
    status = 409


def packs() -> List[dict]:
    return [dict(p, programs=[{"id": i, "name": n} for i, n in p["programs"]]) for p in PACKS]


Done = Callable[[dict], None]


class Queue:
    """One list at a time. `work(item, queue)` answers (state, text): "done", "kept" (still there), "failed"."""

    def __init__(self, work: Callable[[dict, "Queue"], Tuple[str, str]]):
        self._work, self._lock = work, threading.RLock()
        self._items: List[dict] = []
        self._thread: Optional[threading.Thread] = None
        self._stop, self._skip = False, False

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> dict:
        with self._lock:
            return {"active": self.active, "stopping": self._stop and self.active, "items": [{k: v[k] for k in ("id", "name", "state", "text", "seconds")} for v in self._items]}

    def start(self, voci: List[dict], on_item: Optional[Done] = None, on_done: Optional[Done] = None) -> dict:
        if not voci or len(voci) > MAX_ITEMS:
            raise BulkError(f"Choose from 1 to {MAX_ITEMS} programs.")
        with self._lock:
            if self.active:
                raise BulkError("A list is already running: wait for it, or stop it.")
            self._items = [dict(v, state="waiting", text="", seconds=0) for v in voci]
            self._stop = self._skip = False
            self._thread = threading.Thread(target=self._run, args=(on_item, on_done), name="wmm-bulk", daemon=True)
            self._thread.start()
        return self.status()

    def skip(self) -> dict:
        """Goes on with the next program without waiting for this one, which is not stopped."""
        self._skip = True
        return self.status()

    def stop(self) -> dict:
        """After the program of this moment: an uninstaller cut in the middle leaves a broken program."""
        self._stop = True
        return self.status()

    def skipped(self) -> bool:
        return self._skip

    def _run(self, on_item: Optional[Done], on_done: Optional[Done]) -> None:
        for voce in self._items:
            if self._stop:
                voce.update(state="skipped", text="Stopped before this one.")
                continue
            self._skip = False
            inizio = time.monotonic()
            voce["state"] = "running"
            try:
                stato, testo = self._work(voce, self)
            except Exception as e:  # whatever happens to one, the list goes on and nothing stays "running" for ever
                stato, testo = "failed", str(e) or type(e).__name__
            with self._lock:
                voce.update(state=stato, text=testo[:400], seconds=int(time.monotonic() - inizio))
            if on_item:
                on_item(voce)
        if on_done:
            on_done(self.status())


# ---------- removing ----------

def _parents() -> Dict[int, int]:
    return process_audit.read_parents()


def _installed(ident: str) -> bool:
    return any(a["id"] == ident for a in apps.read_installed())


def remover(run: Callable[[dict], dict] = apps.run_uninstaller, installed: Callable[[str], bool] = _installed, parents: Callable[[], Dict[int, int]] = _parents,
            wait: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> Callable[[dict, Queue], Tuple[str, str]]:
    def work(voce: dict, coda: Queue) -> Tuple[str, str]:
        famiglia: Set[int] = {int(run(voce["app"])["pid"])}
        inizio = fermo = clock()
        while True:
            wait(1.0)
            genitori = parents()
            for _ in range(5):  # the child of a child, also when the one between is gone
                nuovi = {p for p, g in genitori.items() if g in famiglia} - famiglia
                if not nuovi:
                    break
                famiglia |= nuovi
            vivi = [p for p in famiglia if p in genitori]
            if vivi:
                fermo = clock()
            if not installed(voce["id"]) and (not vivi or clock() - inizio > 60):
                return "done", ""
            if not vivi and clock() - fermo > PATIENCE:
                return "kept", "Its uninstaller closed without removing it."
            if coda.skipped():
                return "kept", "Skipped: its uninstaller may still be open."
            if clock() - inizio > LONGEST:
                return "kept", "Its uninstaller did not finish within 30 minutes."
    return work


# ---------- installing ----------

def installer(run: Callable[[str, str], dict] = deploy.run) -> Callable[[dict, Queue], Tuple[str, str]]:
    def work(voce: dict, coda: Queue) -> Tuple[str, str]:
        esito = run("install", voce["id"])
        righe = [r for r in str(esito.get("output") or "").splitlines() if r.strip()]
        return ("done", "") if esito["ok"] else ("failed", righe[-1] if righe else f"winget ended with code {esito.get('code')}")
    return work


def choose(ids) -> List[dict]:
    """The programs to install, each once; the name is the one of the packs, or the identifier."""
    if not isinstance(ids, list) or not all(isinstance(i, str) and deploy.valid_id(i) for i in ids):
        raise BulkError("Choose the programs from the list.")
    nomi = {i: n for p in PACKS for i, n in p["programs"]}
    return [{"id": i, "name": nomi.get(i, i)} for i in dict.fromkeys(ids)]
