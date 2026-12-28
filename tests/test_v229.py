"""Tests for 2.29: the program can be removed, whatever put it on the PC. Files are deleted for real, in temporary folders; the
registry is a key of the test in HKEY_CURRENT_USER; tasks, firewall rules, processes and installers are never the real ones."""
import os
import re
import secrets
import shlex
import subprocess
import tempfile
import threading
import unittest
import winreg
from pathlib import Path
from unittest import mock

from tests import test_v29
from tests.test_v226 import ROOT, program
from wmm import APP_NAME, VERSION, installer, setup, swap, uninstall
from wmm.agent import accounts, bulk, scheduler, shutdown, updater
from wmm.server import permissions

CODE = "{11111111-2222-3333-4444-555555555555}"


def remove_key(key: str) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        figli = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    for f in figli:
        remove_key(key + "\\" + f)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


class Base(unittest.TestCase):
    """An installation in a temporary "Program Files", with its list of Windows > Installed apps."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.base = Path(cartella.name).resolve()
        self.programs = self.base / "Program Files"
        self.root = self.programs / "WindowsMaintenanceManager"
        self.fill(self.root)
        prova = rf"SOFTWARE\WMM-Test-{secrets.token_hex(6)}"
        winreg.CreateKey(winreg.HKEY_CURRENT_USER, prova + r"\Uninstall").Close()
        self.addCleanup(remove_key, prova)
        self.key = prova + r"\Uninstall"
        self.patch(mock.patch.object(uninstall, "HIVE", winreg.HKEY_CURRENT_USER))
        self.patch(mock.patch.object(uninstall, "LIST", self.key))
        self.patch(mock.patch.dict(os.environ, {"ProgramFiles": str(self.programs)}))
        self.msi = self.patch(mock.patch.object(updater, "msi_installed", return_value=False))

    def patch(self, p):
        self.addCleanup(p.stop)
        return p.start()

    @staticmethod
    def fill(root: Path) -> None:
        (root / "wmm" / "agent" / "__pycache__").mkdir(parents=True)
        (root / "wmm" / "__init__.py").write_text(f'VERSION = "{VERSION}"')
        (root / "wmm" / "agent" / "__pycache__" / "a.pyc").write_bytes(b"x" * 4096)
        (root / "wmm.old").mkdir()
        (root / "__pycache__").mkdir()
        (root / "dati" / "tls").mkdir(parents=True)
        (root / "dati" / "wmm.db").write_bytes(b"history")
        for nome in (*swap.FILES, "python.path"):
            (root / nome).write_text("x")

    def entry(self, nome: str) -> dict:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key + "\\" + nome) as k:
                return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}
        except OSError:
            return {}

    def write(self, nome: str, **valori) -> None:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.key + "\\" + nome) as k:
            for n, v in valori.items():
                winreg.SetValueEx(k, n, 0, winreg.REG_DWORD if isinstance(v, int) else winreg.REG_SZ, v)

    def by_setup(self) -> None:
        (self.root / "unins000.exe").write_bytes(b"MZ")
        self.write(uninstall.SETUP, InstallLocation=str(self.root) + "\\", UninstallString=f'"{self.root}\\unins000.exe"')

    def by_msi(self) -> Path:
        root = self.programs / "Windows Maintenance Manager"
        self.fill(root)
        self.write("{99999999-2222-3333-4444-555555555555}", DisplayName="Another program", WindowsInstaller=1)
        self.write(CODE, DisplayName=APP_NAME, WindowsInstaller=1)
        self.msi.return_value = True
        return root


class Kind(Base):
    def test_who_put_it_there(self):
        self.assertEqual(uninstall.kind(self.root), "copy")
        self.assertEqual(uninstall.kind(self.by_msi()), "msi")
        self.by_setup()
        self.assertEqual(uninstall.kind(self.root), "setup")

    def test_a_folder_is_not_an_installation(self):
        self.assertEqual(uninstall.kind(self.base / "Downloads" / "WMMS"), "folder")
        (self.root / ".git").mkdir()  # the project itself, wherever it is
        self.assertEqual(uninstall.kind(self.root), "folder")

    def test_the_uninstaller_of_the_setup_must_be_there(self):
        self.by_setup()
        (self.root / "unins000.exe").unlink()
        self.assertEqual(uninstall.kind(self.root), "copy")

    def test_the_setup_of_another_folder(self):
        self.write(uninstall.SETUP, InstallLocation=r"D:\Elsewhere", UninstallString=r'"D:\Elsewhere\unins000.exe"')
        self.assertEqual(uninstall.kind(self.root), "copy")


class InstalledApps(Base):
    """A copy made without the setup is in the list of Windows > Installed apps, with an uninstaller that works."""

    def test_the_copy_is_in_the_list(self):
        self.assertTrue(uninstall.register(self.root, r"C:\Program Files\Python312\python.exe"))
        voce = self.entry(uninstall.COPY)
        self.assertEqual((voce["DisplayName"], voce["DisplayVersion"], voce["InstallLocation"]), (APP_NAME, VERSION, str(self.root)))
        self.assertEqual((voce["NoModify"], voce["NoRepair"]), (1, 1))
        self.assertGreater(voce["EstimatedSize"], 0)
        for nome, attese in (("UninstallString", (True, False)), ("QuietUninstallString", (True, True))):
            python, isolato, script, *opzioni = [p.strip('"') for p in shlex.split(voce[nome], posix=False)]
            self.assertEqual(Path(python).parent, Path(r"C:\Program Files\Python312"))
            self.assertEqual((isolato, script), ("-I", str(self.root / "wmm.py")))
            lette = program().build_parser().parse_args(opzioni)
            self.assertEqual((lette.uninstall, lette.quiet), attese)

    def test_it_is_written_only_when_something_changes(self):
        self.assertTrue(uninstall.register(self.root, "python.exe"))
        self.assertFalse(uninstall.register(self.root, "python.exe"))
        self.write(uninstall.COPY, DisplayVersion="2.0.0")
        self.assertTrue(uninstall.register(self.root, "python.exe"))
        self.assertEqual(self.entry(uninstall.COPY)["DisplayVersion"], VERSION)
        self.assertTrue(uninstall.register(self.root, "other.exe"))  # Python was replaced: the old command would not start

    def test_one_line_only_when_the_setup_comes_later(self):
        uninstall.register(self.root, "python.exe")
        self.by_setup()
        self.assertFalse(uninstall.register(self.root, "python.exe"))
        self.assertEqual(self.entry(uninstall.COPY), {})

    def test_a_folder_is_not_in_the_list(self):
        self.assertFalse(uninstall.register(self.base, "python.exe"))
        self.assertFalse(uninstall.register(self.by_msi(), "python.exe"))
        self.assertEqual(self.entry(uninstall.COPY), {})

    def test_every_start_keeps_it_up_to_date(self):
        cli = program()
        with mock.patch.object(uninstall, "register") as registra, mock.patch.object(setup, "repair"), mock.patch.object(setup, "show_version"):
            cli.put_in_order()
            for t in threading.enumerate():
                if t.name == "wmm-repair":
                    t.join(10)
        registra.assert_called_once_with(cli.ROOT, cli.sys.executable)


class Erase(Base):
    def test_the_program_goes_the_data_stays(self):
        (self.root / "my notes.txt").write_text("mine")
        self.assertEqual(uninstall.erase(self.root, False), [])
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["dati", "my notes.txt"])
        self.assertEqual((self.root / "dati" / "wmm.db").read_bytes(), b"history")

    def test_everything_when_asked(self):
        solo_lettura = self.root / "dati" / "tls" / "key.pem"
        solo_lettura.write_text("k")
        solo_lettura.chmod(0o444)
        self.assertEqual(uninstall.erase(self.root, True), [])
        self.assertFalse(self.root.exists())
        self.assertTrue(self.programs.exists())

    def test_what_a_link_points_to_is_not_ours(self):
        fuori = self.base / "photos"
        fuori.mkdir()
        (fuori / "one.jpg").write_bytes(b"photo")
        for dove in (self.root / "wmm.new", self.root / "dati" / "linked"):
            subprocess.run(["cmd", "/c", "mklink", "/J", str(dove), str(fuori)], check=True, capture_output=True)
        self.assertEqual(uninstall.erase(self.root, True), [])
        self.assertFalse(self.root.exists())
        self.assertEqual((fuori / "one.jpg").read_bytes(), b"photo")

    def test_what_cannot_be_deleted_is_said(self):
        with (self.root / "dati" / "wmm.db").open("rb"), mock.patch.object(uninstall, "PATIENCE", 0.2):
            rimasti = uninstall.erase(self.root, True)
        self.assertEqual(rimasti, [str(self.root / "dati")])
        self.assertFalse((self.root / "wmm").exists())


class Run(Base):
    """`wmm.py --uninstall`, from Windows, from the console and without questions."""

    def go(self, root=None, answers=(), busy=False, **opzioni):
        self.said, self.asked, risposte = [], [], list(answers)

        def chiedi(testo):
            self.asked.append(testo)
            return risposte.pop(0)
        with mock.patch.object(uninstall, "ask", side_effect=chiedi), mock.patch.object(uninstall, "say", side_effect=self.said.append), \
                mock.patch.object(setup, "busy", return_value=busy), mock.patch.object(setup, "remove", return_value=0) as tracce, \
                mock.patch.object(uninstall, "close") as chiudi, mock.patch.object(uninstall.subprocess, "Popen") as avvia, \
                mock.patch.object(uninstall, "on_desktop", return_value=True):
            codice = uninstall.main(root or self.root, log=lambda riga: None, **opzioni)
        self.traces, self.closed, self.started = tracce, chiudi, avvia
        return codice

    def test_no_means_nothing_happens(self):
        self.assertEqual(self.go(answers=[False]), uninstall.CANCELLED)
        self.traces.assert_not_called()
        self.assertTrue((self.root / "wmm.py").exists())

    def test_the_two_questions(self):
        uninstall.register(self.root, "python.exe")
        self.assertEqual(self.go(answers=[True, False]), 0)
        self.traces.assert_called_once()
        self.assertEqual(len(self.asked), 2)
        self.assertEqual([p.name for p in self.root.iterdir()], ["dati"])
        self.assertEqual(self.entry(uninstall.COPY), {})
        self.assertIn(str(self.root / "dati"), self.said[-1])  # where the history is

    def test_with_the_data(self):
        self.assertEqual(self.go(answers=[True, True]), 0)
        self.assertFalse(self.root.exists())

    def test_quiet_asks_nothing_and_keeps_the_data(self):
        self.assertEqual(self.go(quiet=True), 0)
        self.assertEqual((self.asked, self.said), ([], []))
        self.assertTrue((self.root / "dati" / "wmm.db").exists())
        self.assertFalse((self.root / "wmm").exists())

    def test_from_the_console_it_waits_for_its_end(self):
        self.assertEqual(self.go(pid=4321, delete_data=True), 0)
        self.closed.assert_called_once_with(4321)
        self.assertEqual(self.asked, [])  # already asked in the page
        self.assertEqual(len(self.said), 1)
        self.assertFalse(self.root.exists())

    def test_never_in_the_middle_of_a_maintenance(self):
        self.assertEqual(self.go(answers=[True, True], busy=True), setup.BUSY)
        self.traces.assert_not_called()
        self.assertTrue((self.root / "wmm.py").exists())
        self.assertEqual(len(self.said), 1)

    def test_a_folder_is_left_alone(self):
        """Its console may stand next to an installed one, whose tasks are not its business."""
        cartella = self.base / "Downloads"
        self.fill(cartella)
        self.assertEqual(self.go(cartella), uninstall.REFUSED)
        self.traces.assert_not_called()
        self.assertTrue((cartella / "wmm.py").exists())

    def test_the_setup_has_its_own(self):
        self.by_setup()
        exe = str(self.root / "unins000.exe")
        for opzioni, attesi in (({}, [exe]), ({"pid": 5}, [exe, "/SILENT", "/NORESTART", "/KEEPDATA"]), ({"pid": 5, "delete_data": True}, [exe, "/SILENT", "/NORESTART", "/DELETEDATA"]),
                                ({"quiet": True}, [exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/KEEPDATA"])):
            self.assertEqual(self.go(**opzioni), 0)
            self.assertEqual(self.started.call_args[0][0], attesi)
            self.traces.assert_not_called()
        self.assertTrue((self.root / "wmm.py").exists())

    def test_windows_installer_too(self):
        root = self.by_msi()
        for opzioni, attesi in (({}, ["msiexec", "/x", CODE]), ({"pid": 5, "delete_data": True}, ["msiexec", "/x", CODE, "/qb!", "/norestart", "DELETEDATA=1"]),
                                ({"quiet": True}, ["msiexec", "/x", CODE, "/qn", "/norestart"])):
            self.assertEqual(self.go(root, **opzioni), 0)
            self.assertEqual(self.started.call_args[0][0], attesi)
        self.assertTrue((root / "wmm.py").exists())


class Traces(unittest.TestCase):
    """setup.remove, which the three uninstallers share."""

    def remove(self, processi, genitori):
        with tempfile.TemporaryDirectory() as nome:
            root = Path(nome)
            (root / "wmm" / "__pycache__").mkdir(parents=True)
            (root / "wmm" / "__pycache__" / "x.pyc").write_bytes(b"x")
            (root / "dati").mkdir()
            processi = [dict(p, command=f'"{root}\\wmm.py"') for p in processi]
            with mock.patch.object(scheduler, "_powershell", return_value="") as script, mock.patch.object(shutdown, "wmm_processes", return_value=processi), \
                    mock.patch.object(shutdown, "kill_tree") as albero, mock.patch.object(setup.subprocess, "run") as comando, \
                    mock.patch.object(setup, "_parents", return_value=genitori):
                self.assertEqual(setup.remove(root, lambda riga: None), 0)
            self.assertFalse((root / "wmm" / "__pycache__").exists())  # Windows Installer would leave the folder behind
            return root, script, albero, [c.args[0] for c in comando.call_args_list]

    def test_the_console_that_started_the_uninstaller(self):
        """Closing it with everything it started would close the uninstaller halfway."""
        _, _, albero, comandi = self.remove([{"pid": 70}, {"pid": 90}], {os.getpid(): 80, 80: 70, 90: 1})
        albero.assert_called_once_with(90)
        self.assertIn(["taskkill", "/F", "/PID", "70"], comandi)

    def test_the_tasks_of_another_installation_stay(self):
        root, script, _, _ = self.remove([], {})
        testo = script.call_args_list[0][0][0]
        self.assertIn(f"$args_root = '{root}'", testo)
        self.assertIn('-ne "$args_root\\wmm.py" -and (Test-Path', testo)

    def test_a_run_in_progress(self):
        with tempfile.TemporaryDirectory() as nome:
            aperta = {"pid": 1, "command": f'"{nome}\\wmm.py"'}
            for processi, risposta, atteso in (([], None, False), ([dict(aperta, command=aperta["command"] + " --run-schedule 3")], None, True),
                                               ([aperta], {"run_active": True}, True), ([aperta], {}, False)):
                with mock.patch.object(shutdown, "wmm_processes", return_value=processi), mock.patch.object(setup, "ask", return_value=risposta):
                    self.assertEqual(setup.busy(Path(nome)), atteso)


class Packages(unittest.TestCase):
    ISS = (ROOT / "packaging" / "WindowsMaintenanceManager.iss").read_text(encoding="utf-8-sig")
    WXS = (ROOT / "packaging" / "wmm.wxs").read_text(encoding="utf-8")

    def test_the_setup_does_not_cut_a_maintenance(self):
        inizio = self.ISS.split("function InitializeUninstall")[1].split("\nend;")[0]
        self.assertIn("--busy", inizio)
        self.assertIn("Code = Busy", inizio)
        self.assertIn("Result := False", inizio)

    def test_the_setup_takes_the_answer_of_the_console(self):
        risposta = self.ISS.split("function DataToo")[1].split("\nend;")[0]
        for parola in ("'/DELETEDATA'", "'/KEEPDATA'", "MB_DEFBUTTON2", "IDNO)"):
            self.assertIn(parola, risposta)
        self.assertIn("if DataToo() then", self.ISS.split("procedure CurUninstallStepChanged")[1])
        self.assertIn(r'Name: "{app}\__pycache__"', self.ISS.split("[UninstallDelete]")[1].split("[Tasks]")[0])

    def action(self, nome):
        return re.search(rf'<CustomAction Id="{nome}".*?/>', self.WXS, re.S).group(0), re.search(rf'<Custom Action="{nome}".*?Condition="(.*?)" />', self.WXS).group(1)

    def test_windows_installer_removes_what_the_console_registered(self):
        azione, quando = self.action("RemoveTraces")
        self.assertIn("--before-uninstall", azione)
        self.assertIn('Impersonate="no"', azione)
        self.assertIn('Return="ignore"', azione)  # a broken Python must not leave a program that cannot be removed
        self.assertIn("REMOVE=&quot;ALL&quot;", quando)

    def test_an_update_is_not_a_removal(self):
        """Windows Installer updates by removing the old version: schedules and background agent must survive it."""
        for nome in ("RemoveTraces", "RemoveBackground", "RemoveData"):
            self.assertIn("NOT UPGRADINGPRODUCTCODE", self.action(nome)[1], nome)

    def test_the_data_only_when_asked_and_only_at_the_end(self):
        azione, quando = self.action("RemoveData")
        self.assertIn("DELETEDATA=&quot;1&quot;", quando)
        self.assertIn('Execute="commit"', azione)  # not if the removal fails and everything goes back
        self.assertIn('<Property Id="DELETEDATA" Secure="yes" />', self.WXS)

    def test_without_python_it_can_still_be_removed(self):
        self.assertIn('Launch Condition="Installed OR PYTHONEXE"', self.WXS)


class Api(test_v29.ApiBase):
    FACTS = {"kind": "copy", "root": r"C:\Program Files\WindowsMaintenanceManager", "data_dir": "d", "data_size": 10, "tasks": ["A"], "decoys": 0, "blocked": [], "refusal": ""}

    def setUp(self):
        super().setUp()
        self.facts = self.patch(mock.patch.object(uninstall, "facts", return_value=dict(self.FACTS)))
        self.launch = self.patch(mock.patch.object(uninstall, "launch"))
        self.closing = self.patch(mock.patch.object(type(self.agent), "_schedule_shutdown"))
        self.agent.admin, self.agent.preview = True, False

    def patch(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def ask(self, corpo):
        return self.call("POST", "/agent/uninstall", corpo)[:2]

    def test_what_goes_and_what_stays(self):
        stato, dati = self.call("GET", "/agent/uninstall")[:2]
        self.assertEqual((stato, dati["kind"], dati["tasks"]), (200, "copy", ["A"]))

    def test_the_console_closes_and_the_removal_starts(self):
        stato, dati = self.ask({"confirmed": True, "delete_data": True})
        self.assertEqual((stato, dati["removing"], dati["kind"]), (200, True, "copy"))
        self.assertEqual(self.launch.call_args[0][1:], (True, os.getpid()))
        self.closing.assert_called_once()
        self.assertEqual(self.agent.store.runs(self.agent.machine_id, limit=1)[0]["action_id"], "agent.uninstall")

    def test_the_data_stays_unless_asked(self):
        for corpo in ({"confirmed": True}, {"confirmed": True, "delete_data": "yes"}):
            self.ask(corpo)
            self.assertIs(self.launch.call_args[0][1], False)

    def test_refusals(self):
        self.assertEqual(self.ask({})[0], 400)
        with mock.patch.object(type(self.agent.jobs), "busy", new_callable=mock.PropertyMock, return_value=True):
            self.assertEqual(self.ask({"confirmed": True})[0], 409)
        self.facts.return_value = dict(self.FACTS, kind="folder", refusal="This console runs from a folder.")
        self.assertEqual(self.ask({"confirmed": True})[0], 409)
        self.facts.return_value = dict(self.FACTS)
        self.agent.admin = False
        self.assertEqual(self.ask({"confirmed": True})[0], 409)
        self.launch.assert_not_called()

    def test_preview_changes_nothing(self):
        self.agent.preview = True
        stato, dati = self.ask({"confirmed": True})
        self.assertEqual((stato, dati.get("preview")), (200, True))
        self.launch.assert_not_called()
        self.closing.assert_not_called()

    def test_only_administrators(self):
        for nome in ("removal_get", "removal_post"):
            servono = permissions.RULES[nome]
            servono = {servono} if isinstance(servono, str) else set(servono)
            self.assertEqual({r for r, d in accounts.BUILTIN.items() if servono <= set(d["permissions"])}, {"admin"}, nome)

    def test_not_in_a_list_of_programs_to_remove(self):
        """It would close the console that is working through the list."""
        voce = {"id": "x", "name": APP_NAME, "uninstall": "x", "broken": False}
        with mock.patch.object(type(self.agent), "_installed", return_value=voce), mock.patch.object(bulk.Queue, "start") as parte:
            with self.assertRaisesRegex(Exception, "Settings"):
                self.agent.remove_programs(["x"], True)
        parte.assert_not_called()


class Words(unittest.TestCase):
    def test_both_languages(self):
        self.assertEqual(set(setup.WORDS["it"]), set(setup.WORDS["en"]))
        for lingua in setup.WORDS.values():
            for nome in ("remove", "remove_data", "removed", "removed_kept", "removed_left", "not_installed"):
                self.assertTrue(lingua[nome])

    def test_the_target_is_the_one_of_the_installer(self):
        self.assertEqual(installer.default_target({"ProgramFiles": r"X:\P"}), Path(r"X:\P\WindowsMaintenanceManager"))


if __name__ == "__main__":
    unittest.main()
