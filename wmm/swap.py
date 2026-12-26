"""Replaces the program files as a whole, or not at all (2.18).

Two users:
- installer.copy_program, for start_wmm.bat and --install: replace() then forget();
- the update from the console: a program cannot replace itself while it runs, so the updater copies this file to
  dati\\updates\\run and starts it on its own with a plan. It waits for the console to close, copies the databases, swaps
  the program, starts the new version and asks it who it is. No answer, or another version: everything goes back as it
  was, databases included, and the old version starts again. The outcome is written for the console to show.

The swap itself is two renames, so there is no moment in which the program is half copied. Only the standard library,
and nothing from the package: this file must run while the package is being replaced."""
from __future__ import annotations

import ctypes
import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Sequence

PACKAGE = "wmm"
FILES = ("wmm.py", "ottimizza_pc.py", "start_wmm.bat")
NEW, OLD = "wmm.new", "wmm.old"
OLD_FILES = "_files"
RESTRICTED = ("tls",)  # folders of dati with permissions of their own (wmm/agent/tlsutil.py)
DATABASES = ("wmm.db", "accounts.db", "central.db")
START_SECONDS = 120
CLOSE_SECONDS = 60
CREATE_NO_WINDOW, CREATE_NEW_CONSOLE = 0x08000000, 0x00000010


class SwapError(OSError):
    """The program could not be replaced; it is as it was before."""


def _retry(azione: Callable[[], object], secondi: float = 10.0) -> None:
    """Antivirus and indexing hold new files for a moment: try again before giving up."""
    fine = time.monotonic() + secondi
    while True:
        try:
            azione()
            return
        except OSError:
            if time.monotonic() > fine:
                raise
            time.sleep(0.3)


def _remove(cartella: Path) -> None:
    if cartella.exists():
        _retry(lambda: shutil.rmtree(cartella))


def replace(source: Path, target: Path, wait: float = 10.0) -> Path:
    """Puts the program of `source` in `target`. The previous one stays in target\\wmm.old until forget() or undo()."""
    source, target = Path(source), Path(target)
    nuovo, vecchio, attuale = target / NEW, target / OLD, target / PACKAGE
    if not (source / PACKAGE / "__init__.py").is_file() or not (source / "wmm.py").is_file():
        raise SwapError("the new version is not complete")
    if vecchio.exists() and not attuale.exists():
        _retry(lambda: os.replace(vecchio, attuale), wait)  # an earlier swap was cut off: the old program first
    _remove(nuovo)
    _remove(vecchio)
    try:
        # Everything slow happens beside the program, which keeps working.
        shutil.copytree(source / PACKAGE, nuovo, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (nuovo / OLD_FILES).mkdir()
        for nome in FILES:
            shutil.copy2(source / nome, nuovo / OLD_FILES / nome)
        if attuale.exists():
            _retry(lambda: os.replace(attuale, vecchio), wait)
            (vecchio / OLD_FILES).mkdir(exist_ok=True)
            for nome in FILES:
                if (target / nome).is_file():
                    shutil.copy2(target / nome, vecchio / OLD_FILES / nome)
        _retry(lambda: os.replace(nuovo, attuale), wait)
        for nome in FILES:
            _retry(lambda n=nome: os.replace(attuale / OLD_FILES / n, target / n), wait)  # type: ignore[misc]
        shutil.rmtree(attuale / OLD_FILES, ignore_errors=True)
    except OSError as errore:
        undo(target)
        shutil.rmtree(nuovo, ignore_errors=True)
        raise SwapError(f"the program files could not be replaced ({errore}): the previous version is still there") from None
    return vecchio


def undo(target: Path) -> bool:
    """Puts the previous program back. False when there is none."""
    target = Path(target)
    vecchio, attuale = target / OLD, target / PACKAGE
    if not vecchio.exists():
        return False
    _remove(attuale)
    for nome in FILES:
        if (vecchio / OLD_FILES / nome).is_file():
            shutil.copy2(vecchio / OLD_FILES / nome, target / nome)
    shutil.rmtree(vecchio / OLD_FILES, ignore_errors=True)
    _retry(lambda: os.replace(vecchio, attuale))
    return True


def forget(target: Path) -> None:
    shutil.rmtree(Path(target) / OLD, ignore_errors=True)


def protect(target: Path) -> bool:
    """Ownership to Administrators and the inherited permissions of Program Files (only administrators can write): what
    lives there runs as SYSTEM. dati\\tls is left alone: its permissions are tighter than the inherited ones, because
    standard users can read Program Files and there is a private key in it."""
    target = Path(target)
    dati = target / "dati"
    interi = [target / PACKAGE] + ([p for p in dati.iterdir() if p.name.lower() not in RESTRICTED] if dati.is_dir() else [])
    singoli = [target, dati] + [p for p in target.iterdir() if p.is_file()]
    fatto = True
    for percorso, sotto in [(p, True) for p in interi] + [(p, False) for p in singoli]:
        if not percorso.exists():
            continue
        for opzioni in (["/setowner", "*S-1-5-32-544"], ["/reset"]):
            fatto = subprocess.run(["icacls", str(percorso), *opzioni, *(["/T"] if sotto else []), "/C", "/Q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW).returncode == 0 and fatto
    return fatto


def keep_previous(target: Path, folder: Path, version: str) -> None:
    """Moves the replaced program to `folder`, laid out like a package, to go back to it later."""
    vecchio = Path(target) / OLD
    if not vecchio.exists():
        return
    folder = Path(folder)
    _remove(folder)
    folder.mkdir(parents=True)
    for nome in FILES:
        if (vecchio / OLD_FILES / nome).is_file():
            shutil.copy2(vecchio / OLD_FILES / nome, folder / nome)
    shutil.rmtree(vecchio / OLD_FILES, ignore_errors=True)
    shutil.copytree(vecchio, folder / PACKAGE)
    shutil.rmtree(vecchio, ignore_errors=True)
    (folder / "previous.json").write_text(json.dumps({"version": version, "date": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")


# ---------- databases ----------

def copy_databases(data_dir: Path, folder: Path) -> List[str]:
    """The console is closed: the files and their write-ahead logs are copied as they are."""
    _remove(folder)
    folder.mkdir(parents=True)
    copiati = []
    for nome in DATABASES:
        for file in (nome, nome + "-wal", nome + "-shm"):
            if (data_dir / file).is_file():
                shutil.copy2(data_dir / file, folder / file)
                copiati.append(file)
    return copiati


def restore_databases(data_dir: Path, folder: Path) -> None:
    if not folder.is_dir():
        return
    for nome in DATABASES:
        if not (folder / nome).is_file():
            continue
        for file in (nome, nome + "-wal", nome + "-shm"):
            if (folder / file).is_file():
                _retry(lambda f=file: shutil.copy2(folder / f, data_dir / f))  # type: ignore[misc]
            elif (data_dir / file).is_file():
                _retry(lambda f=file: (data_dir / f).unlink())  # type: ignore[misc]


# ---------- the plan, run on its own ----------

def wait_closed(pid: int, seconds: float = CLOSE_SECONDS) -> bool:
    """True when the process has ended (or never existed)."""
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    k32.CloseHandle.argtypes = (ctypes.c_void_p,)
    maniglia = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
    if not maniglia:
        return True
    try:
        return k32.WaitForSingleObject(maniglia, int(seconds * 1000)) == 0
    finally:
        k32.CloseHandle(maniglia)


def answering(port: int) -> Optional[str]:
    """The version of the console that answers on the port, or None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/agent/info", timeout=5) as risposta:
            return str(json.loads(risposta.read(65536).decode("utf-8")).get("version") or "")
    except (OSError, ValueError):
        return None


def proves(port: int, key: str) -> bool:
    """Does the console on the port know the key it was given? (see Agent.proof)"""
    nonce = secrets.token_hex(16)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/agent/proof?nonce={nonce}", timeout=5) as risposta:
            prova = str(json.loads(risposta.read(4096).decode("utf-8")).get("proof") or "")
    except (OSError, ValueError):
        return False
    return hmac.compare_digest(prova, hmac.new(key.encode(), b"wmm-proof:" + nonce.encode(), "sha256").hexdigest())


OWNER_SCRIPT = ("$c = Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Where-Object LocalAddress -in '127.0.0.1','0.0.0.0' | "
                "Select-Object -First 1; if ($c) {{ $p = Get-CimInstance Win32_Process -Filter \"ProcessId=$($c.OwningProcess)\"; "
                "\"$($p.ProcessId) $($p.ParentProcessId) $((Invoke-CimMethod -InputObject $p -MethodName GetOwnerSid).Sid)\" }}")


def listener(port: int) -> List[str]:
    """[process, its parent, SID of its user] of the program that listens on the port."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", OWNER_SCRIPT.format(port=int(port))], capture_output=True, text=True,
                           timeout=60, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    return r.stdout.split()


class Console:
    """The console being started: directly, or through the task of the background agent."""

    def __init__(self, plan: dict):
        self.plan = plan
        self.process: Optional[subprocess.Popen] = None

    def start(self) -> None:
        if self.plan.get("task"):
            subprocess.run(["schtasks", "/Run", "/TN", self.plan["task"]], capture_output=True, timeout=60, creationflags=CREATE_NO_WINDOW)
            return
        comando = [self.plan["python"], str(Path(self.plan["target"]) / "wmm.py"), *self.plan["args"]]
        self.process = subprocess.Popen(comando, cwd=self.plan["target"], creationflags=CREATE_NO_WINDOW if "--hidden" in self.plan["args"] else CREATE_NEW_CONSOLE)

    def stop(self) -> None:
        if self.plan.get("task"):
            subprocess.run(["schtasks", "/End", "/TN", self.plan["task"]], capture_output=True, timeout=60, creationflags=CREATE_NO_WINDOW)
        elif self.process is not None and self.process.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
            try:
                self.process.wait(15)
            except subprocess.TimeoutExpired:
                pass

    def ready(self, version: str, seconds: float) -> str:
        """Empty when the expected version answers; otherwise what went wrong."""
        fine = time.monotonic() + seconds
        vista: Optional[str] = None
        while time.monotonic() < fine:
            if self.process is not None and self.process.poll() is not None:
                return f"it closed right after starting (code {self.process.returncode})"
            vista = answering(self.plan["port"])
            if vista == version:
                return "" if self.is_ours() else "another program answered on its port"
            time.sleep(1)
        return f"version {vista} answered instead" if vista else "it did not answer in time"

    def is_ours(self) -> bool:
        """Anyone can answer with a version number: the console proves that it knows the key only it was given. Versions
        before 2.18 cannot, and the background agent has no key: there Windows says which process is listening."""
        if self.process is None:
            return listener(self.plan["port"])[2:] == ["S-1-5-18"]  # its task runs as SYSTEM
        chiave = os.environ.get("WMM_NEXT_KEY", "")
        if chiave and proves(self.plan["port"], chiave):
            return True
        return str(self.process.pid) in listener(self.plan["port"])[:2]


def run(plan: dict, console: Optional[Console] = None, closed: Callable[[int], bool] = wait_closed, seconds: float = START_SECONDS) -> dict:
    """Carries out the plan and returns the outcome: done, rolled_back or not_started."""
    console = console or Console(plan)
    target, dati, lavoro = Path(plan["target"]), Path(plan["data_dir"]), Path(plan["work"])
    esito = {"status": "not_started", "from": plan["from"], "to": plan["version"], "reason": ""}
    if not closed(plan["pid"]):
        esito["reason"] = "the console did not close"
        return esito
    copie = lavoro / "databases"
    try:
        copy_databases(dati, copie)
        replace(Path(plan["source"]), target)
    except OSError as errore:
        esito["reason"] = str(errore)
        console.start()  # nothing changed: the same version again
        return esito
    problema = ""
    try:
        if plan.get("protect") and not protect(target):
            raise OSError("the permissions of the program folder could not be restored")
        console.start()
        problema = console.ready(plan["version"], seconds)
    except (OSError, subprocess.SubprocessError) as errore:
        problema = str(errore)
    if not problema:
        esito["status"] = "done"
        try:
            keep_previous(target, Path(plan["previous"]), plan["from"])
        except OSError as errore:
            esito["reason"] = f"the previous version could not be kept: {errore}"
        return esito
    console.stop()
    esito["reason"] = f"version {plan['version']} did not start: {problema}"
    undo(target)
    restore_databases(dati, copie)
    if plan.get("protect"):
        protect(target)
    esito["status"] = "rolled_back"
    console.start()
    return esito


def main(argomenti: Optional[Sequence[str]] = None) -> int:
    percorso = Path((argomenti if argomenti is not None else sys.argv[1:])[0])
    plan = json.loads(percorso.read_text(encoding="utf-8"))
    try:
        esito = run(plan)
    except Exception as errore:  # noqa: BLE001 - the outcome must always be written
        esito = {"status": "failed", "from": plan.get("from"), "to": plan.get("version"), "reason": f"{type(errore).__name__}: {errore}"}
    esito["at"] = datetime.now().isoformat(timespec="seconds")
    Path(plan["result"]).write_text(json.dumps(esito), encoding="utf-8")
    return 0 if esito["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
