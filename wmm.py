"""Windows Maintenance Manager: local Windows maintenance suite with a web console.

Usage:
  python wmm.py                     start the console (asks for administrator rights)
  python wmm.py --preview           start without administrator rights; nothing is changed
  python wmm.py --port 9000         use another local port (default 8765)
  python wmm.py --no-browser        do not open the browser
  python wmm.py --run-schedule ID   run a scheduled action (used by Task Scheduler)
  python wmm.py --install           install to C:\\Program Files\\WindowsMaintenanceManager
  python wmm.py --auto-install      install or update that copy, then start it (start_wmm.bat)
  python wmm.py --uninstall         remove the installed copy (it asks first; --quiet does not and keeps the data)

The setup and the uninstaller use --before-setup, --after-setup and --before-uninstall (wmm/setup.py).

The console listens on 127.0.0.1 only. History and reports live in the `dati` folder.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Optional, Sequence

# Scheduled runs start Python with -I, which leaves the script folder off sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from wmm import APP_NAME, ROOT, VERSION  # noqa: E402
from wmm.agent import core  # noqa: E402

DATA_DIR = ROOT / "dati"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} {VERSION}")
    parser.add_argument("--port", type=int, default=0, help="local port of the web console (default: Settings › App, else 8765)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--preview", action="store_true", help="read-only mode: actions are simulated")
    parser.add_argument("--run-schedule", type=int, metavar="ID", help="run a scheduled action and exit")
    parser.add_argument("--install", action="store_true", help="install to C:\\Program Files (needed for schedules)")
    parser.add_argument("--target", metavar="FOLDER", help="installation folder for --install")
    parser.add_argument("--auto-install", action="store_true",
                        help="install or update the protected copy in Program Files, then start it (used by start_wmm.bat)")
    parser.add_argument("--background", action="store_true",
                        help="run the agent in the background (no window, no browser): what the background task of Settings starts")
    parser.add_argument("--install-background", action="store_true", help="install the background agent task (as administrator) and exit")
    parser.add_argument("--apply-config", metavar="FILE", help="apply a configuration backup (silent installation) and exit")
    parser.add_argument("--hidden", action="store_true",
                        help="no console window: messages go to dati\\wmm-console.log (used when starting with Windows)")
    parser.add_argument("--sandbox-test", action="store_true",
                        help="run every fix for real in Windows Sandbox and report what worked (this PC is not touched)")
    parser.add_argument("--only", metavar="IDS", default="", help="with --sandbox-test: comma-separated tool IDs")
    parser.add_argument("--quick", action="store_true", help="with --sandbox-test: only the fixes that take up to 5 minutes")
    parser.add_argument("--before-setup", action="store_true", help=argparse.SUPPRESS)  # with --target: see wmm/setup.py
    parser.add_argument("--after-setup", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--before-uninstall", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--busy", action="store_true", help=argparse.SUPPRESS)  # with --before-uninstall: only says if a run is in progress
    parser.add_argument("--uninstall", action="store_true", help="remove the installed copy from this PC (wmm/uninstall.py)")
    parser.add_argument("--quiet", action="store_true", help="with --uninstall: no questions, the data stays")
    parser.add_argument("--delete-data", action="store_true", help="with --uninstall: history, settings and backups go too")
    parser.add_argument("--after", type=int, default=0, metavar="PID", help=argparse.SUPPRESS)  # the console that asked for it, about to close
    parser.add_argument("--lang", choices=("it", "en"), default="", help=argparse.SUPPRESS)
    parser.add_argument("--autostart", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--pause", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--wait-port", action="store_true", help=argparse.SUPPRESS)
    return parser


CONSOLE_LOG = DATA_DIR / "wmm-console.log"
CONSOLE_LOG_MAX = 2 * 1024 * 1024  # one previous log is kept as wmm-console.old.log
CREATE_NO_WINDOW = 0x08000000
HIDDEN = False  # set by go_hidden
FIXED_PORT = False  # a restart is expected on its port; any other start takes a free one when a program holds it


def windowless_python(python: str) -> str:
    """pythonw.exe next to python.exe: the same interpreter without a console window."""
    candidato = Path(python).with_name("pythonw.exe")
    return str(candidato) if candidato.is_file() else python


def go_hidden() -> None:
    """Runs the console without a window: output goes to a log file and child programs open no console."""
    global HIDDEN
    HIDDEN = True
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if CONSOLE_LOG.exists() and CONSOLE_LOG.stat().st_size > CONSOLE_LOG_MAX:
            os.replace(CONSOLE_LOG, CONSOLE_LOG.with_name("wmm-console.old.log"))
    except OSError:
        pass
    try:
        log = open(CONSOLE_LOG, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:  # Program Files before the administrator rights: they are asked for in a moment
        log = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stderr = log
    if os.name == "nt":
        finestra = ctypes.windll.kernel32.GetConsoleWindow()
        if finestra:
            ctypes.windll.user32.ShowWindow(finestra, 0)  # SW_HIDE: started with python.exe
        # Without a console of our own, every console program we start (PowerShell, schtasks, DISM...) would open a window.
        originale = subprocess.Popen.__init__

        def senza_finestra(self, *args, **kwargs):
            if not kwargs.get("creationflags"):
                kwargs["creationflags"] = CREATE_NO_WINDOW
            originale(self, *args, **kwargs)
        subprocess.Popen.__init__ = senza_finestra


def windows_powershell_modules(percorsi: str) -> str:
    """PSModulePath without the folders of PowerShell 7. Whoever starts the console from there passes them on, and Windows
    PowerShell then loads the wrong copy of its own modules: the permissions, for example, can no longer be read."""
    return os.pathsep.join(p for p in percorsi.split(os.pathsep) if "\\powershell\\" not in p.lower() + "\\")


def tell(testo: str) -> None:
    """What stops a start: on the console, and in a dialog when there is no console to read."""
    print(testo)
    if HIDDEN and os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, testo, APP_NAME, 0x30 | 0x10000)  # warning, in front of the other windows


def open_console(port: Optional[int], browser: bool = True) -> bool:
    """The console of this copy is already open: show it instead of failing. The page asks to be connected to it."""
    from wmm import setup
    aperta = setup.open_port(DATA_DIR)
    if not aperta or port not in (None, aperta):  # another port, asked for on purpose, is another console
        return False
    print(f"The console is already open: http://127.0.0.1:{aperta}/")
    if browser:
        webbrowser.open(f"http://127.0.0.1:{aperta}/")
    return True


def free_port(port: int) -> int:
    from wmm import setup
    from wmm.agent import health
    if FIXED_PORT:
        return port
    altra = next((una for una in setup.ports(port) if health.check_port(una)["status"] == "ok"), port)
    if altra != port:
        print(f"Port {port} is used by another program: the console opens on port {altra}.")
    return altra


def put_in_order() -> None:
    """At the start of the installed copy: its tasks and its version in Windows, in the background (wmm/setup.py)."""
    import threading

    from wmm import setup, uninstall

    def lavoro() -> None:
        try:
            setup.repair(sys.executable, str(ROOT / "wmm.py"))
            setup.show_version(ROOT)
            uninstall.register(ROOT, sys.executable)
        except (OSError, RuntimeError, subprocess.SubprocessError) as errore:
            print(f"Check of the scheduled tasks: {errore}")
    threading.Thread(target=lavoro, name="wmm-repair", daemon=True).start()


def wait_for_port(port: int, seconds: float = 15.0) -> None:
    """Used after "Restart as administrator": the old console frees the port a moment later."""
    import socket
    import time
    fine = time.monotonic() + seconds
    while time.monotonic() < fine:
        prova = socket.socket()
        try:
            prova.bind(("127.0.0.1", port))
            return
        except OSError:
            time.sleep(0.5)
        finally:
            prova.close()


def installed_target() -> Path:
    from wmm import installer
    return installer.default_target(os.environ)


def same_folder(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def restart_as_admin(*extra: str) -> bool:
    """Asks for elevation. True when the elevated copy started."""
    parametri = subprocess.list2cmdline([str(Path(__file__).resolve()), *sys.argv[1:], *extra])
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, parametri, str(ROOT), 1) > 32


def install(target: Optional[str]) -> int:
    from wmm import installer, setup, uninstall
    from wmm.agent import scheduler

    destinazione = Path(target) if target else installer.default_target(os.environ)
    print(f"Installing {APP_NAME} {VERSION} to {destinazione} ...")
    try:
        esito = installer.copy_program(ROOT, destinazione)
    except (OSError, ValueError) as errore:
        print(f"Installation failed: {errore}")
        return 1
    print("History and service backup copied." if esito["data_copied"] else "Existing history in the installation folder kept.")
    if not installer.harden(destinazione):
        print("Warning: the permissions of the installation folder could not be fully reset.")
    programma = scheduler.unprotected_paths(scheduler.program_paths(str(destinazione / "wmm.py")))
    python = scheduler.unprotected_paths(scheduler.python_paths(sys.executable))
    if programma:
        print("The installation folder is still writable by standard users: " + ", ".join(programma[:3]))
        print("Choose a folder under C:\\Program Files, which only administrators can change.")
        return 1
    print("Program folder protected: only administrators can change it.")
    if python:
        print(f"Warning: Python at {sys.executable} can be changed by standard users, so schedules stay disabled.")
        print("Fix it from the console: Settings > This agent > Fix automatically. It installs Python for all users")
        print("when needed and makes every start use it.")
    if same_folder(destinazione, installed_target()):
        setup.desktop_icon(destinazione)
        try:
            uninstall.register(destinazione, sys.executable)
        except OSError as errore:
            print(f"Not in the list of Windows > Installed apps: {errore}")
    print(f"Start the console from: {destinazione / 'start_wmm.bat'}")
    print("Schedules created before the installation show 'Program moved': press Resync on each of them.")
    return 0


def remove_program(opzioni: argparse.Namespace) -> int:
    from wmm import uninstall
    sys.dont_write_bytecode = True  # nothing new in a folder that is going away
    if sys.stdout is None:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if not core.is_admin() and uninstall.kind(ROOT) != "folder":  # a folder has nothing to remove: it only says so
        return uninstall.DONE if restart_as_admin() else uninstall.REFUSED
    os.chdir(uninstall._elsewhere())
    return uninstall.main(ROOT, opzioni.delete_data, opzioni.quiet, opzioni.after)


def run_schedule(schedule_id: int) -> int:
    from wmm.agent.jobs import JobManager
    from wmm.agent.scheduler import run_schedule as esegui
    from wmm.agent.store import Store
    from wmm.agent import custom_tools

    custom_tools.register(DATA_DIR)  # a schedule can run one of your own tools
    store = Store(DATA_DIR / "wmm.db")
    return esegui(schedule_id, store, JobManager(store, core.machine_id()))


def serve(port: int, preview: bool, open_browser: bool) -> int:
    from wmm import setup
    from wmm.agent import health
    from wmm.server.api import Agent, make_server

    port = free_port(port)
    controlli = health.run_checks(DATA_DIR, port, core.is_admin(), sys.executable, str(ROOT / "wmm.py"))
    health.print_report(controlli)
    if health.summary(controlli)["blocking"]:
        print("The console cannot start until the failed checks above are fixed.")
        if HIDDEN and open_browser:
            tell("\n".join([setup.words(DATA_DIR)["blocked"]] + [f"{c['name']}: {c['detail']}" for c in controlli if c.get("critical")]))
        return 1
    agent = Agent(DATA_DIR, preview=preview, admin=core.is_admin())
    agent.set_health(controlli)
    try:
        server = make_server(agent, port)
    except OSError as errore:
        print(f"Port {port} is not available ({errore}). Use --port to choose another one.")
        return 1
    if not preview:
        setup.note(DATA_DIR, agent.port)
    # The token travels only in this link (never in the served page), so other local
    # processes cannot read it from the server.
    indirizzo = f"http://127.0.0.1:{agent.port}/#k={agent.token}"
    print(f"{APP_NAME} {VERSION}")
    if HIDDEN:  # the messages go to a file that other users of the PC may read: the key stays out of it
        print(f"Console: http://127.0.0.1:{agent.port}/")
    else:
        print(f"Console: {indirizzo}")
        print("Keep this link private: it authorizes changes to this PC.")
    print("Mode: " + ("preview (no changes)" if preview else "administrator" if agent.admin else "read-only"))
    if agent.restore_point_on_start():
        print("Creating a restore point (Settings > Restore point at every start). Progress in Activity.")
    print("Close this window or press Ctrl+C to stop.")
    agent.start_speed()  # the slowdown recorder and the programs linked to a profile (2.20)
    agent.start_net()  # shuts a port left open by the speed test between two PCs (2.21)
    if agent.admin and not preview and same_folder(installed_target(), ROOT):
        put_in_order()
    agent.start_help()  # goes on counting the time of use, only if somebody turned it on (2.23)
    if open_browser:
        webbrowser.open(indirizzo)
    if open_browser or not preview:  # also when Windows starts the console at sign-in, without a window (2.24)
        agent.start_tray()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if agent._tray:
            agent._tray.stop()
        server.server_close()
    return 0


def apply_config(percorso: str) -> int:
    """Silent installation (2.10): a configuration backup applied at install time, plus an optional central server code
    ("central_code") so the PC enrolls by itself."""
    import json as _json
    from wmm.agent import appsettings, central
    from wmm.agent.store import Store
    try:
        dati = _json.loads(Path(percorso).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as errore:
        print(f"The configuration file cannot be read: {errore}")
        return 2
    esito = appsettings.import_config(DATA_DIR, dati, Store(DATA_DIR / "wmm.db"))
    print("Applied: " + ", ".join(esito["restored"]))
    if dati.get("central_code"):
        try:
            central.enroll(DATA_DIR, dati["central_code"], socket_hostname(), core.machine_id())
            print("Enrolled with the central server.")
        except Exception as errore:  # noqa: BLE001
            print(f"Enrollment failed: {errore}")
            return 1
    return 0


def socket_hostname() -> str:
    import socket
    return socket.gethostname()


def main(argomenti: Optional[Sequence[str]] = None) -> int:
    global FIXED_PORT
    opzioni = build_parser().parse_args(argomenti)
    if os.environ.get("PSModulePath"):
        os.environ["PSModulePath"] = windows_powershell_modules(os.environ["PSModulePath"])
    if opzioni.before_setup or opzioni.after_setup or opzioni.before_uninstall:  # the setup reads their exit code
        from wmm import setup
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")  # the log of the setup has the code page of the PC
        if opzioni.before_setup:
            return setup.before(Path(opzioni.target or installed_target()))
        if opzioni.before_uninstall and opzioni.busy:
            return setup.BUSY if setup.busy(ROOT) else setup.READY
        return setup.after(ROOT, opzioni.lang, opzioni.autostart) if opzioni.after_setup else setup.remove(ROOT)
    if opzioni.uninstall:
        return remove_program(opzioni)
    # pythonw.exe has no stdout at all: hidden mode gives it the log file.
    if opzioni.background:
        opzioni.hidden, opzioni.no_browser = True, True
    if opzioni.hidden or sys.stdout is None:
        go_hidden()
    if opzioni.apply_config:
        return apply_config(opzioni.apply_config)
    if opzioni.install_background:
        from wmm.agent import appsettings, service
        try:
            print(service.install(sys.executable, str(Path(__file__).resolve()), appsettings.load(DATA_DIR)["console_port"] or 8765))
            return 0
        except (OSError, RuntimeError) as errore:
            print(f"The background agent could not be installed: {errore}")
            return 1
    elif hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    os.chdir(ROOT)
    if opzioni.run_schedule is not None:
        return run_schedule(opzioni.run_schedule)
    if opzioni.sandbox_test:
        from wmm import sandbox
        return sandbox.launch(opzioni.only.split(","), opzioni.quick)
    # The protected Python recorded by "Fix automatically" runs the console, whatever started it.
    from wmm import runtime
    preferito = runtime.configured(ROOT)
    # pythonw.exe next to it is the same Python: a second process would only wait for the first.
    if preferito and not runtime.same_file(os.path.dirname(preferito), os.path.dirname(sys.executable)) and not os.environ.get(runtime.HANDOVER_ENV):
        inoltrati = list(argomenti) if argomenti is not None else sys.argv[1:]
        interprete = windowless_python(preferito) if opzioni.hidden else preferito
        return subprocess.call([interprete, str(Path(__file__).resolve()), *inoltrati], env=dict(os.environ, **{runtime.HANDOVER_ENV: "1"}))
    chiesta = opzioni.port or None
    if not opzioni.port:  # Settings › App › Console port (2.9), else the usual 8765
        from wmm.agent import appsettings
        opzioni.port = appsettings.load(DATA_DIR)["console_port"] or 8765
    FIXED_PORT = opzioni.wait_port or opzioni.background
    if opzioni.wait_port:
        wait_for_port(opzioni.port)
    altrove = opzioni.auto_install and not same_folder(installed_target(), ROOT)  # a new version to install first
    if not (altrove or FIXED_PORT or opzioni.install or opzioni.preview) and open_console(chiesta, not opzioni.no_browser):
        return 0
    if opzioni.install:
        if not core.is_admin():
            # The elevated copy opens its own window: --pause keeps it readable.
            if restart_as_admin("--pause"):
                return 0
            print("Administrator rights are required to install.")
            return 1
        codice = install(opzioni.target)
        if opzioni.pause:
            input("\nPress Enter to close.")
        return codice
    if opzioni.auto_install and not opzioni.preview:
        destinazione = installed_target()
        if not same_folder(destinazione, ROOT):
            if not core.is_admin():
                if restart_as_admin():
                    return 0
                print("Administrator rights were not granted: the console opens read-only from this folder.")
                return serve(opzioni.port, False, not opzioni.no_browser)
            from wmm import setup
            esito = setup.before(destinazione)
            if esito in (setup.BUSY, setup.STILL_OPEN):
                tell(setup.words(destinazione / "dati")["busy" if esito == setup.BUSY else "open"])
                return 1
            if install(str(destinazione)) == 0:
                # Hand over to the protected copy: schedules can only run from there.
                inoltrati = [a for a in (list(argomenti) if argomenti is not None else sys.argv[1:]) if a != "--auto-install"]
                print(f"Starting {destinazione / 'wmm.py'}")
                return subprocess.call([sys.executable, str(destinazione / "wmm.py"), *inoltrati])
            print("Installation failed: starting this copy instead.")
            return serve(opzioni.port, False, not opzioni.no_browser)
    if not opzioni.preview and not core.is_admin():
        if restart_as_admin():
            return 0
        if HIDDEN and same_folder(installed_target(), ROOT):  # nobody would see why: in Program Files nothing can be written
            from wmm import setup
            tell(setup.words(DATA_DIR)["declined"])
            return 1
        print("Administrator rights were not granted: the console opens read-only.")
    return serve(opzioni.port, opzioni.preview, not opzioni.no_browser)


if __name__ == "__main__":
    sys.exit(main())
