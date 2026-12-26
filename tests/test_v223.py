"""Tests for 2.23: printers, time of use, the rescue USB drive. No printer of this PC is touched (the spooler is given by the
tests), nobody is measured, and the rescue menu runs with WMM_TRY=1: it prints its commands instead of running them."""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests import test_api
from tests.test_v222 import wait_for
from wmm.agent import actions, printers, rescue, undo, usage, verify
from wmm.server import routes223


class FakeSpooler:
    def __init__(self, *stampanti):
        self.p = [dict({"port": "USB001", "driver": "Foo", "location": "", "attributes": 0, "status": 0, "jobs": 0}, **p) for p in stampanti]
        self.code, self.done, self.usata = {}, [], self.p[0]["name"] if self.p else ""

    def printers(self):
        return self.p

    def default(self):
        return self.usata

    def jobs(self, nome):
        if nome not in self.code:
            raise printers.PrinterError("no answer")
        return self.code[nome]

    def set_default(self, nome):
        self.usata = nome

    def __getattr__(self, nome):  # command, job, remove, test_page, connect
        return lambda *a: self.done.append((nome,) + a)


def document(numero, stato=0, **k):
    return dict({"id": numero, "document": "Referto Rossi.pdf", "user": "anna", "status": stato, "pages": 3, "printed": 1, "size": 9, "submitted": "2026-12-26T10:00:00+01:00"}, **k)


class PrinterTests(unittest.TestCase):
    def test_what_each_printer_needs(self):
        casi = {0: ("ok", "Ready"), 0x8 | 0x1: ("error", "Paper jam"), 0x10: ("error", "Paper missing or not right"), 0x80: ("error", "Not reachable"), 0x1: ("warning", "Paused"), 0x20000: ("warning", "Little ink or toner left"), 0x400: ("busy", "Printing")}
        for flag, atteso in casi.items():
            s = printers.state({"attributes": 0, "status": flag, "jobs": 0})
            self.assertEqual((s["tone"], s["text"]), atteso)
            self.assertEqual(bool(s["todo"]), s["tone"] in ("error", "warning"))
        self.assertEqual(printers.state({"attributes": printers.WORK_OFFLINE, "status": 0, "jobs": 2})["text"], "Set to work offline")
        self.assertEqual(printers.state({"attributes": 0, "status": 0, "jobs": 2})["text"], "Documents waiting")

    def test_the_list(self):
        s = FakeSpooler({"name": "PDF", "port": "PORTPROMPT:"}, {"name": "Zeta", "jobs": 1}, {"name": "\\\\srv\\Alfa", "attributes": 0x10, "jobs": 1})
        s.code["Zeta"] = [document(4, 0x2)]
        s.usata = "Zeta"
        righe = printers.listing(True, s)
        self.assertEqual([(p["name"], p["virtual"], p["network"], p["default"]) for p in righe], [("Zeta", False, False, True), ("\\\\srv\\Alfa", False, True, False), ("PDF", True, False, False)])
        self.assertEqual((righe[0]["jobs"][0]["title"], righe[0]["jobs"][0]["error"], righe[0]["jobs"][0]["state"]), ("Referto Rossi.pdf", True, "Error"))
        self.assertEqual((righe[1]["jobs"], righe[1]["waiting"]), ([], 1))  # its server does not answer
        senza = json.dumps(printers.listing(False, s))
        self.assertFalse("Rossi" in senza or "anna" in senza)

    def test_commands(self):
        s = FakeSpooler({"name": "HP", "jobs": 2}, {"name": "PDF", "port": "PORTPROMPT:"})
        printers.command("HP", "pause", s)
        self.assertEqual(printers.command("HP", "purge", s), {"documents": 2})
        printers.job("HP", 7, "cancel", s)
        printers.test_page("HP", s)
        self.assertEqual(s.done, [("command", "HP", 1), ("command", "HP", 3), ("job", "HP", 7, 5), ("test_page", "HP")])
        for sbagliato in (lambda: printers.command("Nobody", "pause", s), lambda: printers.command(None, "pause", s), lambda: printers.job("HP", True, "cancel", s), lambda: printers.job("HP", "7", "cancel", s),
                          lambda: printers.test_page("PDF", s)):
            with self.assertRaises(printers.PrinterError):
                sbagliato()
        self.assertEqual(len(s.done), 4)

    def test_undo_of_the_default_and_of_a_network_printer(self):
        s = FakeSpooler({"name": "HP"}, {"name": "\\\\srv\\Alfa", "attributes": 0x10})
        with mock.patch.object(printers, "Spooler", lambda: s), mock.patch.object(undo, "before_write"), mock.patch("winreg.CreateKeyEx"), mock.patch("winreg.SetValueEx"):
            diario = undo.begin()
            try:
                printers.set_default("\\\\srv\\Alfa")
                printers.remove("\\\\srv\\Alfa")
                s.p.pop()
            finally:
                undo.end()
            modifiche = json.loads(json.dumps(undo.finished(diario)))
            self.assertEqual({m["kind"] for m in modifiche}, {"default_printer", "printer_connection"})
            self.assertTrue(all(undo.describe(m) for m in modifiche))
            self.assertEqual(undo.restore(modifiche), (2, []))
        self.assertEqual((s.usata, s.done), ("HP", [("remove", "\\\\srv\\Alfa", True), ("connect", "\\\\srv\\Alfa")]))

    def test_a_local_printer_leaves_no_undo(self):
        s = FakeSpooler({"name": "HP"})
        diario = undo.begin()
        try:
            self.assertEqual(printers.remove("HP", s), {"network": False})
        finally:
            undo.end()
        self.assertEqual(undo.finished(diario), [])

    def test_the_spooler_of_this_pc(self):
        try:
            righe = printers.listing()
        except printers.PrinterError as e:
            self.skipTest(str(e))  # the print service is off here
        self.assertTrue(all(p["name"] and p["state"]["text"] for p in righe))
        with self.assertRaises(printers.PrinterError):
            printers.command("a printer that does not exist", "pause")


class MeterTests(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.d = Path(cartella.name)
        self.ora = datetime(2026, 12, 26, 12, 0, 0).timestamp()
        self.stato = {"session": 1, "people": [(1, "marta")], "program": "C:\\Users\\marta\\Foo\\foo.exe", "present": True}
        self.m = usage.Meter(self.d, lambda: self.stato, lambda p: os.path.basename(p)[:-4].title(), lambda: self.ora)
        self.addCleanup(lambda: self.m._stop.set())

    def test_off_until_someone_turns_it_on(self):
        self.assertFalse(self.m.enabled())
        self.assertEqual(self.m.view(7)["people"], [])
        self.assertFalse(self.m.path.exists())  # looking does not create anything
        with mock.patch.object(self.m, "start") as parte:
            self.m.turn(True)
            parte.assert_called_once()
        self.assertTrue(self.m.enabled())
        self.m.turn(False)
        self.assertFalse(self.m.enabled())

    def test_people_and_programs(self):
        for _ in range(4):
            self.m.sample()
        self.stato.update(program="C:\\Bar\\bar.exe", people=[(1, "marta"), (3, "ugo")])
        self.m.sample()
        self.stato["present"] = False  # nobody at the keyboard; who is on Remote Desktop is still there
        self.m.sample()
        self.ora += 86400
        self.stato.update(present=True, people=[(1, "marta")])
        self.m.sample()
        v = self.m.view(7)
        self.assertEqual([(p["name"], p["seconds"], p["days"][-2:]) for p in v["people"]], [("marta", 180, [150, 30]), ("ugo", 60, [60, 0])])
        self.assertEqual(v["people"][0]["programs"], [{"name": "Foo", "seconds": 120}, {"name": "Bar", "seconds": 60}])
        self.assertEqual(v["people"][1]["programs"], [])
        self.assertEqual((len(v["days"]), v["days"][-1]), (7, "2026-12-27"))
        self.assertEqual(self.m.view(1)["people"][0]["seconds"], 30)
        self.assertNotIn(b"Users", self.m.path.read_bytes())  # no path, no title
        self.ora += 200 * 86400
        self.m.sample()
        self.assertEqual(self.m.view(30)["people"][0]["days"][-1], 30)
        self.m.erase()
        self.assertEqual(self.m.view(30)["people"], [])

    def test_old_days_go(self):
        self.m.sample()
        self.m.flush()
        self.ora += (usage.KEEP_DAYS + 5) * 86400
        self.m.sample()
        self.m.flush()
        db = self.m._db()
        try:
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT day) FROM use").fetchone(), (1,))
        finally:
            db.close()

    def test_on_and_off_leave_one_thread(self):
        with mock.patch.object(usage, "STEP", 0.01):
            self.m.turn(True)
            primo = self.m._thread
            self.m.start()
            self.assertIs(self.m._thread, primo)
            self.assertTrue(wait_for(lambda: self.m._waiting))
            self.m.turn(False)
            self.assertTrue(wait_for(lambda: not primo.is_alive()))

    def test_an_error_is_told_and_it_goes_on(self):
        with mock.patch.object(usage, "STEP", 0.01), mock.patch.object(self.m, "_probe", side_effect=OSError("no desktop")):
            self.m.start()
            self.assertTrue(wait_for(lambda: self.m.error == "no desktop"))
            self.assertTrue(self.m._thread.is_alive())
            self.m._stop.set()

    def test_this_pc_answers(self):
        s = usage.now()
        self.assertEqual(set(s), {"session", "people", "program", "present"})
        self.assertGreaterEqual(usage.idle_seconds(), 0)


class DiaryTests(unittest.TestCase):
    ORA = datetime(2026, 12, 26, 12, 0, 0)

    def days(self, *eventi, quanti=3):
        return usage.days([list(e) for e in eventi], {"S1": "marta", "S2": "ugo"}, self.ORA, quanti)

    def test_on_sleep_and_people(self):
        g = self.days(("2026-12-25T08:00:00", "on", ""), ("2026-12-25T08:05:00", "in", "S1"), ("2026-12-25T10:00:00", "sleep", ""), ("2026-12-25T11:00:00", "wake", ""), ("2026-12-25T12:00:00", "out", "S1"),
                      ("2026-12-25T12:30:00", "off", ""), ("2026-12-26T11:00:00", "on", ""), ("2026-12-26T11:30:00", "in", "S2"))
        self.assertEqual([x["day"] for x in g], ["2026-12-26", "2026-12-25", "2026-12-24"])
        self.assertEqual((g[0]["seconds"], g[0]["spans"], g[0]["people"]), (3600, [[660, 720]], {"ugo": 1800}))
        self.assertEqual((g[1]["seconds"], g[1]["spans"]), (3 * 3600 + 1800, [[480, 600], [660, 750]]))
        self.assertEqual(g[1]["people"], {"marta": 2 * 3600 - 300 + 3600})
        self.assertEqual((g[2]["seconds"], g[2]["spans"]), (0, []))

    def test_across_midnight_and_before_the_period(self):
        g = self.days(("2026-12-25T01:00:00", "off", ""), ("2026-12-25T23:00:00", "on", ""))
        self.assertEqual([x["seconds"] for x in g], [12 * 3600, 2 * 3600, 24 * 3600])
        self.assertEqual(g[2]["spans"], [[0, 1440]])

    def test_never_turned_off(self):
        self.assertEqual([x["seconds"] for x in self.days()], [12 * 3600, 24 * 3600, 24 * 3600])

    def test_programs_as_windows_counts_them(self):
        voci = [("Chrome", 4, 3_600_000, "2026-12-26"), ("{6D809377-6AF0-444B-8957-A3773F02200E}\\Foo\\foo.exe", 2, 120_000, "2026-12-20"), ("com.squirrel.Discord.Discord", 1, 61_000, ""), ("UEME_CTLSESSION", 9, 9_000_000, ""), ("C:\\a.lnk", 1, 900_000, ""), ("Small", 1, 900, "")]
        self.assertEqual([(r["name"], r["seconds"]) for r in usage.front(voci, {"Chrome": "Google Chrome"})], [("Google Chrome", 3600), ("foo", 120), ("Discord", 61)])


class RescueTests(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.usb = Path(cartella.name) / "usb"
        self.usb.mkdir()
        self.lettera = self.usb.drive[0]
        self.trova = lambda: [self.usb]

    def ready(self):
        for f in ("EFI/Boot/bootx64.efi", "sources/boot.wim"):
            (self.usb / f).parent.mkdir(parents=True, exist_ok=True)
            (self.usb / f).write_bytes(b"x")

    def add(self, **k):
        def pnputil(argomenti):
            Path(argomenti[2], "a.inf").write_text("x")
            return subprocess.CompletedProcess(argomenti, 0 if argomenti[1] == "oem1.inf" else 5, "", "")
        return rescue.add_tools(self.lettera, k.pop("lingua", "it"), trova=self.trova, run=pnputil, elenco=lambda: ["oem1.inf", "oem2.inf"], **k)

    def test_the_drives(self):
        self.assertEqual([(d["starts"], d["setup"], d["tools"]) for d in rescue.drives(self.trova, lambda r: "")], [(False, False, False)])
        self.ready()
        (self.usb / "sources" / "install.esd").write_bytes(b"x")
        self.assertEqual([(d["starts"], d["setup"]) for d in rescue.drives(self.trova, lambda r: "")], [(True, True)])
        self.assertEqual(rescue.drives(lambda: [self.usb / "gone"], lambda r: ""), [])

    def test_menu_and_drivers_on_the_drive(self):
        with self.assertRaisesRegex(rescue.RescueError, "does not start"):
            self.add()
        self.ready()
        (self.usb / "mine.txt").write_text("mine")
        r = self.add()
        self.assertEqual((r["drivers"], r["errors"]), (1, ["oem2.inf"]))
        cartella = self.usb / "WMM-Rescue"
        self.assertEqual(sorted(p.name for p in cartella.iterdir()), ["LEGGIMI.txt", "drivers", "rescue.cmd"])
        self.assertEqual([p.name for p in (cartella / "drivers").iterdir()], ["oem1"])
        self.assertIn(b"\\WMM-Rescue\\rescue", (cartella / "LEGGIMI.txt").read_bytes())
        self.add(con_driver=False)  # again: the drivers of before stay
        self.assertTrue((cartella / "drivers" / "oem1" / "a.inf").is_file())
        self.assertEqual((self.usb / "mine.txt").read_text(), "mine")
        with mock.patch.object(rescue, "SPARE", 1 << 62), self.assertRaisesRegex(rescue.RescueError, "full"):
            self.add()

    def test_a_folder_that_is_a_link_is_refused(self):
        self.ready()
        fuori = self.usb.parent / "elsewhere"
        fuori.mkdir()
        fatto = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(self.usb / "WMM-Rescue"), str(fuori)], capture_output=True)
        self.assertEqual(fatto.returncode, 0)
        with self.assertRaisesRegex(rescue.RescueError, "is a link"):
            self.add()
        self.assertEqual(list(fuori.iterdir()), [])

    def test_the_folder_of_the_drivers_that_is_a_link_is_refused(self):
        self.ready()
        fuori = self.usb.parent / "elsewhere"
        fuori.mkdir()
        (fuori / "theirs.txt").write_text("theirs")
        (self.usb / "WMM-Rescue").mkdir()
        fatto = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(self.usb / "WMM-Rescue" / "drivers"), str(fuori)], capture_output=True)
        self.assertEqual(fatto.returncode, 0)
        with self.assertRaisesRegex(rescue.RescueError, "is a link"):
            self.add()
        self.assertEqual([p.name for p in fuori.iterdir()], ["theirs.txt"])

    def test_the_drivers_of_before_go_away_even_if_read_only(self):
        self.ready()
        self.add()
        vecchio = self.usb / "WMM-Rescue" / "drivers" / "oem1" / "old.sys"
        vecchio.write_text("old")
        os.chmod(vecchio, stat.S_IREAD)
        self.add()
        self.assertFalse(vecchio.exists())
        vecchio.write_text("held")
        with open(vecchio), self.assertRaisesRegex(rescue.RescueError, "cannot be emptied"):  # a file in use stays: nothing is written near it
            self.add()

    def test_a_recovery_key_is_never_written(self):
        self.ready()
        self.add()
        self.assertNotRegex((self.usb / "WMM-Rescue" / "LEGGIMI.txt").read_text("ascii"), r"\d{6}-\d{6}")

    def test_the_menu_runs(self):
        """Every choice, in both languages: the commands it would give, and nothing left untranslated."""
        for lingua, si in (("en", "YES"), ("it", "SI")):
            testo = rescue.menu(lingua)
            self.assertNotRegex(testo.decode("ascii"), r"\{[a-z0-9]+\}")
            menu = self.usb / f"{lingua}.cmd"
            menu.write_bytes(testo)
            (self.usb / "drivers").mkdir(exist_ok=True)
            (self.usb / "drivers" / "a.inf").write_text("x")
            risposte = self.usb / "answers.txt"
            risposte.write_text("\n".join(["1", "D", "111111-222222", "2", "3", "4", "5", "6", "Package_x", "no", "6", "Package_x", si, "7", "E", "8", "zz", "0", ""]))
            with risposte.open() as f:
                r = subprocess.run(["cmd", "/d", "/c", str(menu)], stdin=f, capture_output=True, text=True, errors="replace", env=dict(os.environ, WMM_TRY="1"), timeout=60)
            disco = os.environ["SystemDrive"]
            comandi = [x.split("[test] ", 1)[1].strip() for x in r.stdout.splitlines() if "[test] " in x]
            self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr)
            pacchetti = f"dism /image:{disco}\\ /get-packages /format:table"
            self.assertEqual(comandi, ['manage-bde -unlock "D:" -recoverypassword "111111-222222"', f"chkdsk {disco} /f", f"bcdboot {disco}\\Windows", f"sfc /scannow /offbootdir={disco}\\ /offwindir={disco}\\Windows",
                                       f"dism /image:{disco}\\ /cleanup-image /revertpendingactions", pacchetti, pacchetti, f'dism /image:{disco}\\ /remove-package "/packagename:Package_x"',
                                       f'robocopy "{disco}\\Users" "E:\\WMM-Files" /e /xj /r:0 /w:0 /copy:dat /dcopy:t /xd AppData', f'drvload "{self.usb}\\drivers\\a.inf"', "wpeutil reboot"])

    def test_the_recovery_environment(self):
        f = self.usb / "ReAgent.xml"
        for stato, atteso in (("1", True), ("0", False)):
            f.write_text(f'<?xml version="1.0" encoding="utf-8"?><WindowsRE version="2.0"><InstallState state="{stato}"/></WindowsRE>', encoding="utf-8")
            self.assertIs(rescue.environment(f), atteso)
        f.write_text("broken")
        self.assertIsNone(rescue.environment(f))
        self.assertEqual(actions.CATALOG["integrity.recovery_enable"].risk, "moderate")
        self.assertIn("integrity.recovery_enable", verify.CHECKS)

    def test_the_program_of_windows(self):
        aperti = []
        with mock.patch.object(rescue, "_system", lambda *p: self.usb / p[-1]):
            with self.assertRaises(rescue.RescueError):
                rescue.wizard(aperti.append)
            (self.usb / "RecoveryDrive.exe").write_bytes(b"x")
            rescue.wizard(aperti.append)
        self.assertEqual(len(aperti), 1)


class RoutesTests(unittest.TestCase):
    admin = True
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request

    def ask(self, metodo, percorso, corpo=None, **k):
        stato, dati, _ = self.request(metodo, "/api/v1" + percorso, corpo, **k)
        return stato, dati

    def last_run(self):
        return self.ask("GET", "/history?limit=3")[1]["runs"][0]

    def patch(self, oggetto, nome, valore):
        p = mock.patch.object(oggetto, nome, valore)
        p.start()
        self.addCleanup(p.stop)

    def spooler(self):
        s = FakeSpooler({"name": "HP", "jobs": 1})
        s.code["HP"] = [document(4)]
        self.patch(printers, "Spooler", lambda: s)
        return s

    def test_printers(self):
        s = self.spooler()
        self.assertEqual(self.ask("GET", "/printers")[1]["printers"][0]["jobs"][0]["title"], "Referto Rossi.pdf")
        self.assertEqual(self.ask("POST", "/printers/action", {"name": "HP", "action": "purge"})[0], 400)
        self.assertEqual(self.ask("POST", "/printers/action", {"name": "HP", "action": "format", "confirmed": True})[0], 400)
        self.assertEqual(self.ask("POST", "/printers/action", {"name": "HP", "action": "purge", "confirmed": True})[0], 200)
        self.assertEqual(self.ask("POST", "/printers/job", {"name": "HP", "id": 4, "action": "cancel", "confirmed": True})[0], 200)
        self.assertEqual(s.done, [("command", "HP", 3), ("job", "HP", 4, 5)])
        storia = json.dumps(self.ask("GET", "/history?limit=5")[1])
        self.assertTrue("Document cancelled: HP" in storia and "Rossi" not in storia)
        self.assertEqual(self.ask("POST", "/printers/action", {"name": "Gone", "action": "pause", "confirmed": True})[0], 409)
        self.patch(routes223, "as_system", lambda: True)
        self.assertEqual(self.ask("POST", "/printers/action", {"name": "HP", "action": "default", "confirmed": True})[0], 409)

    def test_nothing_changes_in_preview(self):
        s = self.spooler()
        self.agent.preview = True
        self.assertTrue(self.ask("POST", "/printers/action", {"name": "HP", "action": "purge", "confirmed": True})[1]["preview"])
        self.assertEqual(s.done, [])
        with mock.patch.object(rescue, "wizard", side_effect=AssertionError("opened")):
            self.assertEqual(self.ask("POST", "/rescue/wizard", {}), (200, {"preview": True}))

    def test_time_of_use(self):
        self.assertEqual(self.ask("GET", "/usage")[1]["enabled"], False)
        self.assertEqual(self.ask("GET", "/usage?days=400")[0], 400)
        self.assertEqual(self.ask("PUT", "/usage", {"enabled": "yes"})[0], 400)
        self.assertEqual(self.ask("PUT", "/usage", {"enabled": True}), (200, {"enabled": True}))
        self.assertTrue(self.ask("GET", "/usage?days=1")[1]["enabled"])
        self.assertEqual(self.ask("PUT", "/usage", {"enabled": False}), (200, {"enabled": False}))
        self.assertEqual(self.ask("DELETE", "/usage")[0], 200)
        self.patch(usage, "history", lambda: {"days": [], "programs": [], "error": ""})
        self.assertEqual(self.ask("GET", "/usage/history")[1]["days"], [])

    def test_the_rescue_menu(self):
        self.patch(rescue, "drives", lambda: [{"letter": "U", "label": "", "bytes": 1, "free": 1, "starts": True, "setup": False, "tools": False}])
        fatti = []
        self.patch(rescue, "add_tools", lambda *a: fatti.append(a) or {"drivers": 1, "errors": ["oem2.inf"], "path": "U:\\"})
        self.assertEqual(self.ask("GET", "/rescue")[1]["drives"][0]["letter"], "U")
        self.assertEqual(self.ask("POST", "/rescue/tools", {"drive": "U"})[0], 400)
        self.assertEqual(self.ask("POST", "/rescue/tools", {"drive": "C", "confirmed": True})[0], 409)
        self.assertEqual(self.ask("POST", "/rescue/tools", {"drive": "U", "lang": "it", "confirmed": True})[0], 202)
        self.assertTrue(wait_for(lambda: self.last_run()["status"] == "ok"))
        self.assertEqual((fatti, self.ask("GET", "/updates/job")[1]["items"][0]["text"]), ([("U", "it", True)], "The rescue menu is on the USB drive U: with 1 driver. Not copied: oem2.inf."))

    def test_who_may_see_it(self):
        """Who only looks sees the printers but not the names of the documents, and not how long the others use the PC."""
        self.spooler()
        self.ask("POST", "/auth/setup", {"username": "admin", "password": "Adm1n!Help2026"})
        self.agent.accounts.create_user({"username": "vera", "role_id": "viewer", "password": "V1ewer!Help2026"})
        vera = {"X-WMM-Session": self.ask("POST", "/auth/login", {"username": "vera", "password": "V1ewer!Help2026"})[1]["token"]}
        codice, r = self.ask("GET", "/printers", headers=vera)
        self.assertEqual((codice, r["printers"][0]["waiting"]), (200, 1))
        self.assertFalse("Rossi" in json.dumps(r) or "anna" in json.dumps(r))
        for metodo, percorso, corpo in (("GET", "/usage", None), ("GET", "/usage/history", None), ("PUT", "/usage", {"enabled": True}), ("DELETE", "/usage", None),
                                        ("POST", "/printers/action", {"name": "HP", "action": "purge", "confirmed": True}), ("POST", "/rescue/tools", {"drive": "U", "confirmed": True})):
            self.assertEqual(self.ask(metodo, percorso, corpo, headers=vera)[0], 403, percorso)
        self.assertEqual(self.ask("GET", "/usage")[0], 401)

    def test_removing_a_printer_needs_the_right_of_its_risk(self):
        s = self.spooler()
        self.ask("POST", "/auth/setup", {"username": "admin", "password": "Adm1n!Help2026"})
        ruolo = self.agent.accounts.create_role({"name": "Desk", "permissions": ["view.hardware", "run.services.moderate"]})
        self.agent.accounts.create_user({"username": "dino", "role_id": ruolo["id"], "password": "D3sk!Help2026xx"})
        dino = {"X-WMM-Session": self.ask("POST", "/auth/login", {"username": "dino", "password": "D3sk!Help2026xx"})[1]["token"]}
        corpo = {"name": "HP", "confirmed": True}
        self.assertEqual(self.ask("POST", "/printers/action", dict(corpo, action="remove"), headers=dino)[0], 403)
        self.assertEqual(s.done, [])
        self.assertEqual(self.ask("POST", "/printers/action", dict(corpo, action="pause"), headers=dino)[0], 200)

    def test_what_is_about_people_needs_the_key_of_the_console(self):
        """With accounts off every program of this PC can read the pages: not these."""
        self.spooler()
        for percorso in ("/usage", "/usage/history", "/privacy/uses"):
            self.assertEqual(self.ask("GET", percorso, token=False)[0], 403, percorso)
        codice, r = self.ask("GET", "/printers", token=False)
        self.assertEqual((codice, r["printers"][0]["waiting"], r["printers"][0]["jobs"][0]["title"]), (200, 1, ""))
        self.assertFalse("Rossi" in json.dumps(r) or "anna" in json.dumps(r))

    def test_the_page_may_use_the_microphone(self):
        """The tests of the devices need it: only this page, never one inside it."""
        politica = self.request("GET", "/")[2].getheader("Permissions-Policy")
        self.assertTrue("camera=(self)" in politica and "microphone=(self)" in politica)


if __name__ == "__main__":
    unittest.main()
