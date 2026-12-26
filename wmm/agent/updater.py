"""Program updates from the GitHub releases of the project. A release carries the program as a zip and a SHA256SUMS
file (built by .github/workflows/release.yml); an update is installed only when the zip matches its checksum, has no
path outside its folder and really is the announced version. Data (dati) is never touched.

2.11: a copy installed with the MSI (Group Policy, Intune) is updated with the MSI of the release, so Windows Installer
keeps knowing what is installed (repair, uninstall, inventory). The MSI must match SHA256SUMS too; when it carries a
signature, the signature must be valid. Windows Installer replaces the files and the console restarts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import wmm
from wmm import installer, swap

REPO = "mrbot0/WMMS"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_HOSTS = ("https://github.com/", "https://objects.githubusercontent.com/", "https://api.github.com/")
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_MSI_BYTES = 120 * 1024 * 1024
MSI_KEY = r"SOFTWARE\Windows Maintenance Manager"  # written by packaging/wmm.wxs
TIMEOUT = 30


class UpdateError(RuntimeError):
    """The update cannot be checked or installed; nothing was changed."""


def version_tuple(testo: str) -> Tuple[int, ...]:
    trovato = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (testo or "").strip())
    if not trovato:
        raise UpdateError(f"not a version: {testo!r}")
    return tuple(int(x) for x in trovato.groups())


def _get(url: str, limite: int, accept: str = "application/octet-stream") -> bytes:
    if not url.startswith(ALLOWED_HOSTS):
        raise UpdateError(f"refused download address: {url}")
    richiesta = urllib.request.Request(url, headers={"User-Agent": f"WindowsMaintenanceManager/{wmm.VERSION}", "Accept": accept})
    with urllib.request.urlopen(richiesta, timeout=TIMEOUT) as risposta:
        dati = risposta.read(limite + 1)
    if len(dati) > limite:
        raise UpdateError("the download is larger than expected")
    return dati


def parse_release(dati: dict) -> dict:
    """The fields of a GitHub release the updater needs."""
    versione = ".".join(map(str, version_tuple(str(dati.get("tag_name") or ""))))
    nome_zip = f"WindowsMaintenanceManager-{versione}.zip"
    nome_msi = f"WindowsMaintenanceManager-{versione}.msi"
    zip_url = sums_url = msi_url = None
    for asset in dati.get("assets") or []:
        nome, url = str(asset.get("name") or ""), str(asset.get("browser_download_url") or "")
        if nome == nome_zip:
            zip_url = url
        elif nome == nome_msi:
            msi_url = url
        elif nome == "SHA256SUMS.txt":
            sums_url = url
    return {"version": versione, "notes": str(dati.get("body") or "")[:4000], "published": str(dati.get("published_at") or ""),
            "page": str(dati.get("html_url") or ""), "zip_url": zip_url, "sums_url": sums_url, "zip_name": nome_zip,
            "msi_url": msi_url, "msi_name": nome_msi}


def check(attuale: str = wmm.VERSION) -> dict:
    """Is there a newer release? {available, current, latest, ...}; a project without releases is not an error."""
    try:
        dati = json.loads(_get(LATEST_URL, 1024 * 1024, "application/vnd.github+json").decode("utf-8"))
    except urllib.error.HTTPError as errore:
        if errore.code == 404:
            return {"available": False, "current": attuale, "latest": None, "reason": "The project has no release yet."}
        if errore.code in (403, 429):  # 60 questions an hour for each connection, shared by everyone behind it: nothing is broken
            return {"available": False, "current": attuale, "latest": None, "reason": "GitHub answers only a few questions per hour: try again later."}
        raise UpdateError(f"GitHub answered {errore.code}") from None
    except (OSError, ValueError) as errore:
        raise UpdateError(f"GitHub could not be reached: {errore}") from None
    rilascio = parse_release(dati)
    nuova = version_tuple(rilascio["version"]) > version_tuple(attuale)
    pronta = bool(rilascio["zip_url"] and rilascio["sums_url"])
    return dict(rilascio, available=nuova and pronta, current=attuale, latest=rilascio["version"],
                reason="" if pronta or not nuova else "The release has no program package and checksum yet.")


def expected_hash(sums: str, nome: str) -> str:
    for riga in sums.splitlines():
        parti = riga.strip().split()
        if len(parti) == 2 and parti[1].lstrip("*") == nome and re.fullmatch(r"[0-9a-fA-F]{64}", parti[0]):
            return parti[0].lower()
    raise UpdateError(f"{nome} is not listed in SHA256SUMS.txt")


def safe_extract(archivio: Path, cartella: Path) -> Path:
    """Extracts the zip, refusing any entry that would land outside the folder; returns the program root inside it."""
    cartella = cartella.resolve()
    shutil.rmtree(cartella, ignore_errors=True)
    cartella.mkdir(parents=True)
    with zipfile.ZipFile(archivio) as zf:
        for voce in zf.infolist():
            destinazione = (cartella / voce.filename).resolve()
            if cartella not in destinazione.parents and destinazione != cartella:
                raise UpdateError(f"the package contains a path outside its folder: {voce.filename}")
        zf.extractall(cartella)
    radici = [p.parent for p in cartella.rglob("wmm.py") if (p.parent / "wmm" / "__init__.py").exists()]
    if len(radici) != 1:
        raise UpdateError("the package does not contain the program")
    return radici[0]


def packaged_version(radice: Path) -> str:
    trovato = re.search(r'^VERSION = "([\d.]+)"', (radice / "wmm" / "__init__.py").read_text(encoding="utf-8"), re.M)
    if not trovato:
        raise UpdateError("the package has no version")
    return trovato.group(1)


def msi_installed() -> bool:
    """The program was installed by the MSI (per machine, Program Files)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, MSI_KEY) as k:
            return bool(winreg.QueryValueEx(k, "Installed")[0])
    except (OSError, ImportError):
        return False


def signature_status(percorso: Path, runner=subprocess.run) -> str:
    """Valid, NotSigned or the reason it is not valid (Authenticode, read by Windows)."""
    comando = ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"(Get-AuthenticodeSignature -LiteralPath '{percorso}').Status.ToString()"]
    try:
        r = runner(comando, capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        return f"unknown ({e})"
    return (r.stdout or "").strip() or "unknown"


def install_msi(rilascio: dict, data_dir: Path, runner=subprocess.run, launcher=subprocess.Popen) -> Dict[str, object]:
    """Downloads and checks the MSI, then hands it to Windows Installer (silent, no restart of the PC)."""
    if not rilascio.get("msi_url") or not rilascio.get("sums_url"):
        raise UpdateError("the release has no MSI package and checksum")
    cartella = Path(data_dir) / "updates"
    cartella.mkdir(parents=True, exist_ok=True)
    pacchetto = _get(rilascio["msi_url"], MAX_MSI_BYTES)
    atteso = expected_hash(_get(rilascio["sums_url"], 64 * 1024).decode("utf-8", "replace"), rilascio["msi_name"])
    trovato = hashlib.sha256(pacchetto).hexdigest()
    if trovato != atteso:
        raise UpdateError("the downloaded MSI does not match its checksum: nothing was installed")
    msi = cartella / rilascio["msi_name"]
    msi.write_bytes(pacchetto)
    firma = signature_status(msi, runner)
    if firma not in ("Valid", "NotSigned"):
        raise UpdateError(f"the signature of the MSI is not valid ({firma}): nothing was installed")
    registro = cartella / f"msi-{rilascio['version']}.log"
    launcher(["msiexec", "/i", str(msi), "/qn", "/norestart", "/l*v", str(registro)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"installed": rilascio["version"], "sha256": trovato, "method": "msi", "signature": firma, "log": str(registro)}


def prepare(rilascio: dict, data_dir: Path) -> Tuple[Path, str]:
    """Downloads and checks a release; returns its unpacked folder, in the updates folder, and its checksum."""
    if not rilascio.get("zip_url") or not rilascio.get("sums_url"):
        raise UpdateError("the release has no program package and checksum")
    cartella = Path(data_dir) / "updates"
    cartella.mkdir(parents=True, exist_ok=True)
    pacchetto = _get(rilascio["zip_url"], MAX_ZIP_BYTES)
    atteso = expected_hash(_get(rilascio["sums_url"], 64 * 1024).decode("utf-8", "replace"), rilascio["zip_name"])
    trovato = hashlib.sha256(pacchetto).hexdigest()
    if trovato != atteso:
        raise UpdateError("the downloaded package does not match its checksum: nothing was installed")
    archivio = cartella / rilascio["zip_name"]
    archivio.write_bytes(pacchetto)
    radice = safe_extract(archivio, cartella / rilascio["version"])
    if packaged_version(radice) != rilascio["version"]:
        raise UpdateError("the package is not the announced version: nothing was installed")
    return radice, trovato


def install(rilascio: dict, data_dir: Path, target: Path) -> Dict[str, object]:
    """Installs a release in a folder where the program is not running."""
    radice, trovato = prepare(rilascio, data_dir)
    return dict(installer.copy_program(radice, Path(target)), installed=rilascio["version"], sha256=trovato)


# ---------- the update of the running console (2.18) ----------

def folder(data_dir: Path) -> Path:
    return Path(data_dir) / "updates"


def previous(data_dir: Path) -> Optional[dict]:
    """The version that was here before, when it can come back."""
    cartella = folder(data_dir) / "previous"
    try:
        dati = json.loads((cartella / "previous.json").read_text(encoding="utf-8"))
        version_tuple(dati["version"])
    except (OSError, ValueError, KeyError, UpdateError):
        return None
    return dati if (cartella / "wmm" / "__init__.py").is_file() else None


def last_result(data_dir: Path) -> Optional[dict]:
    try:
        dati = json.loads((folder(data_dir) / "result.json").read_text(encoding="utf-8"))
        return dati if isinstance(dati, dict) else None
    except (OSError, ValueError):
        return None


def refusal(root: Path = wmm.ROOT) -> str:
    """Why this copy cannot update itself; empty when it can."""
    if (Path(root) / ".git").exists():
        return "This copy is the project folder: update it with git, then start start_wmm.bat to update the installed copy."
    return ""


def trial(radice: Path, versione: str, python: str = sys.executable, runner=subprocess.run) -> None:
    """Loads the new version with the Python of this PC before anything is touched."""
    codice = "import sys; sys.path.insert(0, sys.argv[1]); import wmm.server.api; import wmm; print(wmm.VERSION)"
    try:
        r = runner([python, "-I", "-c", codice, str(radice)], capture_output=True, text=True, timeout=120, cwd=str(radice),
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as errore:
        raise UpdateError(f"the new version could not be tried: {errore}. Nothing was changed") from None
    if r.returncode != 0 or (r.stdout or "").strip().splitlines()[-1:] != [versione]:
        ultima = ((r.stderr or "").strip().splitlines() or ["no message"])[-1]
        raise UpdateError(f"the new version does not work with the Python of this PC ({ultima[:200]}). Nothing was changed")


def restart_arguments(argv: Sequence[str], port: int) -> List[str]:
    """The options the console was started with, without the ones of a first start."""
    tenuti, salta = [], False
    for a in argv:
        if salta:
            salta = False
            continue
        if a in ("--port", "--target"):
            salta = True
        elif a not in ("--auto-install", "--install", "--no-browser", "--wait-port", "--pause") and not a.startswith("--port="):
            tenuti.append(a)
    return tenuti + ["--port", str(port), "--no-browser", "--wait-port"]


def launch(radice: Path, versione: str, data_dir: Path, port: int, argv: Sequence[str], root: Path = wmm.ROOT, launcher=subprocess.Popen) -> dict:
    """Starts the separate program that waits for this console to close and swaps the files (wmm/swap.py).
    The key of the new console is new. It travels in two ways only: to the page, in this answer, and to the console
    through its environment; never on disk. The page uses it after the console has proved to know it. The background
    agent starts from its task and cannot receive it: there the page connects again as the first time."""
    base = folder(data_dir)
    lavoro = base / "run"
    lavoro.mkdir(parents=True, exist_ok=True)
    aiuto = lavoro / "swap.py"
    shutil.copy2(Path(swap.__file__), aiuto)
    from . import service
    piano = {"target": str(root), "source": str(radice), "data_dir": str(data_dir), "work": str(lavoro), "previous": str(base / "previous"),
             "result": str(base / "result.json"), "from": wmm.VERSION, "version": versione, "pid": os.getpid(), "port": port, "python": sys.executable,
             "args": restart_arguments(argv, port), "task": service.TASK if "--background" in argv else "",
             "protect": Path(root).resolve() == installer.default_target(os.environ).resolve()}
    (lavoro / "plan.json").write_text(json.dumps(piano, indent=1), encoding="utf-8")
    (base / "result.json").unlink(missing_ok=True)
    chiave = secrets.token_hex(16)
    ambiente = dict(os.environ, WMM_NEXT_KEY=chiave)
    launcher([sys.executable, "-I", str(aiuto), str(lavoro / "plan.json")], cwd=str(lavoro), env=ambiente, close_fds=True, stdin=subprocess.DEVNULL,
             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"restart": True, "from": wmm.VERSION, "installed": versione, "next_key": "" if piano["task"] else chiave}


def go_back(data_dir: Path) -> Tuple[Path, str]:
    """A copy of the previous version, ready to be the source of a swap (which then keeps the current one as previous)."""
    prima = previous(data_dir)
    if prima is None:
        raise UpdateError("there is no previous version to go back to")
    copia = folder(data_dir) / "back"
    shutil.rmtree(copia, ignore_errors=True)
    shutil.copytree(folder(data_dir) / "previous", copia)
    return copia, prima["version"]
