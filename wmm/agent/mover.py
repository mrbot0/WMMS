"""Moves a heavy folder or game to another disk without breaking it (2.20).

The folder is copied, the copy is compared file by file with the original, then a junction (a folder link that every
program follows) takes its place, and only at the end the original is deleted. Games keep starting, shortcuts keep
working. Any failure before that end leaves the original where it was. Moving back works the same way.

Refused: Windows, the program folders and the data of this console, a whole user profile, folders with links or files
kept in the cloud inside, folders with a program running, and destinations that are not a fixed NTFS disk."""
from __future__ import annotations

import ctypes
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import threading
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import acl

GB = 1024 ** 3
SPARE = 5 * GB          # left free on the destination
WORTH = GB              # smaller folders are not proposed
CLOUD = 0x00400000 | 0x00040000 | 0x1000  # recall on data access, recall on open, offline
COPY_FOLDER = "WMM-moved"


class MoveError(ValueError):
    status = 409


# ---------- disks ----------

def _volume(lettera: str) -> Tuple[int, str]:
    """(drive type, file system) of a drive letter; 3 is a fixed disk."""
    k32 = ctypes.windll.kernel32
    nome = ctypes.create_unicode_buffer(64)
    tipo = k32.GetDriveTypeW(wintypes.LPCWSTR(lettera + ":\\"))
    ok = k32.GetVolumeInformationW(wintypes.LPCWSTR(lettera + ":\\"), None, 0, None, None, None, nome, 64)
    return tipo, nome.value if ok else ""


def disks(volume: Callable[[str], Tuple[int, str]] = _volume) -> List[dict]:
    fuori = []
    maschera = ctypes.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if maschera & (1 << i):
            lettera = chr(65 + i)
            tipo, sistema = volume(lettera)
            if tipo == 3 and sistema:
                try:
                    uso = shutil.disk_usage(lettera + ":\\")
                except OSError:
                    continue
                fuori.append({"letter": lettera, "fs": sistema, "free": uso.free, "total": uso.total, "ok": sistema.upper() == "NTFS"})
    return fuori


# ---------- what can be moved ----------

def _norm(p) -> str:
    return os.path.normcase(os.path.realpath(str(p)))


def _forbidden(data_dir: Path) -> Tuple[List[str], List[str]]:
    """(refused with everything inside or above them, refused only as they are)."""
    e = os.environ
    casa = os.path.expanduser("~")
    dentro = [e.get("SystemRoot", r"C:\Windows"), str(data_dir), str(Path(__file__).resolve().parents[2]), e.get("SystemDrive", "C:") + "\\$Recycle.Bin",
              e.get("SystemDrive", "C:") + "\\System Volume Information", e.get("SystemDrive", "C:") + "\\Recovery", os.path.join(e.get("ProgramData", r"C:\ProgramData"), "Microsoft")]
    solo = [e.get("ProgramFiles", ""), e.get("ProgramFiles(x86)", ""), e.get("ProgramData", ""), casa, os.path.dirname(casa), os.path.join(casa, "AppData"),
            e.get("APPDATA", ""), e.get("LOCALAPPDATA", ""), os.path.join(e.get("LOCALAPPDATA", ""), "Packages"), os.path.join(e.get("ProgramFiles", ""), "WindowsApps")]
    return [_norm(p) for p in dentro if p], [_norm(p) for p in solo if p]


def _inside(p: str, radice: str) -> bool:
    return p == radice or p.startswith(radice.rstrip("\\") + "\\")


def is_link(p) -> bool:
    try:
        return bool(getattr(os.lstat(p), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return False


def check_source(percorso: str, data_dir: Path) -> Path:
    p = Path(percorso or "")
    if not p.is_absolute() or str(p).startswith("\\\\") or not p.is_dir():
        raise MoveError("Choose a folder on a disk of this PC.")
    if is_link(p):
        raise MoveError("This folder is already a link to another place.")
    n = _norm(p)
    dentro, solo = _forbidden(data_dir)
    if len(p.parts) < 2 or n in solo or any(_inside(n, d) or _inside(d, n) for d in dentro) or any(_inside(s, n) for s in solo):
        raise MoveError("Windows or this console needs this folder where it is. Choose one inside it, such as a game or a folder of yours.")
    if _inside(n, _norm(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsApps"))):
        raise MoveError("Store apps are moved from Windows: Settings > Apps > the app > Move.")
    return p


def scan(cartella: Path, ferma: Optional[threading.Event] = None) -> dict:
    """Files, bytes, and what stops the move: links inside, files kept in the cloud."""
    file = byte = 0
    problema = ""
    pila = [str(cartella)]
    while pila:
        if ferma is not None and ferma.is_set():
            raise MoveError("Stopped: the folder is where it was.")
        try:
            voci = list(os.scandir(pila.pop()))
        except OSError as e:
            raise MoveError(f"A folder cannot be read: {e.filename}") from None
        for v in voci:
            s = v.stat(follow_symlinks=False)
            attributi = getattr(s, "st_file_attributes", 0)
            if attributi & CLOUD:
                problema = problema or f"Some files are only in the cloud (OneDrive or similar): {v.path}"
            elif attributi & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                problema = problema or f"There is a link inside: {v.path}"
            elif v.is_dir(follow_symlinks=False):
                pila.append(v.path)
            else:
                file, byte = file + 1, byte + s.st_size
    return {"files": file, "bytes": byte, "problem": problema}


def running_inside(cartella: Path, paths: Optional[Callable[[], List[str]]] = None) -> List[str]:
    """Programs running from the folder: closed by the user first."""
    if paths is None:
        from .processes import image_path
        from .process_audit import ctypes as _c
        pid = (_c.c_ulong * 4096)()
        letti = _c.c_ulong()
        _c.windll.psapi.EnumProcesses(pid, _c.sizeof(pid), _c.byref(letti))
        percorsi = [image_path(x) for x in pid[:letti.value // 4] if x]
    else:
        percorsi = paths()
    n = _norm(cartella)
    return sorted({os.path.basename(p) for p in percorsi if p and _inside(os.path.normcase(p), n)})


# ---------- games and heavy folders ----------

def steam_libraries(radici: Optional[List[str]] = None) -> List[Path]:
    if radici is None:
        radici = []
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                radici.append(str(winreg.QueryValueEx(k, "SteamPath")[0]))
        except (ImportError, OSError):
            pass
        radici.append(os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam"))
    trovate: Dict[str, Path] = {}
    for r in radici:
        base = Path(r)
        elenco = [base]
        try:
            testo = (base / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
            elenco += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', testo)]
        except OSError:
            pass
        for p in elenco:
            if (p / "steamapps" / "common").is_dir():
                trovate[_norm(p)] = p
    return list(trovate.values())


def candidates(data_dir: Path, limite: float = 25.0) -> List[dict]:
    """Games of Steam, Epic and other launchers and the heavy folders of the user, largest first."""
    fine = time.monotonic() + limite
    voci: Dict[str, dict] = {}

    def metti(p: Path, tipo: str, nome: str = "") -> None:
        n = _norm(p)
        if n not in voci and p.is_dir() and not is_link(p):
            voci[n] = {"path": str(p), "name": nome or p.name, "kind": tipo}
    for libreria in steam_libraries():
        for c in sorted((libreria / "steamapps" / "common").iterdir()):
            metti(c, "Steam")
    manifesti = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    for f in manifesti.glob("*.item") if manifesti.is_dir() else ():
        try:
            d = json.loads(f.read_text(encoding="utf-8", errors="replace"))
            metti(Path(d["InstallLocation"]), "Epic Games", str(d.get("DisplayName") or ""))
        except (OSError, ValueError, KeyError):
            continue
    casa = Path(os.path.expanduser("~"))
    for nome in ("Downloads", "Videos", "Pictures", "Music", "Documents"):
        metti(casa / nome, "Your folders")
    for radice in ("Riot Games", "Games", "XboxGames", "GOG Games"):
        base = Path(os.environ.get("SystemDrive", "C:") + "\\") / radice
        for c in sorted(base.iterdir()) if base.is_dir() else ():
            metti(c, "Games")
    fuori = []
    for v in voci.values():
        v["partial"] = time.monotonic() > fine
        if v["partial"]:
            v.update(bytes=0, files=0, problem="")
        else:
            try:
                check_source(v["path"], data_dir)
                v.update(scan(Path(v["path"])))
            except MoveError as e:
                v.update(bytes=0, files=0, problem=str(e))
        if v["partial"] or v["bytes"] >= WORTH:
            fuori.append(v)
    return sorted(fuori, key=lambda v: -v["bytes"])


# ---------- moving ----------

def _registry_file(data_dir: Path) -> Path:
    return Path(data_dir) / "moved.json"


def moved(data_dir: Path) -> List[dict]:
    try:
        d = json.loads(_registry_file(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    fuori = []
    for v in d if isinstance(d, list) else []:
        v["linked"] = is_link(v.get("from", "")) and _norm(v["from"]) == _norm(v.get("to", ""))
        fuori.append(v)
    return fuori


def _write_moved(data_dir: Path, voci: List[dict]) -> None:
    f = _registry_file(data_dir)
    nuovo = f.with_suffix(".tmp")
    nuovo.write_text(json.dumps([{k: v[k] for k in ("id", "from", "to", "bytes", "files", "access", "date") if k in v} for v in voci], ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(nuovo, f)


def container(cartella: Path) -> None:
    """The folder that holds what was moved to a disk. Out of Program Files everyone could change a program that an
    administrator starts later, so only administrators write here; every folder inside keeps the permissions it had."""
    try:
        acl.new_folder(cartella, "(A;;0x1200a9;;;S-1-5-32-545)")  # the others may go through it
    except FileExistsError:
        pass
    if is_link(cartella) or not cartella.is_dir() or acl.open_to_others(cartella):
        raise MoveError(f"{cartella} was not made by this console: rename it, then try again.")


def check_disk(sorgente: Path, radice: Path) -> None:
    """A program goes only where nobody but an administrator can swap its folder."""
    e = os.environ
    protette = [_norm(e[k]) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramData") if e.get(k)]
    if any(_inside(_norm(sorgente), p) for p in protette) and acl.open_to_others(radice, acl.REPLACE):
        raise MoveError(f"Every user of this PC can change the folders of {radice}: a program moved there would no longer be safe. Move a folder of yours instead.")


def same_access(da: Path, a: Path, radice: str) -> None:
    """Everything in the copy opens to whoever could open the original, no more. The copy is closed until here: what is
    inside comes first and the folder itself last, so nobody enters while there is still something to do."""
    elenco, pila = [""], [""]
    while pila:
        rel = pila.pop()
        for v in os.scandir(da / rel):
            elenco.append(os.path.join(rel, v.name))
            if v.is_dir(follow_symlinks=False):
                pila.append(elenco[-1])
    for rel in reversed(elenco):
        acl.set_list(a / rel, acl.sddl(da / rel) if rel else radice)


def junction(link: str, bersaglio: str) -> None:
    import _winapi
    _winapi.CreateJunction(bersaglio, link)


def compare(a: Path, b: Path) -> str:
    """The first difference between two folders (names, sizes, dates), or nothing."""
    pila = [""]
    while pila:
        rel = pila.pop()
        uno = {v.name.lower(): v for v in os.scandir(a / rel)}
        due = {v.name.lower(): v for v in os.scandir(b / rel)}
        if set(uno) != set(due):
            return os.path.join(rel, sorted(set(uno) ^ set(due))[0])
        for k, v in uno.items():
            if is_link(v.path) or is_link(due[k].path):
                return os.path.join(rel, v.name)
            if v.is_dir(follow_symlinks=False):
                pila.append(os.path.join(rel, v.name))
            else:
                s, t = v.stat(follow_symlinks=False), due[k].stat(follow_symlinks=False)
                if s.st_size != t.st_size or abs(s.st_mtime - t.st_mtime) > 2:
                    return os.path.join(rel, v.name)
    return ""


def _robocopy(da: Path, a: Path, ferma: threading.Event) -> None:
    p = subprocess.Popen(["robocopy", str(da), str(a), "/E", "/COPY:DAT", "/DCOPY:DAT", "/XJ", "/R:1", "/W:1", "/MT:16", "/NFL", "/NDL", "/NP", "/NJH", "/NJS"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    uscita: List[bytes] = []

    def leggi() -> None:
        if p.stdout:
            with p.stdout:
                uscita.append(p.stdout.read())
    lettore = threading.Thread(target=leggi, daemon=True)
    lettore.start()
    while p.poll() is None:
        if ferma.wait(0.5):
            p.terminate()
            p.wait(20)
            lettore.join(5)
            raise MoveError("Stopped: the folder is where it was.")
    lettore.join(10)
    if p.returncode >= 8:
        righe = b"".join(uscita).decode("oem", "replace").strip().splitlines()
        raise MoveError("The copy failed: " + (righe[-1].strip()[:200] if righe else f"robocopy {p.returncode}"))


def _delete(cartella: Path) -> List[str]:
    """Deletes a folder already copied and compared; files in use stay and are listed."""
    rimasti: List[str] = []

    def riprova(funzione, percorso, _):
        try:
            os.chmod(percorso, stat.S_IWRITE)
            funzione(percorso)
        except OSError:
            rimasti.append(str(percorso))
    shutil.rmtree(cartella, onerror=riprova)
    return rimasti


class Mover:
    """One move at a time, in the background; the page follows `status`."""

    def __init__(self, data_dir: Path, copy: Callable[[Path, Path, threading.Event], None] = _robocopy, volume: Callable[[str], Tuple[int, str]] = _volume,
                 inside: Callable[[Path], List[str]] = running_inside, park: Callable[[Path], Path] = lambda p: Path(p.anchor) / COPY_FOLDER):
        self.data_dir, self._copy, self._volume, self._inside, self._park = Path(data_dir), copy, volume, inside, park
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.state: dict = {"active": False}

    def status(self) -> dict:
        s = dict(self.state)
        if s.get("active") and s.get("step") == "copy" and s.get("target"):
            try:
                fatti = max(0, s["free_at_start"] - shutil.disk_usage(Path(s["target"]).anchor).free)
                s["percent"] = min(99, round(100 * fatti / max(1, s["bytes"])))
                passati = time.time() - s["started"]
                if s["percent"] >= 3:
                    s["left"] = round(passati * (100 - s["percent"]) / s["percent"])
            except OSError:
                pass
        return s

    def stop(self) -> dict:
        self._stop.set()
        return self.status()

    def check(self, percorso: str, lettera: str) -> dict:
        """Everything that can be said before moving: size, room, programs to close."""
        p = check_source(percorso, self.data_dir)
        lettera = (lettera or "").strip(":\\").upper()
        if not re.fullmatch(r"[A-Z]", lettera):
            raise MoveError("Choose the disk where the folder goes.")
        if p.drive.upper() == lettera + ":":
            raise MoveError("The folder is already on that disk.")
        tipo, sistema = self._volume(lettera)
        if tipo != 3:
            raise MoveError("Choose a disk inside the PC: on a USB or network disk the folder would disappear when it is unplugged.")
        if sistema.upper() != "NTFS":
            raise MoveError(f"The disk must be NTFS (this one is {sistema or 'not readable'}).")
        d = scan(p)
        if d["problem"]:
            raise MoveError(d["problem"])
        libero = shutil.disk_usage(lettera + ":\\").free
        if libero < d["bytes"] + SPARE:
            raise MoveError(f"There is not enough room on {lettera}: {d['bytes'] / GB:.1f} GB to move, {libero / GB:.1f} GB free (5 GB must stay free).")
        check_disk(p, Path(lettera + ":\\"))
        return dict(d, path=str(p), disk=lettera, target=str(Path(lettera + ":\\") / COPY_FOLDER / p.name), running=self._inside(p))

    def start(self, percorso: str, lettera: str, on_done: Optional[Callable[[dict], None]] = None) -> dict:
        c = self.check(percorso, lettera)
        if c["running"]:
            raise MoveError("Close these programs first: " + ", ".join(c["running"][:5]) + ".")
        base = Path(c["target"])
        destinazione = base if not base.exists() else base.with_name(f"{base.name} ({secrets.token_hex(2)})")
        return self._begin(Path(c["path"]), destinazione, c, on_done, back=None)

    def back(self, ident: str, on_done: Optional[Callable[[dict], None]] = None) -> dict:
        voce = next((v for v in moved(self.data_dir) if v["id"] == ident), None)
        if voce is None:
            raise MoveError("This folder is not in the list.")
        if not voce["linked"]:
            raise MoveError("The link is no longer there: nothing was changed.")
        da, a = Path(voce["to"]), Path(voce["from"])
        d = scan(da)
        if d["problem"]:
            raise MoveError(d["problem"])
        if shutil.disk_usage(a.anchor).free < d["bytes"] + SPARE:
            raise MoveError("There is not enough room to move it back.")
        occupati = self._inside(da) + self._inside(a)
        if occupati:
            raise MoveError("Close these programs first: " + ", ".join(sorted(set(occupati))[:5]) + ".")
        return self._begin(da, a, d, on_done, back=voce)

    def _begin(self, da: Path, a: Path, d: dict, on_done, back: Optional[dict]) -> dict:
        with self._lock:
            if self.state.get("active"):
                raise MoveError("Another folder is being moved.")
            self._stop = threading.Event()
            self.state = {"active": True, "step": "copy", "path": str(da), "target": str(a), "bytes": d["bytes"], "files": d["files"], "started": time.time(), "back": bool(back),
                          "free_at_start": shutil.disk_usage(a.anchor).free, "error": "", "left_behind": []}
        threading.Thread(target=self._work, args=(da, a, d, on_done, back), name="wmm-mover", daemon=True).start()
        return self.status()

    @staticmethod
    def _same(uno: Path, due: Path) -> None:
        diverso = compare(uno, due)
        if diverso:
            raise MoveError(f"The copy is different from the original ({diverso}): the folder is where it was.")

    def _work(self, da: Path, a: Path, d: dict, on_done, back: Optional[dict]) -> None:
        s = self.state
        # Going back, the copy is made next to the link and takes its place at the end.
        copia = a.with_name(a.name + ".wmm-" + secrets.token_hex(3)) if back else a
        fatta = creata = False
        try:
            prima = acl.sddl(da)
            if not back and copia.parent == Path(copia.anchor) / COPY_FOLDER:
                container(copia.parent)
            else:
                copia.parent.mkdir(parents=True, exist_ok=True)
            deposito = self._park(da)
            container(deposito)
            with acl.held(da.parent, copia.parent, deposito):
                acl.new_folder(copia)  # new for sure (what is already there is somebody else's) and closed until the end
                creata = True
                with acl.held(copia):
                    self._copy(da, copia, self._stop)
                    s["step"] = "check"
                    self._same(da, copia)
                    if self._stop.is_set():
                        raise MoveError("Stopped: the folder is where it was.")
                    s["step"] = "link"
                    # Under a name that nobody else knows, in a folder that only administrators open: from here on it cannot change.
                    # It fails when a file inside is open: nothing has changed yet.
                    originale = deposito / ("~" + secrets.token_hex(12))
                    os.rename(da, originale)
                    try:
                        problema = scan(originale)["problem"]
                        if problema:
                            raise MoveError(problema)
                        self._same(originale, copia)
                        same_access(originale, copia, acl.renewed(back["access"], a) if back and back.get("access") else acl.explicit(prima))
                        if not back:
                            junction(str(da), str(a))
                            if _norm(da) != _norm(a) or not os.path.isdir(da):
                                raise OSError("the link does not work")
                    except (MoveError, OSError):
                        if not back and is_link(da):
                            os.rmdir(da)
                        os.rename(originale, da)
                        raise
                if back:
                    try:
                        os.rmdir(a)  # the link only: what it points to is not touched
                        os.rename(copia, a)
                    except OSError:
                        os.rename(originale, da)
                        if not os.path.lexists(a):
                            junction(str(a), str(da))
                        raise
                fatta = True
            voci = [v for v in moved(self.data_dir) if not back or v["id"] != back["id"]]
            if not back:
                voci.append({"id": secrets.token_hex(4), "from": str(da), "to": str(a), "bytes": d["bytes"], "files": d["files"], "access": prima, "date": datetime.now().isoformat(timespec="seconds")})
            _write_moved(self.data_dir, voci)
            s["step"] = "clean"
            s["left_behind"] = _delete(originale)[:5]
            for vuota in {deposito, da.parent if back else deposito}:
                if vuota.name == COPY_FOLDER and not any(vuota.iterdir()):
                    vuota.rmdir()
            s["step"] = "done"
        except (MoveError, OSError, subprocess.SubprocessError) as errore:
            s["error"] = str(errore) if isinstance(errore, MoveError) else ("A program is using a file of this folder: close it and try again. The folder is where it was."
                                                                            if getattr(errore, "winerror", 0) in (5, 32) else str(errore)[:300])
            if creata and not fatta and copia.is_dir() and not is_link(copia):
                _delete(copia)  # the unfinished copy, made by this move
        finally:
            s["active"] = False
            s["seconds"] = round(time.time() - s["started"])
            if on_done:
                on_done(dict(s))
