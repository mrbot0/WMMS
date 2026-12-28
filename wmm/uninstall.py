"""Removes the program, whatever put it on the PC (2.29). Four cases (`kind`):

- "setup": the setup left its own uninstaller, unins000.exe;
- "msi": Windows Installer removes it;
- "copy": the copy in Program Files made by start_wmm.bat or by Fix automatically. Before 2.29 nothing could remove it: now
  it is in the list of Windows > Installed apps, and this module is its uninstaller;
- "folder": any other folder, the project included. Nothing is installed, so nothing is removed: its console may stand
  next to an installed one, whose schedules are not its business.

All of them take away what the console registered in Windows (setup.remove). The data folder (dati) stays unless the
person asks to delete it, and the changes made to Windows stay as they are."""
from __future__ import annotations

import ctypes
import os
import shutil
import stat
import subprocess
import sys
import winreg
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Union

from . import APP_NAME, VERSION, installer, runtime, setup, swap
from .agent import scheduler, updater

HIVE = winreg.HKEY_LOCAL_MACHINE
LIST = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"  # what Windows > Installed apps shows
SETUP = setup.UNINSTALL_KEY.rsplit("\\", 1)[1]
COPY = "WindowsMaintenanceManager"
MSI_FOLDER = "Windows Maintenance Manager"  # INSTALLFOLDER of packaging/wmm.wxs
SITE = f"https://github.com/{updater.REPO}"
DONE, REFUSED, CANCELLED = 0, 1, 2  # with setup.BUSY, the exit codes of wmm.py --uninstall
PATIENCE = 10.0  # an antivirus may hold a file for a moment
NOT_INSTALLED = "This console runs from a folder and is not installed: close it and delete the folder. An installed copy is removed from Windows › Installed apps."


# ---------- who put it there ----------

def _values(name: str) -> Dict[str, object]:
    try:
        with winreg.OpenKey(HIVE, f"{LIST}\\{name}", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}
    except OSError:
        return {}


def _same(a: Union[str, Path], b: Union[str, Path]) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def _setup_uninstaller(root: Path) -> str:
    voce = _values(SETUP)
    exe = str(voce.get("UninstallString") or "").strip().strip('"')
    return exe if voce.get("InstallLocation") and _same(str(voce["InstallLocation"]), root) and os.path.isfile(exe) else ""


def _product_code() -> str:
    """The code Windows Installer knows the program by: it changes with every version."""
    try:
        with winreg.OpenKey(HIVE, LIST, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            nomi = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return ""
    for nome in nomi:
        if nome.startswith("{") and nome.endswith("}"):
            voce = _values(nome)
            if voce.get("DisplayName") == APP_NAME and voce.get("WindowsInstaller") == 1:
                return nome
    return ""


def kind(root: Union[str, Path]) -> str:
    root = Path(root)
    if (root / ".git").exists():
        return "folder"
    if _setup_uninstaller(root):
        return "setup"
    predefinita = installer.default_target(os.environ)
    if _same(root, predefinita.parent / MSI_FOLDER) and updater.msi_installed() and _product_code():
        return "msi"
    return "copy" if _same(root, predefinita) else "folder"


# ---------- the line in Windows > Installed apps ----------

def _entry(root: Path, python: str) -> Dict[str, Union[str, int]]:
    senza_finestra = Path(python).with_name("pythonw.exe")
    comando = subprocess.list2cmdline([str(senza_finestra) if senza_finestra.is_file() else python, "-I", str(root / "wmm.py"), "--uninstall"])
    return {"DisplayName": APP_NAME, "DisplayVersion": VERSION, "Publisher": updater.REPO.split("/")[0], "DisplayIcon": str(root / "wmm" / "wmm.ico"),
            "InstallLocation": str(root), "UninstallString": comando, "QuietUninstallString": comando + " --quiet", "URLInfoAbout": SITE,
            "HelpLink": SITE + "/issues", "NoModify": 1, "NoRepair": 1}


def _size(folder: Path) -> int:
    totale = 0
    for cartella, _, file in os.walk(folder):
        for f in file:
            try:
                totale += os.path.getsize(os.path.join(cartella, f))
            except OSError:
                pass
    return totale


def register(root: Union[str, Path], python: str) -> bool:
    """Keeps the line of a copy made without the setup: its version, and a command that starts with the Python of now. With
    the setup there is already a line, and ours goes. Windows runs that command as administrator: with a Python that others
    can change there is no line at all, until "Fix automatically" gives the program a protected one. True when something was written."""
    root = Path(root)
    tipo = kind(root)
    if tipo == "setup":
        forget()
    if tipo != "copy":
        return False
    if runtime.per_user(python):
        python = runtime.configured(root) or ""
    if not python:
        forget()
        return False
    voluta, attuale = _entry(root, python), _values(COPY)
    if all(attuale.get(n) == v for n, v in voluta.items()):
        return False
    if scheduler.unprotected_paths(scheduler.protected_targets(python, str(root / "wmm.py"))):
        forget()
        return False
    with winreg.CreateKeyEx(HIVE, f"{LIST}\\{COPY}", 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as k:
        for n, v in {**voluta, "EstimatedSize": max(1, _size(root / swap.PACKAGE) // 1024)}.items():
            winreg.SetValueEx(k, n, 0, winreg.REG_DWORD if isinstance(v, int) else winreg.REG_SZ, v)
    return True


def forget() -> None:
    try:
        winreg.DeleteKeyEx(HIVE, f"{LIST}\\{COPY}", winreg.KEY_WOW64_64KEY, 0)
    except OSError:
        pass  # it was not there


# ---------- what the console shows before it asks ----------

def facts(root: Union[str, Path], data_dir: Union[str, Path]) -> dict:
    """What goes and what stays. The programs without internet stay blocked: only the console can unblock them."""
    from .agent import canary, netblock
    tipo = kind(root)
    try:
        senza_rete = [r["name"] for r in netblock.blocked()]
    except OSError:
        senza_rete = []
    return {"kind": tipo, "root": str(root), "data_dir": str(data_dir), "data_size": _size(Path(data_dir)), "decoys": len(canary.state(Path(data_dir))["decoys"]),
            "tasks": [t["name"].rsplit("\\", 1)[1] for t in setup.tasks()] if tipo != "folder" else [], "blocked": senza_rete,
            "refusal": NOT_INSTALLED if tipo == "folder" else ""}


def launch(root: Union[str, Path], delete_data: bool, pid: int) -> None:
    """From the console, which cannot delete itself: another process waits for its end (`pid`) and does the rest."""
    comando = [sys.executable, "-I", str(Path(root) / "wmm.py"), "--uninstall", "--after", str(pid)] + (["--delete-data"] if delete_data else [])
    subprocess.Popen(comando, cwd=_elsewhere(), close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=setup.NO_WINDOW)


# ---------- the removal ----------

def _elsewhere() -> str:
    return os.environ.get("SystemRoot") or os.path.abspath(os.sep)  # a folder in use as the current one cannot be deleted


def _delete(path: Path) -> None:
    try:
        attributi = os.lstat(path).st_file_attributes
    except FileNotFoundError:
        return
    if attributi & stat.FILE_ATTRIBUTE_REPARSE_POINT:  # a link: what it points to is not ours
        os.rmdir(path) if attributi & stat.FILE_ATTRIBUTE_DIRECTORY else os.unlink(path)
    elif not attributi & stat.FILE_ATTRIBUTE_DIRECTORY:
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)
    else:
        try:
            shutil.rmtree(path)
        except PermissionError:  # read-only files: only the ones of this folder, os.walk does not follow links
            for cartella, _, file in os.walk(path):
                for f in file:
                    try:
                        os.chmod(os.path.join(cartella, f), stat.S_IWRITE)
                    except OSError:
                        pass
            shutil.rmtree(path)


def erase(root: Union[str, Path], delete_data: bool) -> List[str]:
    """Deletes the program, by name: whatever else is in the folder stays. Returns what could not be deleted."""
    root, rimasti = Path(root), []
    for nome in (*swap.FILES, runtime.PYTHON_FILE, swap.PACKAGE, swap.NEW, swap.OLD, "__pycache__", *([installer.DATA] if delete_data else [])):
        try:
            swap._retry(lambda n=nome: _delete(root / n), PATIENCE)  # type: ignore[misc]
        except OSError:
            rimasti.append(str(root / nome))
    try:
        root.rmdir()
    except OSError:
        pass  # the data, or something that somebody else put there
    return rimasti


def close(pid: int) -> None:
    """The console said it closes: after half a minute it is closed anyway. Not with what it started: that is us."""
    if not swap.wait_closed(pid, 30):
        subprocess.run(["taskkill", "/F", "/PID", str(int(pid))], capture_output=True, timeout=30, creationflags=setup.NO_WINDOW)


def on_desktop() -> bool:
    """False for the background agent: it works where nobody can see a message, which would wait for ever."""
    sessione = ctypes.c_uint32()
    return bool(ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sessione))) and sessione.value != 0


def ask(text: str) -> bool:
    return ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x4 | 0x20 | 0x100 | 0x10000 | 0x40000) == 6  # Yes/No, No is ready, in front


def say(text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40 | 0x10000 | 0x40000)


def _hand_over(root: Path, tipo: str, delete_data: bool, quiet: bool, decided: bool) -> List[str]:
    """The command of who installed it. With `decided` the person has already answered, in the page."""
    if tipo == "msi":
        base = ["msiexec", "/x", _product_code()]
        return base + (["/qn" if quiet else "/qb!", "/norestart"] if quiet or decided else []) + (["DELETEDATA=1"] if delete_data else [])
    base = [_setup_uninstaller(root)]
    if not quiet and not decided:
        return base  # it asks by itself
    return base + (["/VERYSILENT", "/SUPPRESSMSGBOXES"] if quiet else ["/SILENT"]) + ["/NORESTART", "/DELETEDATA" if delete_data else "/KEEPDATA"]


def main(root: Union[str, Path], delete_data: bool = False, quiet: bool = False, pid: int = 0, log: Callable[[str], None] = print) -> int:
    """`wmm.py --uninstall`: from Windows > Installed apps, from the console (with its `pid`) or from a terminal."""
    root = Path(root)
    dati, tipo = root / installer.DATA, kind(root)
    w = setup.words(dati)
    racconta = say if not quiet and on_desktop() else log
    if tipo == "folder":
        racconta(w["not_installed"])
        return REFUSED
    if pid:
        close(pid)
    if tipo in ("setup", "msi"):
        subprocess.Popen(_hand_over(root, tipo, delete_data, quiet, bool(pid)), cwd=_elsewhere(), close_fds=True)
        return DONE
    if not quiet and not pid:
        if not ask(w["remove"]):
            return CANCELLED
        delete_data = dati.is_dir() and ask(w["remove_data"])
    if setup.busy(root):
        racconta(w["busy"])
        return setup.BUSY
    righe = [f"{datetime.now().isoformat(timespec='seconds')} {APP_NAME} {VERSION}: removal"]
    setup.remove(root, righe.append)
    rimasti = erase(root, delete_data)
    forget()
    for r in rimasti:
        righe.append(f"Not deleted: {r}")
    for r in righe:
        log(r)
    if dati.is_dir() and not delete_data:
        try:
            (dati / "uninstall.log").write_text("\n".join(righe) + "\n", encoding="utf-8")
        except OSError:
            pass
    racconta("\n\n".join([w["removed"]] + ([w["removed_kept"].format(folder=dati)] if dati.is_dir() and not delete_data else []) +
                         (["\n".join([w["removed_left"]] + rimasti)] if rimasti else [])))
    return DONE if not rimasti else REFUSED
