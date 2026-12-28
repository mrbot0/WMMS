"""What the setup, the uninstaller and every start put in order (2.26).

- `before`: called by the setup with the new program unpacked aside and nothing replaced yet. It proves that this Python
  loads the new version, refuses to go on while a maintenance run is in progress and closes the consoles of that folder.
- `after`: called once the files are in place: language, protected folder, the Python of every start, scheduled tasks.
- `repair`: the tasks of Task Scheduler that point to a Python or a folder that is no longer there. At every start of the
  installed copy too, because Python can be updated or removed by somebody else.
- `remove`: called by every uninstaller (wmm/uninstall.py): consoles, tasks, firewall rules and decoy files. The data folder
  is not its business.

The exit codes of `before` are read by packaging/WindowsMaintenanceManager.iss."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set
from xml.sax.saxutils import escape, unescape

from . import APP_NAME, VERSION

READY, BUSY, STILL_OPEN, WAS_OPEN = 0, 3, 4, 10
DEFAULT_PORT = 8765
OTHER_PORTS = range(100, 120)  # added to the usual port when a program holds it: the ones right after it are of the phone and of the network
ICON = "Windows Maintenance Manager.lnk"  # on the desktop of everybody, with the name the setup gives it
ICON_NOTE = "desktop-icon"  # in dati: the icon was made, or offered by the setup. Whoever deletes it does not find it again after an update
NOTE = "console.json"  # in dati: the console that is open, its port, process and start
FOLDERS = ("\\WindowsMaintenanceManager\\", "\\Windows Maintenance Manager\\")  # of Task Scheduler
UNINSTALL_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{6E0B8E52-3C7B-4C1E-9B8F-6A2D5C1F7E31}_is1"  # AppId of the setup
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# What a start without a window has to say: nobody reads its log.
WORDS = {
    "en": {"declined": "The console works on the whole PC, so Windows asks for the administrator rights. Open it again and answer Yes.",
           "blocked": "The console cannot start:", "busy": "A maintenance run is in progress. Wait for its end, then try again.",
           "open": "An older console is still open. Close it with the power button at the top right, then try again.",
           "failed": "The installation did not succeed. The details are in the window or in dati\\wmm-console.log.",
           "icon": "Maintenance console for this PC",
           "remove": "Remove Windows Maintenance Manager from this PC?\n\nIts consoles are closed; its schedules, firewall rules and shortcuts go away. "
                     "The changes made to Windows stay as they are.",
           "remove_data": "Delete the history, the settings and the backups of the console too?\n\nWithout this data the changes made to Windows can no "
                          "longer be undone from the console, even if you install it again.",
           "removed": "Windows Maintenance Manager was removed.",
           "removed_kept": "The history, the settings and the backups are still in {folder}",
           "removed_left": "Not deleted, because another program is using them:",
           "not_installed": "This copy runs from a folder and is not installed: delete the folder. An installed copy is removed from Settings > Apps of Windows."},
    "it": {"declined": "La console lavora su tutto il PC, per questo Windows chiede i diritti di amministratore. Aprila di nuovo e rispondi Sì.",
           "blocked": "La console non può partire:", "busy": "È in corso una manutenzione. Aspetta la fine, poi riprova.",
           "open": "C'è ancora aperta una console precedente. Chiudila con il pulsante di spegnimento in alto a destra, poi riprova.",
           "failed": "L'installazione non è riuscita. I dettagli sono nella finestra o in dati\\wmm-console.log.",
           "icon": "Console di manutenzione di questo PC",
           "remove": "Vuoi togliere Windows Maintenance Manager da questo PC?\n\nLe sue console vengono chiuse; pianificazioni, regole del firewall e "
                     "collegamenti spariscono. Le modifiche fatte a Windows restano come sono.",
           "remove_data": "Vuoi eliminare anche la cronologia, le impostazioni e i backup della console?\n\nSenza questi dati le modifiche fatte a "
                          "Windows non si potranno più annullare dalla console, nemmeno reinstallandola.",
           "removed": "Windows Maintenance Manager è stato rimosso.",
           "removed_kept": "La cronologia, le impostazioni e i backup sono ancora in {folder}",
           "removed_left": "Non eliminati, perché un altro programma li sta usando:",
           "not_installed": "Questa copia parte da una cartella e non è installata: elimina la cartella. Una copia installata si toglie da Impostazioni > App di Windows."},
}


def words(data_dir: Path) -> Dict[str, str]:
    from .agent import appsettings, tray
    return WORDS[appsettings.load(data_dir)["console_lang"] or tray.language()]


# ---------- the consoles that are open ----------

def ask(port: int, seconds: float = 3.0) -> Optional[dict]:
    """Who answers on this port, when it is one of our consoles."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{int(port)}/api/v1/agent/info", timeout=seconds) as risposta:
            dati = json.loads(risposta.read(65536).decode("utf-8"))
    except (OSError, ValueError):
        return None
    return dati if isinstance(dati, dict) and dati.get("name") == APP_NAME else None


def _started(pid: int) -> int:
    """When a process started, as Windows counts it; 0 when there is none. Works on elevated processes too."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.argtypes, k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    k.GetProcessTimes.argtypes, k.CloseHandle.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4, [wintypes.HANDLE]
    maniglia = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not maniglia:
        return 0
    try:
        tempi = [ctypes.c_uint64() for _ in range(4)]
        return tempi[0].value if k.GetProcessTimes(maniglia, *(ctypes.byref(t) for t in tempi)) else 0
    finally:
        k.CloseHandle(maniglia)


def note(data_dir: Path, port: int) -> None:
    """Written by the console that opens. In Program Files only administrators can write it: that is what makes it true."""
    try:
        (Path(data_dir) / NOTE).write_text(json.dumps({"port": port, "pid": os.getpid(), "started": _started(os.getpid())}), encoding="utf-8")
    except OSError:
        pass  # read-only copy: a second start finds the port taken


def open_port(data_dir: Path) -> Optional[int]:
    """The port of the console of this copy that is open now. Whoever answers on a port can say it is a console and show a
    page that asks for the password: the process that listens must be the one of the note, and not a later one with its number."""
    from .agent import traffic
    try:
        dati = json.loads((Path(data_dir) / NOTE).read_text(encoding="utf-8"))
        porta, pid, partita = int(dati["port"]), int(dati["pid"]), int(dati["started"])
        return porta if partita and _started(pid) == partita and pid in traffic.listeners(porta) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ports(usual: int) -> List[int]:
    """Where a console can be: its usual port, then the ones it takes when another program holds that one."""
    return [usual] + [usual + n for n in OTHER_PORTS if usual + n < 65536]


def consoles(target: Path) -> List[dict]:
    """The Python processes that run the program of this folder, not a copy somewhere else."""
    from .agent import shutdown
    script = os.path.normcase(str(Path(target) / "wmm.py"))
    return [p for p in shutdown.wmm_processes(os.getpid()) if script in os.path.normcase((p.get("command") or "").replace("/", "\\"))]


def port_of(command: str, usual: int) -> int:
    trovato = re.search(r"--port[ =](\d{4,5})\b", command)
    return int(trovato.group(1)) if trovato else usual


def usual_port(target: Path) -> int:
    from .agent import appsettings
    return appsettings.load(Path(target) / "dati")["console_port"] or DEFAULT_PORT


BRIEF_WAIT = 120.0  # seconds


def busy(target: Path, aperte: Optional[List[dict]] = None, sleep: Callable[[float], None] = time.sleep) -> bool:
    """Is a maintenance run in progress, in a console of this folder or in a schedule? Nothing may cut it halfway. A console
    opened a moment ago is making its restore point: that is worth a short wait, not a refusal."""
    solita, aperte = usual_port(target), consoles(target) if aperte is None else aperte
    porte = {port_of(p["command"], solita) for p in aperte} | {solita, open_port(Path(target) / "dati") or solita}
    if any("--run-schedule" in p["command"] for p in aperte):
        return True
    fine = time.monotonic() + BRIEF_WAIT
    for porta in sorted(porte):
        r = ask(porta) or {}
        while r.get("run_active") and r.get("run_brief") and time.monotonic() < fine:
            sleep(1)
            r = ask(porta) or {}
        if r.get("run_active"):
            return True
    return False


def before(target: Path, log: Callable[[str], None] = print, wait: float = 15.0) -> int:
    from .agent import service, shutdown
    from .server import api  # noqa: F401  (the new version loads with this Python, or nothing is touched)
    solita = usual_port(target)
    aperte = consoles(target)
    if busy(target, aperte):
        log("A maintenance run is in progress: nothing was changed.")
        return BUSY
    if any("--background" in p["command"] for p in aperte):
        service._schtasks("/End", "/TN", service.TASK)  # ended by itself: Task Scheduler would start a killed one again
    for p in aperte:
        shutdown.kill_tree(p["pid"])
        log(f"Closed the console with process id {p['pid']}.")
    fine = time.monotonic() + wait
    while aperte and consoles(target) and time.monotonic() < fine:
        time.sleep(0.5)
    if aperte and consoles(target) or ask(solita):
        log(f"A console still answers on port {solita}.")
        return STILL_OPEN
    return WAS_OPEN if any("--background" not in p["command"] for p in aperte) else READY


# ---------- the tasks of Task Scheduler ----------

SCRIPT_TASKS = r"""
@(foreach ($f in $args_folders) { Get-ScheduledTask -TaskPath $f -ErrorAction SilentlyContinue | ForEach-Object {
  [ordered]@{ name = "$($_.TaskPath)$($_.TaskName)"; xml = [string](Export-ScheduledTask -TaskName $_.TaskName -TaskPath $_.TaskPath) } } }) | ConvertTo-Json -Compress
"""
SCRIPT_REMOVE = r"""
foreach ($f in $args_folders) {
  Get-ScheduledTask -TaskPath $f -ErrorAction SilentlyContinue | ForEach-Object {
    $of = [regex]::Match("$($_.Actions.Arguments)", '"([^"]*\\wmm\.py)"').Groups[1].Value
    if ($of -and $of -ne "$args_root\wmm.py" -and (Test-Path -LiteralPath $of)) { return }  # of another installation, still there
    $_ | Stop-ScheduledTask -ErrorAction SilentlyContinue
    $_ | Unregister-ScheduledTask -Confirm:$false -ErrorAction SilentlyContinue
    "$($_.TaskPath)$($_.TaskName)" }
  foreach ($n in ($f.Trim('\*') + '\Scripts'), $f.Trim('\*')) {
    try { $s = New-Object -ComObject Schedule.Service; $s.Connect(); $s.GetFolder('\').DeleteFolder($n, 0) } catch { } }
}
"""


def _folders() -> str:
    return "$args_folders = @(" + ",".join(f"'{f}*'" for f in FOLDERS) + ")\n"  # the folder and the ones inside it


def tasks() -> List[dict]:
    from .agent import scheduler
    try:
        dati = json.loads(scheduler._powershell(_folders() + SCRIPT_TASKS) or "[]")
    except (ValueError, OSError, subprocess.SubprocessError):
        return []
    return [t for t in (dati if isinstance(dati, list) else [dati]) if isinstance(t, dict) and t.get("name")]


def mended(xml: str, python: str, script: str, exists: Callable[[str], bool] = os.path.isfile) -> Optional[str]:
    """The same task with the Python and the program that are there now; None when it is right, or not ours to touch."""
    comando, argomenti = re.search(r"<Command>(.*?)</Command>", xml, re.S), re.search(r"<Arguments>(.*?)</Arguments>", xml, re.S)
    vecchio = re.search(r'"([^"]*\\wmm\.py)"', unescape(argomenti.group(1), {"&quot;": '"'})) if argomenti else None
    if not comando or not argomenti or not vecchio:
        return None  # a script of the user, or a task written by hand
    interprete = unescape(comando.group(1), {"&quot;": '"'}).strip().strip('"')
    if exists(interprete) and os.path.normcase(vecchio.group(1)) == os.path.normcase(script):
        return None
    # Always the Python that was checked, even when the other one is still there: nobody looked at who can change that.
    # With or without a window as before, whichever of the two is running now.
    gemello = os.path.join(os.path.dirname(python), "pythonw.exe" if os.path.basename(interprete).lower() == "pythonw.exe" else "python.exe")
    interprete = gemello if exists(gemello) else python
    nuovi = unescape(argomenti.group(1), {"&quot;": '"'}).replace(vecchio.group(1), script)
    xml = xml.replace(comando.group(0), f"<Command>{escape(interprete)}</Command>").replace(argomenti.group(0), f"<Arguments>{escape(nuovi)}</Arguments>")
    return re.sub(r"<WorkingDirectory>.*?</WorkingDirectory>", lambda m: f"<WorkingDirectory>{escape(os.path.dirname(script))}</WorkingDirectory>", xml, flags=re.S)


def repair(python: str, script: str, log: Callable[[str], None] = print) -> int:
    """Registers again the tasks that would fail. Only with a program and a Python that standard users cannot change."""
    from .agent import scheduler
    rotte = [(t["name"], nuovo) for t in tasks() for nuovo in [mended(str(t.get("xml") or ""), python, script)] if nuovo]
    if not rotte:
        return 0
    if scheduler.unprotected_paths(scheduler.protected_targets(python, script)):
        log(f"{len(rotte)} scheduled tasks point to a Python or a folder that is gone: use Settings > This agent > Fix automatically.")
        return 0
    fatte = 0
    for nome, xml in rotte:
        with scheduler.task_file(re.sub(r'^\s*<\?xml[^>]*\?>', '<?xml version="1.0" encoding="UTF-16"?>', xml)) as percorso:
            esito = scheduler._schtasks("/Create", "/F", "/TN", nome, "/XML", percorso)
        fatte += esito.returncode == 0
        log(f"Task {nome}: " + ("registered again with the Python and the folder of now." if esito.returncode == 0 else scheduler._text(esito.stdout).strip()))
    return fatte


# ---------- the icon on the desktop ----------

SCRIPT_ICON = r"""
$file = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) $args_icon
if (-not (Test-Path -LiteralPath $file)) {
  $l = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
  $l.TargetPath = "$args_root\start_wmm.bat"; $l.Arguments = '--hidden'; $l.WorkingDirectory = $args_root
  $l.IconLocation = "$args_root\wmm\wmm.ico"; $l.Description = $args_text; $l.WindowStyle = 7
  $l.Save()
}
if (Test-Path -LiteralPath $file) { $file }
"""
SCRIPT_NO_ICON = r"""
$file = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) $args_icon
if ((Test-Path -LiteralPath $file) -and (New-Object -ComObject WScript.Shell).CreateShortcut($file).TargetPath -in "$args_root\start_wmm.bat", "$args_real\start_wmm.bat") { Remove-Item -LiteralPath $file -Force }
"""


def _icon(root: Path, script: str, text: str = "") -> str:
    from .agent import scheduler
    # Windows writes the long name in a shortcut, and the folder may be known by its short one (C:\\Users\\RUNNER~1): both are this installation.
    valori = {"icon": ICON, "root": str(root), "real": os.path.realpath(root), "text": text}
    return scheduler._powershell("".join(f"$args_{k} = {_quote(v)}\n" for k, v in valori.items()) + script)


def desktop_icon(root: Path, log: Callable[[str], None] = print) -> bool:
    """2.27: an installation made without the setup (start_wmm.bat, Fix automatically) puts the console on the desktop too, once."""
    segno = Path(root) / "dati" / ICON_NOTE
    if segno.exists():
        return False
    try:
        fatta = _icon(root, SCRIPT_ICON, words(segno.parent)["icon"])
        if fatta:
            segno.parent.mkdir(parents=True, exist_ok=True)
            segno.write_text(fatta, encoding="utf-8")
    except (OSError, subprocess.SubprocessError) as errore:
        log(f"Desktop icon: {errore}")
        return False
    log(f"Icon on the desktop: {fatta}" if fatta else "The icon on the desktop could not be made: open start_wmm.bat in the installation folder.")
    return bool(fatta)


# ---------- after the files are in place, and before they go ----------

def after(root: Path, lang: str = "", autostart: bool = False, log: Callable[[str], None] = print) -> int:
    from . import runtime, swap, uninstall
    from .agent import appsettings, scheduler, service
    from .agent import autostart as avvio
    root, script = Path(root), str(Path(root) / "wmm.py")
    dati = root / "dati"
    dati.mkdir(parents=True, exist_ok=True)
    (dati / ICON_NOTE).touch()  # the setup asked about the icon: its answer holds for the updates that come from elsewhere
    if lang in ("it", "en") and not appsettings.load(dati)["console_lang"]:  # an update keeps the language in use
        appsettings.save(dati, {"console_lang": lang})
        log(f"Language: {lang}")
    if not swap.protect(root):
        log("Warning: the permissions of the installation folder could not be fully reset.")
    codice = READY
    if scheduler.unprotected_paths(scheduler.python_paths(sys.executable)):
        log(f"Warning: {sys.executable} can be changed by standard users: schedules stay off until Settings > This agent > Fix automatically.")
        codice = 1
    else:
        runtime.record(root, sys.executable)
        log(f"Python of every start: {sys.executable}")
        repair(sys.executable, script, log)
        if autostart:
            try:
                avvio.enable(sys.executable, script, usual_port(root))
                log("The console starts when this user signs in.")
            except (RuntimeError, OSError, subprocess.SubprocessError) as errore:
                log(f"Start at sign-in: {errore}")
                codice = 1
    if service.status()["installed"]:
        service._schtasks("/Run", "/TN", service.TASK)
    uninstall.register(root, sys.executable)  # the line of a copy made before without the setup: there is one of the setup now
    return codice


def _parents() -> Dict[int, int]:
    from .agent import process_audit
    return process_audit.read_parents()


def _above(pid: int) -> Set[int]:
    """The processes this one descends from: the console, when the uninstaller was started from its page of the programs."""
    genitori, sopra = _parents(), set()  # type: ignore[var-annotated]
    while (pid := genitori.get(pid, 0)) and pid not in sopra:
        sopra.add(pid)
    return sopra


def _quote(text: str) -> str:
    return "'" + re.sub("(['\u2018-\u201b])", r"\1\1", text) + "'"


def remove(root: Path, log: Callable[[str], None] = print) -> int:
    from .agent import canary, fleet, lanspeed, phone, scheduler, shutdown
    for nome in (scheduler._powershell(_folders() + f"$args_root = {_quote(str(root))}\n" + SCRIPT_REMOVE) or "").splitlines():
        if nome.strip():
            log(f"Task removed: {nome.strip()}")
    sopra = _above(os.getpid())
    for p in consoles(root):
        if p["pid"] in sopra:  # with everything it started, this uninstaller would go too
            subprocess.run(["taskkill", "/F", "/PID", str(p["pid"])], capture_output=True, creationflags=NO_WINDOW)
        else:
            shutdown.kill_tree(p["pid"])
    _icon(root, SCRIPT_NO_ICON)
    (Path(root) / "dati" / ICON_NOTE).unlink(missing_ok=True)  # an installation made later starts from the beginning
    for regola in (fleet.FIREWALL_RULE, phone.FIREWALL_RULE, lanspeed.RULE):
        subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={regola}"], capture_output=True, creationflags=NO_WINDOW)
    tolte = canary.remove(Path(root) / "dati") if canary.state(Path(root) / "dati")["decoys"] else 0
    if tolte:
        log(f"Decoy files of the ransomware protection removed: {tolte}")
    sys.dont_write_bytecode = True
    for cartella in list(Path(root).glob("__pycache__")) + list((Path(root) / "wmm").rglob("__pycache__")):  # Windows Installer deletes only the files it brought
        shutil.rmtree(cartella, ignore_errors=True)
    return READY


def show_version(root: Path) -> bool:
    """Windows › Installed apps shows the version of the setup: an update made from the console tells it the new one."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, UNINSTALL_KEY, 0, winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as chiave:
            cartella = winreg.QueryValueEx(chiave, "InstallLocation")[0]
            if os.path.normcase(cartella.rstrip("\\")) != os.path.normcase(str(root)) or winreg.QueryValueEx(chiave, "DisplayVersion")[0] == VERSION:
                return False
            winreg.SetValueEx(chiave, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
            return True
    except OSError:
        return False  # not installed with the setup
