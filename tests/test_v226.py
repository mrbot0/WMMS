"""Tests for 2.26: the language of the first start, the start that puts its needs in order and the setup.
The setup itself is built and tried on a clean Windows by the job `setup` of .github/workflows/tests.yml."""
import importlib.util
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import wmm  # noqa: F401  (puts the suite folder on the path)
from tests import test_api
from wmm import runtime, setup
from wmm.agent import appsettings, autostart, digest, health, phone, scheduler, service, shutdown, tray
from wmm.server import api, permissions

ROOT = Path(__file__).resolve().parent.parent
PY = r"C:\Program Files\Python312\python.exe"
PYW = r"C:\Program Files\Python312\pythonw.exe"
OLD = r"C:\Program Files\Python311\pythonw.exe"
SCRIPT = r"C:\Program Files\WindowsMaintenanceManager\wmm.py"


def program():
    descrizione = importlib.util.spec_from_file_location("wmm_cli226", ROOT / "wmm.py")
    modulo = importlib.util.module_from_spec(descrizione)
    descrizione.loader.exec_module(modulo)
    return modulo


class Language(unittest.TestCase):
    admin = True
    setUp, tearDown, request = test_api.ApiTests.setUp, test_api.ApiTests.tearDown, test_api.ApiTests.request

    def page(self) -> str:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as risposta:
            return risposta.read().decode("utf-8")

    def test_the_page_asks_until_somebody_chooses(self):
        with mock.patch.object(tray, "language", return_value="it"):
            self.assertIn('<html lang="en" data-lang-ask="it">', self.page())
        stato, dati, _ = self.request("POST", "/api/v1/language", {"lang": "it"})
        self.assertEqual((stato, dati), (200, {"lang": "it"}))
        pagina = self.page()
        self.assertIn('<html lang="it" data-lang="it">', pagina)
        self.assertNotIn("data-lang-ask", pagina)

    def test_only_the_first_time_and_only_our_languages(self):
        self.assertEqual(self.request("POST", "/api/v1/language", {"lang": "fr"})[0], 400)
        self.assertEqual(self.request("POST", "/api/v1/language", {})[0], 400)
        self.assertEqual(self.request("POST", "/api/v1/language", {"lang": "en"})[0], 200)
        self.assertEqual(self.request("POST", "/api/v1/language", {"lang": "it"})[0], 409)
        self.assertEqual(appsettings.load(self.agent.data_dir)["console_lang"], "en")

    def test_before_the_sign_in_but_never_without_the_key(self):
        self.agent.accounts.setup("admin", "Adm1n!Lingua2026")
        self.assertIn("language_choose", permissions.PUBLIC)
        senza = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/v1/language", data=b'{"lang":"it"}', headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as rifiuto:
            urllib.request.urlopen(senza)
        rifiuto.exception.close()
        self.assertEqual(rifiuto.exception.code, 403)
        self.assertEqual(appsettings.load(self.agent.data_dir)["console_lang"], "")
        self.assertEqual(self.request("POST", "/api/v1/language", {"lang": "it"})[0], 200)

    def test_the_icon_next_to_the_clock_follows(self):
        self.agent._tray = mock.Mock(words=tray.WORDS["en"])
        self.request("POST", "/api/v1/language", {"lang": "it"})
        self.assertIs(self.agent._tray.words, tray.WORDS["it"])
        self.request("PUT", "/api/v1/app-settings", {"console_lang": "en"})
        self.assertIs(self.agent._tray.words, tray.WORDS["en"])
        self.agent._tray = None

    def test_alerts_report_and_new_users_follow_unless_somebody_picked(self):
        cartella = self.agent.data_dir
        self.assertEqual((appsettings.load(cartella)["alert_lang"], digest.settings(cartella)["lang"]), ("en", "it"))  # as before 2.26
        appsettings.save(cartella, {"console_lang": "it"})
        self.assertEqual(appsettings.load(cartella)["alert_lang"], "it")
        appsettings.save(cartella, {"console_lang": "en"})
        self.assertEqual((appsettings.load(cartella)["default_user_lang"], digest.settings(cartella)["lang"]), ("en", "en"))
        appsettings.save(cartella, {"alert_lang": "it"})
        digest.save_settings(cartella, "it")
        self.assertEqual((appsettings.load(cartella)["alert_lang"], digest.settings(cartella)["lang"]), ("it", "it"))
        self.assertEqual(appsettings.load(cartella)["default_user_lang"], "en")

    def test_a_sent_report_does_not_freeze_the_language(self):
        cartella = self.agent.data_dir
        appsettings.save(cartella, {"console_lang": "en"})
        digest.send(cartella, host="PC", sender=lambda t, x: {"email": "ok"})
        appsettings.save(cartella, {"console_lang": "it"})
        self.assertEqual(digest.settings(cartella)["lang"], "it")
        self.assertTrue(digest.settings(cartella)["last_sent"])

    def test_a_wrong_value_is_refused(self):
        for valore in ("fr", None, 1):
            with self.assertRaises(appsettings.SettingsError):
                appsettings.save(self.agent.data_dir, {"console_lang": valore})
        appsettings.save(self.agent.data_dir, {"console_lang": ""})  # ask again


class PhoneLanguage(unittest.TestCase):
    def test_the_phone_speaks_the_language_of_the_pc(self):
        with tempfile.TemporaryDirectory() as cartella:
            appsettings.save(Path(cartella), {"console_lang": "it"})
            from tests.test_v225 import WEB
            from wmm.server.routes226 import dress
            self.assertIn('data-lang="it"', dress((WEB / "phone.html").read_text(encoding="utf-8"), Path(cartella)))
            self.assertTrue(phone and api)


class Tasks(unittest.TestCase):
    """The tasks that would fail because Python or the folder is no longer there."""
    def exists(self, percorso: str) -> bool:
        return percorso in (PY, PYW, SCRIPT)

    def xml(self, python: str, script: str = SCRIPT) -> str:
        return autostart.task_xml("S-1-5-21-1-2-3-1001", python, script, 8765)

    def test_a_task_that_works_is_left_alone(self):
        self.assertIsNone(setup.mended(self.xml(PYW), PY, SCRIPT, self.exists))
        self.assertIsNone(setup.mended(self.xml(PYW).replace("wmm.py", "WMM.PY"), PY, SCRIPT, self.exists))

    def test_a_missing_python_is_replaced_by_the_same_kind(self):
        nuovo = setup.mended(self.xml(OLD), PY, SCRIPT, self.exists)
        self.assertIn(f"<Command>{PYW}</Command>", nuovo)
        self.assertEqual(nuovo, self.xml(PYW))  # nothing else changes
        for adesso in (PY, PYW):  # a hidden start runs with pythonw.exe
            self.assertIn(f"<Command>{PY}</Command>", setup.mended(self.xml(OLD.replace("pythonw", "python")), adesso, SCRIPT, self.exists))

    def test_a_program_that_moved(self):
        nuovo = setup.mended(self.xml(PYW, r"D:\Tools & co\WMM\wmm.py"), PY, SCRIPT, self.exists)
        self.assertEqual(nuovo, self.xml(PYW))

    def test_the_python_is_always_the_one_that_was_checked(self):
        """Mending a task never gives new life to a Python nobody looked at, even if it is still there."""
        altro = r"D:\Shared\Python\pythonw.exe"
        nuovo = setup.mended(self.xml(altro, r"D:\Old\wmm.py"), PY, SCRIPT, lambda p: p == altro or self.exists(p))
        self.assertEqual(nuovo, self.xml(PYW))

    def test_nobody_changes_the_task_while_it_is_registered(self):
        with scheduler.task_file("<Task>è</Task>") as percorso:
            self.assertEqual(Path(percorso).read_text(encoding="utf-16"), "<Task>è</Task>")
            for prova in (lambda: open(percorso, "wb"), lambda: os.remove(percorso), lambda: os.replace(percorso, percorso + ".x")):
                self.assertRaises(PermissionError, prova)
        self.assertFalse(Path(percorso).exists())

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_a_link_to_the_temporary_folder_cannot_be_turned_elsewhere(self):
        import _winapi
        with tempfile.TemporaryDirectory() as nome:
            vera, collegata = Path(nome) / "real", Path(nome) / "link"
            vera.mkdir()
            _winapi.CreateJunction(str(vera), str(collegata))
            with mock.patch.object(tempfile, "tempdir", str(collegata)), scheduler.task_file("<Task/>") as percorso:
                self.assertEqual(Path(percorso).parent.name, "real")
                self.assertFalse(percorso.startswith("\\\\?"))
                self.assertRaises(PermissionError, os.rename, vera, Path(nome) / "moved")
            os.rmdir(collegata)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_a_folder_that_windows_would_read_as_another(self):
        """A folder called "Temp." can be made on purpose; without its dot it is a different one, chosen by somebody else."""
        with tempfile.TemporaryDirectory() as nome:
            strana = "\\\\?\\" + os.path.join(os.path.realpath(nome), "Temp.")
            os.mkdir(strana)
            try:
                with open(strana + "\\task.xml", "wb") as file:
                    self.assertRaises(RuntimeError, scheduler._real_path, file)
            finally:
                os.remove(strana + "\\task.xml")
                os.rmdir(strana)

    def test_the_background_agent_too_needs_a_protected_program(self):
        with mock.patch.object(scheduler, "unprotected_paths", return_value=[PY]), mock.patch.object(service, "_schtasks") as comando, \
                self.assertRaises(scheduler.UnprotectedProgram):
            service.install(PY, SCRIPT, 8765)
        comando.assert_not_called()

    def test_a_task_changed_before_is_refused(self):
        def cambiato(percorso):
            Path(percorso).write_text("<Task>evil</Task>", encoding="utf-16")
            return open(percorso, "rb")
        with mock.patch.object(scheduler, "_held", cambiato), self.assertRaises(RuntimeError):
            with scheduler.task_file("<Task/>"):
                self.fail("registered")

    def test_the_tasks_of_others_are_not_ours(self):
        for argomenti in (r'/d /c "C:\Program Files\WindowsMaintenanceManager\dati\scripts\a.cmd"', r'"C:\Other\tool.py" --run'):
            xml = f"<Actions><Exec><Command>C:\\gone.exe</Command><Arguments>{argomenti}</Arguments></Exec></Actions>"
            self.assertIsNone(setup.mended(xml, PY, SCRIPT, self.exists))
        self.assertIsNone(setup.mended("<Actions/>", PY, SCRIPT, self.exists))

    def repair(self, aperti):
        chiamate, righe = [], []

        def schtasks(*argomenti):
            chiamate.append((argomenti, Path(argomenti[-1]).read_text(encoding="utf-16")))
            return subprocess.CompletedProcess(argomenti, 0, b"")
        with mock.patch.object(setup, "tasks", return_value=[{"name": "\\WindowsMaintenanceManager\\A", "xml": self.xml(OLD)}]), \
                mock.patch.object(scheduler, "unprotected_paths", return_value=aperti), mock.patch.object(scheduler, "_schtasks", schtasks):
            fatte = setup.repair(PY, SCRIPT, righe.append)
        return fatte, chiamate, righe

    def test_repair_registers_again(self):
        with mock.patch.object(setup, "mended", lambda xml, python, script: self.xml(PYW)):
            fatte, chiamate, _ = self.repair([])
        self.assertEqual(fatte, 1)
        argomenti, scritto = chiamate[0]
        self.assertEqual(argomenti[:5], ("/Create", "/F", "/TN", "\\WindowsMaintenanceManager\\A", "/XML"))
        self.assertIn(PYW, scritto)
        self.assertEqual(scritto.count("<?xml"), 1)
        self.assertFalse(Path(argomenti[-1]).exists())

    def test_never_with_a_python_that_users_can_change(self):
        """The tasks run as SYSTEM: a Python anybody can replace would hand them the PC."""
        with mock.patch.object(setup, "mended", lambda xml, python, script: self.xml(PYW)):
            fatte, chiamate, righe = self.repair([PY])
        self.assertEqual((fatte, chiamate), (0, []))
        self.assertIn("Fix automatically", righe[0])


class BeforeSetup(unittest.TestCase):
    """What the setup finds open: nothing here may touch the console installed on this PC."""
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.target = Path(cartella.name)
        self.killed, self.ended, self.noted = [], [], None

    def before(self, processi, risposte=None, ostinata=False):
        vivi = [{"pid": n, "command": c} for n, c in enumerate(processi, 100)]

        def uccidi(pid):
            self.killed.append(pid)
            if not ostinata:
                vivi[:] = [p for p in vivi if p["pid"] != pid]
            return True
        with mock.patch.object(shutdown, "wmm_processes", lambda own: list(vivi)), mock.patch.object(shutdown, "kill_tree", uccidi), \
                mock.patch.object(setup, "ask", lambda porta, seconds=3.0: (risposte or {}).get(porta) if vivi or not processi else None), \
                mock.patch.object(setup, "open_port", return_value=self.noted), \
                mock.patch.object(service, "_schtasks", lambda *a: self.ended.append(a)):
            return setup.before(self.target, lambda riga: None, wait=0.1)

    def ours(self, opzioni="--hidden"):
        return f'"{PYW}" -I "{self.target}\\wmm.py" {opzioni}'

    def test_nothing_open(self):
        self.assertEqual(self.before([]), setup.READY)

    def test_an_open_console_is_closed(self):
        self.assertEqual(self.before([self.ours()], {8765: {"run_active": False}}), setup.WAS_OPEN)
        self.assertEqual(self.killed, [100])

    def test_the_background_agent_is_ended_by_task_scheduler(self):
        self.assertEqual(self.before([self.ours("--background --port 8765")]), setup.READY)
        self.assertEqual(self.ended, [("/End", "/TN", service.TASK)])

    def test_a_copy_somewhere_else_is_not_touched(self):
        self.assertEqual(self.before([rf'"{PY}" "D:\Tools\WMM\wmm.py" --port 9000']), setup.READY)
        self.assertEqual(self.killed, [])

    def test_a_run_in_progress_stops_the_setup(self):
        for opzioni, risposte in (("--hidden", {8765: {"run_active": True}}), ("--port 9100", {9100: {"run_active": True}}),
                                  ("--hidden", {8865: {"run_active": True}}), ("--run-schedule 3", {})):
            with self.subTest(opzioni):
                self.noted = 8865  # it had found its port taken
                self.assertEqual(self.before([self.ours(opzioni)], risposte), setup.BUSY)
                self.assertEqual((self.killed, self.ended), ([], []))

    def test_a_console_that_does_not_close(self):
        self.assertEqual(self.before([self.ours()], ostinata=True), setup.STILL_OPEN)
        self.assertEqual(self.before([], {8765: {"run_active": False}}), setup.STILL_OPEN)  # started with other rights: it cannot be seen


class AfterSetup(unittest.TestCase):
    def after(self, aperti=(), **opzioni):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.root = Path(cartella.name)
        for nome, valore in (("console_lang", opzioni.pop("saved", "")),):
            appsettings.save(self.root / "dati", {nome: valore}) if valore else None
        with mock.patch("wmm.swap.protect", return_value=True) as protetta, mock.patch.object(scheduler, "unprotected_paths", return_value=list(aperti)), \
                mock.patch.object(setup, "repair") as ripara, mock.patch.object(autostart, "enable") as avvio, \
                mock.patch.object(service, "status", return_value={"installed": False}):
            codice = setup.after(self.root, log=lambda riga: None, **opzioni)
        self.assertTrue(protetta.called)
        return codice, ripara, avvio

    def test_language_python_and_start(self):
        codice, ripara, avvio = self.after(lang="it", autostart=True)
        self.assertEqual(codice, 0)
        self.assertEqual(appsettings.load(self.root / "dati")["console_lang"], "it")
        self.assertEqual((self.root / runtime.PYTHON_FILE).read_text(encoding="utf-8").strip(), sys.executable)
        ripara.assert_called_once()
        avvio.assert_called_once_with(sys.executable, str(self.root / "wmm.py"), 8765)

    def test_an_update_keeps_the_language_in_use(self):
        self.after(lang="en", saved="it")
        self.assertEqual(appsettings.load(self.root / "dati")["console_lang"], "it")

    def test_nothing_said_means_ask_at_the_first_start(self):
        _, _, avvio = self.after()
        self.assertEqual(appsettings.load(self.root / "dati")["console_lang"], "")
        avvio.assert_not_called()

    def test_a_python_that_users_can_change_is_not_recorded(self):
        codice, ripara, _ = self.after(aperti=[sys.executable], autostart=True)
        self.assertEqual(codice, 1)
        self.assertFalse((self.root / runtime.PYTHON_FILE).exists())
        ripara.assert_not_called()


class Uninstall(unittest.TestCase):
    def test_tasks_rules_and_consoles_go_the_data_stays(self):
        with tempfile.TemporaryDirectory() as nome:
            root = Path(nome)
            (root / "dati").mkdir()
            (root / "dati" / "wmm.db").write_bytes(b"history")
            with mock.patch.object(scheduler, "_powershell", return_value="\\WindowsMaintenanceManager\\A") as script, \
                    mock.patch.object(shutdown, "wmm_processes", return_value=[{"pid": 7, "command": f'"{root}\\wmm.py"'}, {"pid": 8, "command": r'"D:\x\wmm.py"'}]), \
                    mock.patch.object(shutdown, "kill_tree") as uccidi, mock.patch.object(setup.subprocess, "run") as comando:
                self.assertEqual(setup.remove(root, lambda riga: None), 0)
            self.assertIn("'\\WindowsMaintenanceManager\\*'", script.call_args_list[0][0][0])
            uccidi.assert_called_once_with(7)
            regole = [c.args[0][-1] for c in comando.call_args_list]
            self.assertIn("name=" + phone.FIREWALL_RULE, regole)
            self.assertTrue(all(r.startswith("name=W") for r in regole))
            self.assertTrue((root / "dati" / "wmm.db").exists())


class Start(unittest.TestCase):
    """wmm.py: a console that is already open, a port that somebody else holds, a start nobody sees."""
    def setUp(self):
        self.cli = program()

    def listening(self):
        presa = socket.socket()
        self.addCleanup(presa.close)
        presa.bind(("127.0.0.1", 0))
        presa.listen()
        return presa.getsockname()[1]

    def test_an_open_console_is_shown(self):
        with tempfile.TemporaryDirectory() as nome, mock.patch.object(self.cli.webbrowser, "open") as apre:
            self.cli.DATA_DIR = Path(nome)
            self.assertFalse(self.cli.open_console(None))  # no note
            porta = self.listening()
            setup.note(Path(nome), porta)
            self.assertTrue(self.cli.open_console(None))
            self.assertTrue(self.cli.open_console(porta, False))
            self.assertFalse(self.cli.open_console(porta + 1))  # another port on purpose: another console
        apre.assert_called_once_with(f"http://127.0.0.1:{porta}/")

    def test_a_false_console_is_not_shown(self):
        """A program that answers on the port and says it is a console could ask for the password on its page."""
        with tempfile.TemporaryDirectory() as nome:
            cartella, porta = Path(nome), self.listening()
            setup.note(cartella, porta)
            vera = setup.json.loads((cartella / setup.NOTE).read_text(encoding="utf-8"))
            self.assertEqual(setup.open_port(cartella), porta)
            for falsa in ({"pid": os.getppid()}, {"started": vera["started"] + 1}, {"started": 0}, {"pid": "x"}, {"port": 1}):
                (cartella / setup.NOTE).write_text(setup.json.dumps({**vera, **falsa}), encoding="utf-8")
                self.assertIsNone(setup.open_port(cartella), falsa)

    def test_another_program_on_the_port(self):
        # Not one that Windows picks: up there it keeps whole blocks of ports for Hyper-V and Docker, and the spare ones can all be in them.
        porta = next(p for p in range(21000, 41000, 500) if all(health.check_port(x)["status"] == "ok" for x in setup.ports(p)[:3]))
        with socket.socket() as occupata:
            occupata.bind(("127.0.0.1", porta))
            occupata.listen()
            self.assertIn(self.cli.free_port(porta), setup.ports(porta)[1:])
            self.cli.FIXED_PORT = True  # the check after an update waits on that port, and no other
            self.assertEqual(self.cli.free_port(porta), porta)

    def test_who_answers_must_be_a_console(self):
        with socket.socket() as chiusa:
            chiusa.bind(("127.0.0.1", 0))
            self.assertIsNone(setup.ask(chiusa.getsockname()[1], 0.5))

    def test_hidden_start_before_the_rights(self):
        """In Program Files the log cannot be written until Windows gives the administrator rights."""
        with tempfile.TemporaryDirectory() as nome, mock.patch.object(self.cli.sys, "stdout"), mock.patch.object(self.cli.sys, "stderr"), \
                mock.patch.object(self.cli.subprocess.Popen, "__init__", self.cli.subprocess.Popen.__init__):
            (Path(nome) / "file").write_text("")
            self.cli.DATA_DIR = Path(nome) / "file" / "dati"  # cannot be created
            self.cli.CONSOLE_LOG = self.cli.DATA_DIR / "wmm-console.log"
            self.cli.go_hidden()
            self.assertEqual(self.cli.sys.stdout.name, os.devnull)
            self.cli.sys.stdout.close()

    def test_the_windowless_twin_is_the_same_python(self):
        """Started with pythonw.exe while python.exe is recorded: one process, not two."""
        cartella = os.path.dirname(sys.executable)
        for registrato, chiamate in ((os.path.join(cartella, "other.exe"), 0), (r"C:\Elsewhere\python.exe", 1)):
            with mock.patch.object(runtime, "configured", return_value=registrato), mock.patch.object(self.cli, "open_console", return_value=True), \
                    mock.patch.object(self.cli.subprocess, "call", return_value=0) as chiama:
                self.assertEqual(self.cli.main(["--no-browser"]), 0)
            self.assertEqual(chiama.call_count, chiamate)

    def test_the_modules_of_powershell_7_stay_out(self):
        buone = [r"C:\Users\a\Documents\WindowsPowerShell\Modules", r"C:\WINDOWS\system32\WindowsPowerShell\v1.0\Modules", r"D:\Tools\Modules"]
        sette = [r"C:\Users\a\Documents\PowerShell\Modules", r"C:\Program Files\PowerShell\Modules", r"c:\program files\powershell\7\Modules"]
        self.assertEqual(self.cli.windows_powershell_modules(";".join(sette + buone)), ";".join(buone))
        self.assertIn("PSModulePath", Package.PS1)

    def test_words_exist_in_both_languages(self):
        self.assertEqual(set(setup.WORDS["it"]), set(setup.WORDS["en"]))


class Package(unittest.TestCase):
    """The three places that install Python say the same thing, and the setup speaks both languages."""
    ISS = (ROOT / "packaging" / "WindowsMaintenanceManager.iss").read_text(encoding="utf-8-sig")
    PS1 = (ROOT / "wmm" / "prepare.ps1").read_text(encoding="utf-8-sig")

    def test_the_same_python_everywhere(self):
        self.assertIn(f'$Version = "{runtime.INSTALLER_VERSION}"', self.PS1)
        self.assertIn(f'$Sha256 = "{runtime.INSTALLER_SHA256}"', self.PS1)
        self.assertIn(f'$WingetId = "{runtime.WINGET_ID}"', self.PS1)
        self.assertIn(f'#define PythonVersion "{runtime.INSTALLER_VERSION}"', self.ISS)
        self.assertIn(f'#define PythonSha256 "{runtime.INSTALLER_SHA256}"', self.ISS)
        self.assertIn(runtime.WINGET_ID, self.ISS)
        for testo in (self.PS1.replace("$Version", runtime.INSTALLER_VERSION), self.ISS.replace('" + PythonVersion + "', runtime.INSTALLER_VERSION)):
            self.assertIn(runtime.INSTALLER_URL, testo)

    def test_an_installer_that_is_not_the_published_one_never_runs(self):
        with tempfile.NamedTemporaryFile(delete=False) as file:
            file.write(b"not python")
        self.addCleanup(os.remove, file.name)
        self.assertFalse(runtime.hash_ok(file.name))

    def test_every_message_in_both_languages(self):
        testi = {lingua: set(re.findall(rf"^{lingua}\.(\w+)=.", self.ISS, re.M)) for lingua in ("english", "italian")}
        self.assertEqual(testi["english"], testi["italian"])
        usati = set(re.findall(r"CustomMessage\('(\w+)'\)", self.ISS)) | set(re.findall(r"\{cm:(\w+)\}", self.ISS)) - {"CreateDesktopIcon", "AdditionalIcons"}
        self.assertEqual(usati, testi["english"])
        parole = re.findall(r"^  (\w+)\s+= ", self.PS1, re.M)
        self.assertEqual(sorted(parole[:len(parole) // 2]), sorted(parole[len(parole) // 2:]))
        self.assertTrue(set(re.findall(r"\$\(?\$?Words\.(\w+)", self.PS1)) <= set(parole))

    def test_the_exit_codes_are_the_same(self):
        for nome, valore in (("Busy", setup.BUSY), ("StillOpen", setup.STILL_OPEN), ("WasOpen", setup.WAS_OPEN)):
            self.assertRegex(self.ISS, rf"(?m)^  {nome} = {valore};")
        self.assertIn(setup.UNINSTALL_KEY.split("{")[1].split("}")[0], self.ISS)

    def test_uninstalling_keeps_the_data_unless_asked(self):
        self.assertIn("MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES", self.ISS)
        self.assertNotIn(r"{app}\dati", self.ISS.split("[UninstallDelete]")[1].split("[Tasks]")[0])

    def test_the_icon_is_the_one_the_tool_draws(self):
        descrizione = importlib.util.spec_from_file_location("make_icon", ROOT / "tools" / "make_icon.py")
        modulo = importlib.util.module_from_spec(descrizione)
        descrizione.loader.exec_module(modulo)
        self.assertEqual((ROOT / "wmm" / "wmm.ico").read_bytes()[:6], modulo.icon()[:6])
        self.assertEqual(len(modulo.png(256)) > 200, True)

    def test_the_launcher_and_the_trial_script(self):
        bat = (ROOT / "start_wmm.bat").read_bytes()
        self.assertNotIn(b"\n", bat.replace(b"\r\n", b""))  # cmd.exe loses its labels in a file with bare line feeds
        self.assertIn(rb"wmm\prepare.ps1", bat)
        prova = (ROOT / "tests" / "setup" / "try_setup.ps1").read_text(encoding="utf-8")
        self.assertLess(prova.index('GITHUB_ACTIONS -ne "true"'), prova.index("Remove-Python"))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_prepare_finds_a_python(self):
        with tempfile.TemporaryDirectory() as nome:
            uscita = Path(nome) / "python.txt"
            esito = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "wmm" / "prepare.ps1"), "-Find", "-Out", str(uscita)],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
            if esito.returncode:
                self.skipTest("no Python installed in Windows")
            self.assertTrue(Path(uscita.read_text(encoding="oem").strip()).is_file())

