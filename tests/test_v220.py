"""Tests for 2.20: the slowdown recorder, profiles, measures (speed, games, stress), electricity, moving folders, locked
files, earlier versions and the file search. Folders are made under the temporary folder; no setting of this PC
changes: power plans, registry and shadow copies are given by the tests."""
import os
import re
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests import test_api
from wmm.agent import acl, filesearch, frames, locks, mover, profiles, recorder, shadows, speed, stress, treecopy, undo


def sample(cpu=10.0, disk=5.0, mem=50.0, top=None, watts=40.0):
    return {"cpu": cpu, "disk": disk, "mem": mem, "net": 0.0, "watts": watts, "top": top or {"cpu": [["chrome", 5.0]], "io": [], "mem": [["chrome", 900]]}}


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="wmm-test-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)


class RecorderTests(Folder):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 12, 20, 15, 30).timestamp()
        self.r = recorder.Recorder(self.dir, clock=lambda: self.now)

    def minute(self, *campioni):
        for c in campioni:
            self.r.add(c)
        self.now += 60

    def test_slow_moment_has_its_cause(self):
        for _ in range(2):
            self.minute(sample())
        for _ in range(3):
            self.minute(sample(), sample(disk=99.0, top={"cpu": [], "io": [["TiWorker", 9_000_000]], "mem": []}))
        self.minute(sample())
        self.minute(sample())
        d = self.r.day("2026-12-20")
        self.assertEqual(len(d["rows"]), 6)  # the last minute is still open
        self.assertEqual(len(d["moments"]), 1)
        m = d["moments"][0]
        self.assertEqual((m["kind"], m["program"], m["minutes"], m["what"]), ("disk", "TiWorker", 3, "Windows is installing updates"))
        a = self.r.at("2026-12-20T15:33")
        self.assertTrue(a["found"] and a["slow"])
        self.assertEqual(a["program"], "TiWorker")
        self.assertFalse(self.r.at("2026-12-20T09:00")["found"])
        with self.assertRaises(recorder.RecorderError):
            self.r.at("yesterday")

    def test_memory_alone_is_not_a_moment_and_a_pause_splits(self):
        for _ in range(4):
            self.minute(sample(mem=95.0))
        self.minute(sample(cpu=99.0))
        self.now += 3600
        self.minute(sample(cpu=99.0))
        self.minute(sample())
        self.assertEqual(len(self.r.day("2026-12-20")["moments"]), 2)

    def test_old_rows_go_and_settings_stay(self):
        self.minute(sample())
        self.now += 8 * 86400
        self.now -= self.now % 3600
        self.minute(sample())
        self.minute(sample())
        self.assertEqual(self.r.day()["minutes"], 1)
        self.r._meta("enabled", "0")
        self.assertFalse(self.r.enabled())
        self.assertEqual(self.r.set_price("0,28"), 0.28)
        for sbagliato in ("abc", 0, 9):
            with self.assertRaises(recorder.RecorderError):
                self.r.set_price(sbagliato)
        self.assertEqual(self.r.clear(), 1)

    def test_electricity(self):
        for _ in range(61):
            self.minute(sample(watts=53.0))
        e = self.r.energy(35.0, 0.0)
        self.assertEqual((e["watts"], e["hours"], e["measured"]), (100, 1.0, True))
        self.assertAlmostEqual(e["kwh_day"], 0.1, places=2)
        self.assertAlmostEqual(e["cost_month"], 0.9, places=1)
        self.assertEqual(recorder.Recorder(self.dir / "x", clock=lambda: 0) and self.r.energy(12.0)["watts"], 74)

    def test_copies_of_a_program_together(self):
        t = recorder.busiest({"chrome": 80.0, "chrome#1": 80.0, "_Total": 500.0, "Idle": 900.0}, {"a": 50}, {"b": 2 << 20}, 8)
        self.assertEqual(t, {"cpu": [["chrome", 20.0]], "io": [], "mem": [["b", 2]]})
        self.assertEqual(recorder.package_watts({"RAPL_Package0_PKG": 60700.0, "RAPL_Package0_PP0": 9000.0}), 60.7)
        self.assertIsNone(recorder.package_watts({}))


class ProfileTests(Folder):
    def test_what_a_profile_changes(self):
        comandi, valori = [], []
        with mock.patch.object(undo, "before_plan") as piano, mock.patch.object(undo, "before_power") as prima:
            e = profiles.apply("game", comandi.append, lambda *a: valori.append(a))
            self.assertEqual((piano.call_count, prima.call_count), (1, 0))
            self.assertEqual((e["changed"], len(valori)), (5, 4))
            e = profiles.apply("quiet", comandi.append, lambda *a: valori.append(a), system=True)
            self.assertEqual((e["changed"], len(valori), prima.call_count), (2, 4, 2))
            self.assertTrue(e["skipped"])
        self.assertEqual(comandi[0], ["/setactive", profiles.HIGH])
        self.assertIn(["/setacvalueindex", "SCHEME_CURRENT", profiles.CPU, profiles.CPU_MAX, "70"], comandi)
        for p in profiles.PROFILES.values():  # settings of a plan are put back on the plan they were written on
            self.assertFalse(p["plan"] and p["power"])

    def test_pc_without_the_high_plan(self):
        def rifiuta(argomenti):
            raise OSError("no plan")
        with mock.patch.object(undo, "before_plan"), mock.patch.object(undo, "before_power"):
            self.assertEqual(profiles.apply("game", rifiuta, lambda *a: None)["changed"], 4)
            with self.assertRaises(OSError):
                profiles.apply("work", rifiuta)

    def test_programs_linked_to_a_profile(self):
        with self.assertRaises(profiles.ProfileError):
            profiles.set_triggers(self.dir, [{"exe": "..\\evil.exe", "profile": "game"}])
        with self.assertRaises(profiles.ProfileError):
            profiles.set_triggers(self.dir, [{"exe": "a.exe", "profile": "none"}])
        self.assertEqual(len(profiles.set_triggers(self.dir, [{"exe": "Game.exe", "profile": "game"}, {"exe": "game.EXE", "profile": "work"}])), 1)
        nomi, fatto = {"explorer.exe"}, []

        def accendi(profilo, exe):
            fatto.append(profilo)
            profiles.set_active(self.dir, {"profile": profilo, "exe": exe, "run_id": 1})

        def spegni():
            fatto.append("off")
            profiles.set_active(self.dir, None)
        w = profiles.Watcher(self.dir, accendi, spegni, lambda: set(nomi))
        self.assertIsNone(w.tick())
        nomi.add("game.exe")
        w.tick()
        w.tick()
        nomi.discard("game.exe")
        w.tick()
        self.assertEqual(fatto, ["game", "off"])
        # Turned on by hand: no program ends it or takes its place.
        profiles.set_active(self.dir, {"profile": "quiet", "exe": "", "run_id": 2})
        nomi.add("game.exe")
        self.assertIsNone(w.tick())

    def test_a_profile_that_fails_is_not_tried_every_five_seconds(self):
        profiles.set_triggers(self.dir, [{"exe": "game.exe", "profile": "game"}])
        prova = mock.Mock(side_effect=OSError("refused"))
        w = profiles.Watcher(self.dir, prova, mock.Mock(), lambda: {"game.exe"})
        for _ in range(3):
            w.tick()
        self.assertEqual(prova.call_count, 1)
        self.assertIn("refused", w.error)

    def test_running_names(self):
        self.assertIn("python.exe", {n.replace("python3.exe", "python.exe") for n in profiles.running_names()})


class SpeedTests(Folder):
    def test_measure_and_compare(self):
        r = speed.REFERENCE
        parti = {"a": lambda: {"cpu_one": r["cpu_one"], "disk_small": r["disk_small"]}, "b": lambda: {"start_ms": r["start_ms"]}}
        uno = speed.measure(self.dir, "before", parti)
        self.assertEqual(uno["score"], 1000)
        due = speed.measure(self.dir, "after", {"a": lambda: {"cpu_one": r["cpu_one"], "disk_small": 2 * r["disk_small"]}, "b": lambda: {"start_ms": r["start_ms"] / 2}})
        c = speed.compare(uno, due)
        self.assertEqual((c["parts"]["disk_small"], c["parts"]["start_ms"], c["parts"]["cpu_one"]), (100.0, 100.0, 0.0))
        self.assertGreater(c["total"], 20)
        self.assertFalse(c["same"])
        self.assertTrue(speed.compare(uno, uno)["same"])
        self.assertFalse(speed.compare(dict(uno, busy=3), dict(due, busy=20))["busy"])
        self.assertTrue(speed.compare(dict(uno, busy=90), dict(due, busy=3))["busy"])  # a busy PC measures itself slower
        self.assertTrue(0 <= speed.busy(0.05) <= 100)
        self.assertEqual([v["label"] for v in speed.history(self.dir)], ["before", "after"])

        def guasto():
            raise OSError("no disk")
        terzo = speed.measure(self.dir, "", dict(parti, c=guasto))
        self.assertEqual(terzo["errors"], ["c: no disk"])
        with self.assertRaises(speed.SpeedError):
            speed.measure(self.dir, "", {"c": guasto})

    def test_disk_leaves_nothing_behind(self):
        with mock.patch.object(speed.shutil, "disk_usage", return_value=mock.Mock(free=1 << 30)):
            with self.assertRaises(speed.SpeedError):
                speed.disk(self.dir)
        esito = speed.disk(self.dir, 8, 0.05)
        self.assertEqual(set(esito), {"disk_read", "disk_write", "disk_small"})
        self.assertTrue(all(v > 0 for v in esito.values()))
        self.assertEqual(list(self.dir.iterdir()), [])


class StressTests(unittest.TestCase):
    def run_test(self, gradi, minuti=1, limite=90, orologi=None, ferma=None):
        letture = iter(gradi)

        def sensori():
            c = next(letture, gradi[-1])
            return {"temperatures": [] if c is None else [{"group": "Processor", "celsius": c}]}
        tempo = [0.0]

        def adesso():
            tempo[0] += 5
            return tempo[0]
        clock = iter(orologi or [])
        t = stress.StressTest(sensori, lambda: {"clock": next(clock, 100.0), "watts": 80.0}, adesso, every=0.01)
        with mock.patch.object(t, "_load"):
            t._seen = 0
            with mock.patch.object(stress, "PAGE_GONE", ferma or 10_000):
                t.start(minuti, limite)
                for _ in range(500):
                    if not t.state["active"]:
                        break
                    time.sleep(0.01)
        self.assertFalse(t.state["active"])
        return t.state

    def test_stops_for_heat_time_and_when_the_page_closes(self):
        s = self.run_test([60, 75, 91])
        self.assertEqual((s["stopped_by"], s["verdict"]["tone"], s["verdict"]["max"]), ("heat", "error", 91))
        s = self.run_test([60, 70, 72])
        self.assertEqual((s["stopped_by"], s["verdict"]["tone"]), ("time", "ok"))
        s = self.run_test([60], ferma=20)
        self.assertEqual((s["stopped_by"], s["verdict"]["tone"]), ("page", "warning"))
        self.assertIn("too early", s["verdict"]["text"])
        s = self.run_test([60, 61, None])
        self.assertEqual((s["stopped_by"], s["verdict"]["tone"]), ("sensors", "warning"))

    def test_without_temperatures_it_is_short(self):
        s = self.run_test([None], minuti=20)
        self.assertTrue(s["blind"])
        self.assertEqual(s["minutes"], stress.BLIND_MINUTES)
        self.assertIn("No temperature", s["verdict"]["text"])

    def test_slower_because_of_the_heat(self):
        s = self.run_test([80], orologi=[120.0] * 3 + [70.0] * 100)
        self.assertTrue(s["verdict"]["throttled"])
        self.assertEqual(s["verdict"]["tone"], "warning")

    def test_a_wrong_calculation_stops_it(self):
        t = stress.StressTest(lambda: {})
        t.state = {"active": True, "errors": 0, "stopped_by": "", "samples": []}
        t._load(b"dati di prova", 1)
        self.assertEqual((t.state["errors"], t.state["stopped_by"]), (1, "errors"))
        self.assertIn("not stable", stress.verdict(t.state)["text"])

    def test_limits(self):
        t = stress.StressTest(lambda: {})
        for minuti, limite in ((0, 90), (31, 90), (5, 60), (5, 101), (True, 90), ("5", 90)):
            with self.assertRaises(stress.StressError):
                t.start(minuti, limite)


class FramesTests(unittest.TestCase):
    @staticmethod
    def csv(tempi, gpu=5.0, cpu=4.0, colonna="MsBetweenAppStart"):
        return f"Application,{colonna},MsGPUBusy,MsCPUBusy,DisplayedTime\n" + "".join(f"game.exe,{t},{gpu},{cpu},NA\n" for t in tempi)

    def test_smooth(self):
        e = frames.analyze(self.csv([10.0] * 600))
        self.assertEqual((e["fps"], e["low1"], e["stutter_count"], e["causes"][-1]["tone"]), (100.0, 100.0, 0, "ok"))

    def test_stutters_and_who_caused_them(self):
        tempi = ([10.0] * 99 + [60.0]) * 6
        attivita = [{"s": s, "cpu": 40.0, "disk": 95.0, "mem": 50.0, "program": "MsMpEng"} for s in range(0, 8)]
        e = frames.analyze(self.csv(tempi, colonna="msBetweenPresents"), attivita)
        self.assertEqual(e["stutter_count"], 6)
        self.assertLess(e["low1"], 20)
        self.assertEqual([c["title"] for c in e["causes"]][:2], ["MsMpEng was working during the stutters", "The disk was busy during the stutters"])
        self.assertLessEqual(len(e["line"]), 301)
        self.assertEqual(max(e["line"]), 60.0)

    def test_what_sets_the_speed(self):
        self.assertEqual(frames.analyze(self.csv([10.0] * 100, gpu=9.8))["limit"], "gpu")
        self.assertEqual(frames.analyze(self.csv([10.0] * 100, cpu=9.8))["limit"], "cpu")

    def test_refusals(self):
        with self.assertRaises(frames.FramesError):
            frames.analyze(self.csv([10.0] * 5))
        with self.assertRaises(frames.FramesError):
            frames.analyze("a,b\n1,2\n")
        c = frames.Capture()
        for programma, secondi in (("game", 30), ("..\\game.exe", 30), ("a & b.exe\n", 30), ("game.exe", 31)):
            with self.assertRaises(frames.FramesError):
                c.start(programma, secondi)
        with mock.patch.object(frames, "tool_path", return_value=None), self.assertRaises(frames.FramesError):
            c.start("game.exe", 30)
        with mock.patch.object(frames, "tool_path", return_value=str(Path(tempfile.gettempdir()) / "presentmon.exe")), self.assertRaises(frames.FramesError) as e:
            frames.checked_tool()  # a copy that anybody could have replaced
        self.assertIn("outside Program Files", str(e.exception))

    def test_capture(self):
        visto = []

        def finto(comando, **k):
            visto.append(comando)
            Path(comando[comando.index("--output_file") + 1]).write_text(self.csv([10.0] * 200), encoding="utf-8")
            return subprocess.CompletedProcess(comando, 0, b"")
        c = frames.Capture(finto, lambda: sample())
        with mock.patch.object(frames, "checked_tool", return_value="presentmon.exe"):
            c.start("game.exe", 30)
            for _ in range(300):
                if not c.state["active"]:
                    break
                time.sleep(0.01)
        self.assertEqual(c.state["result"]["fps"], 100.0)
        self.assertFalse(Path(visto[0][visto[0].index("--output_file") + 1]).parent.exists())


def as_written(sddl):
    """Windows writes the built-in Administrator (the account of the CI) as LA instead of its SID."""
    return re.sub(r"S-1-5-21-[\d-]+-500(?=\))", "LA", sddl)


class MoverTests(Folder):
    def setUp(self):
        super().setUp()
        self.data = self.dir / "dati"
        self.data.mkdir()
        self.game = self.dir / "Games" / "Big one"
        (self.game / "data" / "sub").mkdir(parents=True)
        (self.game / "game.exe").write_bytes(b"x" * 1000)
        (self.game / "data" / "sub" / "a.pak").write_bytes(b"y" * 5000)
        os.utime(self.game / "game.exe", (1.6e9, 1.6e9))
        self.target = self.dir / "Other disk" / "Big one"

    def mover(self, **k):
        return mover.Mover(self.data, inside=lambda p: [], park=lambda p: self.dir / "WMM-moved", **k)

    def move(self, m, back=None, da=None, a=None):
        with mock.patch.object(mover.shutil, "disk_usage", return_value=mock.Mock(free=1 << 40)):
            fatto = []
            if back:
                m.back(back, fatto.append)
            else:
                m._begin(da or self.game, a or self.target, mover.scan(self.game), fatto.append, None)
            for _ in range(1000):
                if fatto:
                    return fatto[0]
                time.sleep(0.01)
        self.fail("the move did not end")

    def test_there_and_back(self):
        m = self.mover()
        s = self.move(m)
        self.assertEqual((s["error"], s["step"]), ("", "done"))
        self.assertTrue(mover.is_link(self.game))
        self.assertEqual((self.game / "data" / "sub" / "a.pak").read_bytes(), b"y" * 5000)
        self.assertEqual(int((self.target / "game.exe").stat().st_mtime), 1600000000)
        self.assertEqual([p.name for p in self.game.parent.iterdir()], ["Big one"])
        voce = mover.moved(self.data)[0]
        self.assertTrue(voce["linked"])
        s = self.move(m, back=voce["id"])
        self.assertEqual((s["error"], s["step"]), ("", "done"))
        self.assertFalse(mover.is_link(self.game))
        self.assertEqual((self.game / "game.exe").read_bytes(), b"x" * 1000)
        self.assertFalse(self.target.exists())
        self.assertEqual(mover.moved(self.data), [])

    def test_a_bad_copy_leaves_the_folder_where_it_was(self):
        def copia(da, a, ferma):
            a.mkdir(parents=True, exist_ok=True)
            (a / "game.exe").write_bytes(b"short")
        s = self.move(self.mover(copy=copia))
        self.assertIn("different", s["error"])
        self.assertFalse(mover.is_link(self.game))
        self.assertFalse(self.target.exists())
        self.assertEqual(mover.scan(self.game)["files"], 2)

    def test_a_file_in_use_stops_it(self):
        # Opened without sharing the right to rename: like a running game.
        with open(self.game / "game.exe", "rb"):
            s = self.move(self.mover())
        self.assertIn("close it and try again", s["error"])
        self.assertTrue((self.game / "game.exe").exists() and not mover.is_link(self.game))
        self.assertFalse(self.target.exists())

    def test_a_link_that_does_not_work_puts_it_back(self):
        with mock.patch.object(mover, "junction", side_effect=OSError("no link")):
            s = self.move(self.mover())
        self.assertIn("no link", s["error"])
        self.assertTrue((self.game / "game.exe").exists())
        self.assertEqual([p.name for p in self.game.parent.iterdir()], ["Big one"])

    def test_folders_never_moved(self):
        casa = os.path.expanduser("~")
        for p in (os.environ["SystemRoot"], os.environ["SystemRoot"] + "\\System32", os.environ["ProgramFiles"], casa, os.path.dirname(casa), os.path.join(casa, "AppData"),
                  os.environ["LOCALAPPDATA"], os.environ["SystemDrive"] + "\\", "\\\\server\\share", "Games", str(self.dir / "none"), str(self.data), str(self.dir)):
            with self.assertRaises(mover.MoveError, msg=p):
                mover.check_source(p, self.data)
        self.assertEqual(mover.check_source(str(self.game), self.data), self.game)

    def test_checks_before_moving(self):
        m = mover.Mover(self.data, volume=lambda x: {"X": (3, "NTFS"), "U": (2, "NTFS"), "E": (3, "exFAT")}.get(x, (3, "NTFS")), inside=lambda p: ["game.exe"])
        libero = {"free": 1 << 40}
        with mock.patch.object(mover.shutil, "disk_usage", side_effect=lambda p: mock.Mock(free=libero["free"])):
            for disco, parola in ((self.game.drive[0], "already"), ("U", "inside the PC"), ("E", "NTFS"), ("", "Choose"), ("XY", "Choose")):
                with self.assertRaises(mover.MoveError) as e:
                    m.check(str(self.game), disco)
                self.assertIn(parola, str(e.exception))
            c = m.check(str(self.game), "x:")
            self.assertEqual((c["target"], c["files"], c["bytes"], c["running"]), ("X:\\WMM-moved\\Big one", 2, 6000, ["game.exe"]))
            with self.assertRaises(mover.MoveError) as e:
                m.start(str(self.game), "X")
            self.assertIn("Close these programs", str(e.exception))
            libero["free"] = 1 << 20
            with self.assertRaises(mover.MoveError) as e:
                m.check(str(self.game), "X")
            self.assertIn("not enough room", str(e.exception))

    def test_the_copy_opens_to_the_same_people(self):
        io = acl.current_user_sid()
        chiusa = self.game / "data" / "sub"
        acl.set_list(chiusa, f"D:P(A;OICI;FA;;;{io})")
        acl.set_list(chiusa / "a.pak", f"D:P(A;;FA;;;{io})")
        prima = {p: acl.sddl(self.game / p) for p in ("", "data", "data/sub", "data/sub/a.pak", "game.exe")}
        visti = []

        def copia(da, a, ferma):  # nobody else gets in while it is copied
            permessi = treecopy.copy(da, a, ferma)
            visti.extend(acl.open_to_others(a / p, 0x1F01FF) for p in ("", "data/sub/a.pak", "game.exe"))
            with self.assertRaises(OSError):
                os.rename(a, str(a) + "x")
            with self.assertRaises(OSError):
                os.rename(da.parent, str(da.parent) + "x")
            return permessi
        acl.set_list(self.dir, f"D:P(A;OICI;FA;;;{io})(A;OICI;0x1301bf;;;S-1-5-11)")  # as on a data disk: everyone writes
        m = self.mover(copy=copia)
        self.assertEqual(self.move(m)["error"], "")
        self.assertEqual(visti, [False] * 3)
        self.assertEqual({p: acl.sddl(self.target / p) for p in prima if p}, {p: v for p, v in prima.items() if p})
        self.assertEqual(acl.sddl(self.target), acl.explicit(prima[""]))
        self.assertFalse(acl.open_to_others(self.target))
        self.assertFalse((self.dir / "WMM-moved").exists())
        acl.set_list(self.dir, f"D:P(A;OICI;FA;;;{io})")
        acl.set_list(self.game.parent, acl.renewed("D:AI", self.game.parent))  # meanwhile the folder above changed
        self.assertEqual(self.move(self.mover(), back=mover.moved(self.data)[0]["id"])["error"], "")
        self.assertEqual({p: acl.sddl(self.game / p) for p in prima if p}, {p: v for p, v in prima.items() if p})
        self.assertEqual(acl.sddl(self.game), as_written(f"D:AI(A;OICIID;FA;;;{io})"))

    def test_a_link_put_inside_while_it_is_copied(self):
        def copia(da, a, ferma):
            permessi = treecopy.copy(da, a, ferma)
            mover.junction(str(da / "ponte"), str(self.data))
            (a / "ponte").mkdir()
            return permessi
        s = self.move(self.mover(copy=copia))
        self.assertIn("different", s["error"])
        self.assertTrue((self.game / "game.exe").exists() and not mover.is_link(self.game))
        self.assertFalse(self.target.exists())

    def test_a_folder_already_there_is_not_touched(self):
        self.target.mkdir(parents=True)
        (self.target / "mine.txt").write_text("x", encoding="utf-8")
        self.assertTrue(self.move(self.mover())["error"])
        self.assertTrue((self.target / "mine.txt").exists())
        self.assertFalse(mover.is_link(self.game))

    def test_the_folder_on_the_other_disk(self):
        c = self.dir / "WMM-moved"
        mover.container(c)
        padrone, protetta, voci = acl.read(c)
        self.assertTrue(protetta)
        self.assertLessEqual({v[0] for v in voci if v[1] & acl.WRITE}, {acl.ADMINISTRATORS, acl.SYSTEM, acl.current_user_sid()})
        self.assertFalse(acl.open_to_others(c))
        mover.container(c)  # already there and ours
        link = self.dir / "planted"
        mover.junction(str(link), str(self.data))
        with self.assertRaises(mover.MoveError):
            mover.container(link)
        aperta = self.dir / "open"
        aperta.mkdir()
        acl.set_list(aperta, f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;0x1301bf;;;S-1-5-11)")
        with self.assertRaises(mover.MoveError):
            mover.container(aperta)
        with mock.patch.object(acl, "entries", return_value=("S-1-5-21-1-2-3-1009", False, [])), self.assertRaises(mover.MoveError):
            mover.container(c)

    def test_permissions_changed_while_it_was_away_stay(self):
        self.move(self.mover())
        nuova = f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;0x1200a9;;;S-1-5-19)"
        acl.set_list(self.target, nuova)
        self.assertEqual(self.move(self.mover(), back=mover.moved(self.data)[0]["id"])["error"], "")
        self.assertEqual(acl.explicit(acl.sddl(self.game)), as_written(acl.explicit(nuova).replace("S-1-5-19", "LS")))

    def test_copy_follows_no_link_and_keeps_dates(self):
        copia = self.dir / "copy"
        copia.mkdir()
        lungo = self.game / ("n" * 120) / ("m" * 120)
        os.makedirs(acl.long(lungo))
        self.addCleanup(treecopy.erase, copia)
        self.addCleanup(treecopy.erase, self.game)
        permessi = treecopy.copy(self.game, copia, threading.Event())
        self.assertEqual(mover.compare(self.game, copia), "")
        self.assertEqual(os.stat(copia / "game.exe").st_ctime, os.stat(self.game / "game.exe").st_ctime)
        self.assertEqual(permessi["game.exe"], acl.sddl(self.game / "game.exe"))
        mover.junction(str(self.game / "ponte"), str(self.data))
        altra = self.dir / "copy2"
        altra.mkdir()
        with self.assertRaises(OSError):
            treecopy.copy(self.game, altra, threading.Event())
        with self.assertRaises(OSError):  # under a name that goes through a link
            treecopy.Opened(str(self.game / "ponte" / "x"), 0x80, 7)

    def test_erase_never_leaves_the_folder(self):
        (self.data / "mine.txt").write_text("x", encoding="utf-8")
        os.chmod(self.game / "game.exe", 0o444)
        mover.junction(str(self.game / "ponte"), str(self.data))
        with open(self.game / "data" / "sub" / "a.pak", "rb"):
            rimasti = treecopy.erase(self.game)
        self.assertTrue((self.data / "mine.txt").exists())
        self.assertIn("a.pak", " ".join(rimasti))
        self.assertEqual(treecopy.erase(self.game), [])
        self.assertFalse(self.game.exists())
        # A folder replaced by a link after it was listed: what is on the other side is not touched.
        self.game.mkdir()
        mover.junction(str(self.game / "ponte"), str(self.data))
        with mock.patch.object(treecopy, "is_link", return_value=False):
            self.assertTrue(treecopy.erase(self.game))
        mover.junction(str(self.dir / "swapped"), str(self.data))
        treecopy.erase(self.dir / "swapped")
        self.assertTrue((self.data / "mine.txt").exists())
        self.assertFalse(os.path.lexists(self.dir / "swapped"))

    def test_programs_need_a_safe_disk(self):
        with mock.patch.dict(os.environ, {"ProgramFiles": str(self.dir / "Games")}):
            acl.set_list(self.dir, f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;FA;;;WD)")
            with self.assertRaises(mover.MoveError):
                mover.check_disk(self.game, self.dir)
            acl.set_list(self.dir, f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;0x1200a9;;;WD)")
            mover.check_disk(self.game, self.dir)
        mover.check_disk(self.game, self.dir)

    def test_links_inside_are_refused(self):
        mover.junction(str(self.game / "link"), str(self.data))
        self.assertIn("link inside", mover.scan(self.game)["problem"])

    def test_steam_libraries(self):
        steam = self.dir / "Steam"
        altra = self.dir / "Lib"
        for p in (steam, altra):
            (p / "steamapps" / "common" / "Gioco").mkdir(parents=True)
        (steam / "steamapps" / "libraryfolders.vdf").write_text('"0" { "path" "%s" }' % str(altra).replace("\\", "\\\\"), encoding="utf-8")
        self.assertEqual(len(mover.steam_libraries([str(steam)])), 2)


class LockTests(Folder):
    def test_who_keeps_it(self):
        f = self.dir / "aperto.txt"
        with open(f, "w", encoding="utf-8"):
            d = locks.who(str(f))
            self.assertIn(os.getpid(), [p["pid"] for p in d["programs"]])
            self.assertTrue(next(p for p in d["programs"] if p["pid"] == os.getpid())["own"])
            self.assertIn(os.getpid(), [p["pid"] for p in locks.who(str(self.dir), inside=lambda p: [])["programs"]])
        self.assertEqual(locks.who(str(f))["programs"], [])
        for p in ("aperto.txt", str(self.dir / "none.txt"), "\\\\server\\x"):
            with self.assertRaises(locks.LockError):
                locks.who(p)

    def test_delete_at_restart(self):
        f = self.dir / "a" / "vecchio.txt"
        f.parent.mkdir()
        f.write_text("x", encoding="utf-8")
        visto = []
        self.assertTrue(locks.delete_at_restart(str(f), self.dir / "dati", visto.append)["restart"])
        self.assertEqual(visto, [str(f)])
        for p in (os.path.join(os.environ["SystemRoot"], "win.ini"), str(f.parent), __file__):
            with self.assertRaises(locks.LockError):
                locks.delete_at_restart(p, self.dir / "dati", visto.append)
        self.assertEqual(len(visto), 1)
        # A folder on the way that others can swap, or a link: Windows would delete by name something else.
        acl.set_list(f.parent, f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;0x1301bf;;;S-1-5-11)")
        with self.assertRaises(locks.LockError):
            locks.delete_at_restart(str(f), self.dir / "dati", visto.append)
        vera = self.dir / "b"
        vera.mkdir()
        (vera / "x.txt").write_text("x", encoding="utf-8")
        mover.junction(str(self.dir / "ponte"), str(vera))
        with self.assertRaises(locks.LockError):
            locks.delete_at_restart(str(self.dir / "ponte" / "x.txt"), self.dir / "dati", visto.append)
        self.assertEqual(len(visto), 1)


class ShadowTests(Folder):
    def setUp(self):
        super().setUp()
        self.home = self.dir / "home"
        self.home.mkdir()
        self.file = self.home / "budget.txt"
        self.file.write_text("today", encoding="utf-8")
        relativo = str(self.file)[3:]
        self.copies = []
        for n, (data, testo) in enumerate((("2026-12-20T10:00:00", "old text"), ("2026-12-10T10:00:00", "old text"), ("2026-12-01T10:00:00", "older"))):
            radice = self.dir / f"copy{n}"
            f = radice / relativo
            f.parent.mkdir(parents=True)
            f.write_text(testo, encoding="utf-8")
            (f.parent / "lost.txt").write_text("lost", encoding="utf-8")
            os.utime(f, (1.6e9 - 1000 * len(testo), 1.6e9 - 1000 * len(testo)))
            self.copies.append({"device": str(radice), "date": data})

    def test_versions_and_copy(self):
        v = shadows.versions(str(self.file), self.copies)
        self.assertEqual([x["copy"] for x in v["versions"]], ["2026-12-20T10:00:00", "2026-12-01T10:00:00"])
        e = shadows.restore(str(self.file), "2026-12-20T10:00:00", self.dir / "dati", self.copies)
        self.assertEqual(Path(e["path"]).read_text(encoding="utf-8"), "old text")
        self.assertEqual(self.file.read_text(encoding="utf-8"), "today")
        altra = shadows.restore(str(self.file), "2026-12-20T10:00:00", self.dir / "dati", self.copies)
        self.assertNotEqual(altra["path"], e["path"])
        with self.assertRaises(shadows.ShadowError):
            shadows.restore(str(self.file), "2020-01-01T00:00:00", self.dir / "dati", self.copies)
        with self.assertRaises(shadows.ShadowError):
            shadows.restore(os.path.join(os.environ["SystemRoot"], "win.ini"), "2026-12-20T10:00:00", self.dir / "dati", self.copies)

    def test_the_copy_is_closed_before_it_is_written(self):
        visti = []
        vero = shadows.shutil.copyfileobj

        def copia(da, a, quanto):
            visti.append(acl.explicit(acl.sddl(next(self.home.glob("budget (*")))))
            with self.assertRaises(OSError):
                open(next(self.home.glob("budget (*")), "rb").close()  # nobody else, while it is written
            vero(da, a, quanto)
        origine = Path(self.copies[0]["device"]) / str(self.file)[3:]
        acl.set_list(origine, f"D:P(A;;FA;;;{acl.current_user_sid()})")
        with mock.patch.object(shadows.shutil, "copyfileobj", copia):
            shadows.restore(str(self.file), "2026-12-20T10:00:00", self.dir / "dati", self.copies)
        self.assertEqual(visti, [acl.explicit(acl.sddl(origine))])
        acl.set_list(self.home, f"D:P(A;OICI;FA;;;{acl.current_user_sid()})(A;OICI;FA;;;WD)")
        with shadows._new_file(str(self.home / "nuovo.txt"), shadows._access(str(origine))):
            pass
        self.assertEqual(acl.sddl(self.home / "nuovo.txt"), acl.explicit(acl.sddl(origine)))  # nothing from the folder

    def test_files_gone_from_a_folder(self):
        d = shadows.versions(str(self.home), self.copies)
        self.assertEqual([(x["name"], x["copy"]) for x in d["missing"]], [("lost.txt", "2026-12-20T10:00:00")])

    def test_copies_of_one_disk(self):
        voci = [{"device": "\\\\?\\GLOBALROOT\\Device\\HarddiskVolumeShadowCopy3", "volume": "\\\\?\\Volume{a}\\", "date": "2026-12-01T00:00:00"},
                {"device": "\\\\?\\GLOBALROOT\\Device\\HarddiskVolumeShadowCopy9", "volume": "\\\\?\\Volume{A}\\", "date": "2026-12-05T00:00:00"},
                {"device": "C:\\Windows", "volume": "\\\\?\\Volume{a}\\", "date": "2026-12-06T00:00:00"},
                {"device": "\\\\?\\GLOBALROOT\\Device\\HarddiskVolumeShadowCopy4", "volume": "\\\\?\\Volume{b}\\", "date": "2026-12-01T00:00:00"}]
        self.assertEqual([c["date"][:10] for c in shadows.copies("C", lambda: voci, lambda x: "\\\\?\\Volume{a}\\")], ["2026-12-05", "2026-12-01"])


class SearchTests(unittest.TestCase):
    RECORDS = [(5, 5, 16, "."), (20, 5, 16, "Users"), (30, 20, 16, "Anna"), (40, 30, 32, "Budget 2026.xlsx"), (41, 30, 32, "foto mare.JPG"), (42, 30, 16, "budget"),
               (43, 99, 32, "orphan budget.txt")]

    def test_index(self):
        for record in (self.RECORDS, self.RECORDS[::-1]):  # in order and not
            ix = filesearch.Index("C", iter(record))
            trova = lambda q, k="": sorted(ix.find(filesearch.pattern(q), k)[0])  # noqa: E731
            self.assertEqual(trova("budget"), ["C:\\Users\\Anna\\Budget 2026.xlsx", "C:\\Users\\Anna\\budget"])
            self.assertEqual(trova("2026 budget"), ["C:\\Users\\Anna\\Budget 2026.xlsx"])
            self.assertEqual(trova("*.jpg"), ["C:\\Users\\Anna\\foto mare.JPG"])
            for q, attesi in (("b*g*t*2026*x", 1), ("bud*get", 1), ("*?udget*", 2), ("budge*et", 0), ("*mare", 0), ("**foto**.jpg", 1)):
                self.assertEqual(len(trova(q)), attesi, q)
            self.assertEqual(trova("budget", "folders"), ["C:\\Users\\Anna\\budget"])
            self.assertEqual(trova("budget", "documents"), ["C:\\Users\\Anna\\Budget 2026.xlsx"])
        for q in ("", "a", "*", "x" * 200):
            with self.assertRaises(filesearch.SearchError):
                filesearch.pattern(q)

    def test_many_wildcards_do_not_take_forever(self):
        ix = filesearch.Index("C", iter([(n, 5, 32, "a" * 250) for n in range(20, 3020)]))
        inizio = time.monotonic()
        self.assertEqual(ix.find(filesearch.pattern("*a" * 40 + "*b"))[0], [])
        self.assertEqual(ix.find(filesearch.pattern("*" * 90 + "ab*"))[0], [])
        self.assertLess(time.monotonic() - inizio, 3)
        with mock.patch.object(filesearch, "CHUNK", 300):  # the pieces are joined without losing names
            self.assertEqual(len(ix.find(filesearch.pattern("aaa*"), massimo=9999)[0]), 3000)
            self.assertEqual(ix.find(filesearch.pattern("zz"), limite=-1), ([], False))

    def test_records_of_the_file_table(self):
        def record(numero, padre, attributi, nome):
            n = nome.encode("utf-16-le")
            lungo = (60 + len(n) + 7) // 8 * 8
            return struct.pack("<IHHQQqqIIIIHH", lungo, 2, 0, numero | 7 << 48, padre, 0, 0, 0, 0, 0, attributi, len(n), 60).ljust(60, b"\0") + n.ljust(lungo - 60, b"\0")
        blocco = record(20, 5, 16, "Users") + record(40, 20, 32, "però.txt")
        self.assertEqual(list(filesearch.parse(blocco)), [(20, 5, 16, "Users"), (40, 20, 32, "però.txt")])

    def test_fallback_and_memory(self):
        def negato(lettera):
            raise OSError(5, "administrator rights are needed")
        s = filesearch.FileSearch(True, negato, lambda q, k: ["C:\\a\\b.txt"], lambda: ["C"])
        d = s.search("b.txt")
        self.assertEqual((d["source"], d["results"][0]["name"], d["results"][0]["folder"]), ("windows", "b.txt", "C:\\a"))
        letture = []

        def record(lettera):
            letture.append(lettera)
            return iter(self.RECORDS)
        s = filesearch.FileSearch(True, record, lambda q, k: [], lambda: ["C"])
        self.assertEqual(s.search("budget")["source"], "disk")
        s.search("mare")
        self.assertEqual(letture, ["C"])
        s._used -= filesearch.IDLE + 1
        s.tick()
        self.assertEqual(s._index, {})
        with self.assertRaises(filesearch.SearchError):
            s.search("budget", "nothing")

    def test_windows_search_query_cannot_be_escaped(self):
        with mock.patch("wmm.agent.restore._powershell", return_value=mock.Mock(returncode=0, stdout='["file:C:/Users/Anna/a b.txt","outlook:x"]')) as p:
            self.assertEqual(filesearch._windows_search("a' OR '1'='1 \"", ""), ["C:\\Users\\Anna\\a b.txt"])
        sql = p.call_args[0][2]["WMM_SEARCH"]
        self.assertNotIn("WMM_SEARCH", sql)
        self.assertEqual(sql.count("'") % 2, 0)
        self.assertIn("LIKE '%OR%'", sql)
        self.assertNotIn("SELECT", p.call_args[0][0])


class RoutesTests(unittest.TestCase):
    """The routes, on an agent that may change things but whose changes are all given by the test."""
    preview = False
    admin = True
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request

    def ask(self, metodo, percorso, corpo=None, **k):
        stato, dati, _ = self.request(metodo, "/api/v1" + percorso, corpo, **k)
        return stato, dati

    def test_profile_on_and_off(self):
        voce = [{"root": undo.HKCU, "key": "Software\\WMM-Test-220", "name": "x", "existed": False}]
        with mock.patch.object(profiles, "apply", return_value={"profile": "game", "changed": 2, "skipped": []}), mock.patch.object(undo, "finished", return_value=voce), \
                mock.patch.object(undo, "restore", return_value=(1, [])) as rimetti:
            self.assertEqual(self.ask("POST", "/profiles/game/on", {})[0], 200)
            self.assertEqual(self.ask("GET", "/profiles")[1]["active"]["profile"], "game")
            stato, d = self.ask("POST", "/profiles/quiet/on", {})  # one at a time: the first is put back
            self.assertEqual((stato, rimetti.call_count), (200, 1))
            self.assertEqual(self.ask("POST", "/profiles/off", {})[1]["profile"], "quiet")
            self.assertEqual(self.ask("POST", "/profiles/off", {})[0], 409)
            self.ask("POST", "/profiles/work/on", {})
            numero = self.ask("GET", "/profiles")[1]["active"]["run_id"]
            self.assertEqual(self.ask("POST", f"/history/runs/{numero}/undo", {})[0], 200)  # ended from History
            self.assertIsNone(self.ask("GET", "/profiles")[1]["active"])
        self.assertEqual(self.ask("POST", "/profiles/turbo/on", {})[0], 404)

    def test_refused_changes_are_closed_in_history(self):
        stato, d = self.ask("POST", "/files/delete-later", {"path": os.path.join(os.environ["SystemRoot"], "win.ini"), "confirmed": True})
        self.assertEqual(stato, 409)
        self.assertEqual(self.ask("GET", "/history?limit=5")[1]["runs"][0]["status"], "error")
        self.assertEqual(self.ask("POST", "/files/delete-later", {"path": __file__})[0], 400)  # not confirmed

    def test_moves_are_written_in_history(self):
        with mock.patch.object(mover.Mover, "check", return_value={}), mock.patch.object(mover.Mover, "start", side_effect=lambda p, d, fine: fine(
                {"error": "", "left_behind": [], "back": False, "bytes": 5000}) or {"active": True}):
            self.assertEqual(self.ask("POST", "/move", {"path": "C:\\Games\\X", "disk": "D", "confirmed": True})[0], 202)
        riga = self.ask("GET", "/history?limit=5")[1]["runs"][0]
        self.assertEqual((riga["action_id"], riga["status"]), ("storage.move", "ok"))
        self.assertEqual(self.ask("POST", "/move", {"path": "C:\\Windows", "disk": "D", "confirmed": True})[0], 409)
        self.assertEqual(self.ask("POST", "/move/00000000/back", {"confirmed": True})[0], 404)

    def test_reading(self):
        self.agent.recorder.add(sample())
        for percorso in ("/recorder", "/recorder/at?t=2026-12-20T10:00", "/energy", "/speed", "/stress", "/frames", "/move"):
            self.assertEqual(self.ask("GET", percorso)[0], 200, percorso)
        self.assertEqual(self.ask("GET", "/recorder?day=x")[0], 400)
        self.assertEqual(self.ask("PUT", "/recorder", {"price": "0,25"})[1]["price"], 0.25)
        self.assertEqual(self.ask("PUT", "/recorder", {"enabled": "no"})[0], 400)
        self.assertEqual(self.ask("POST", "/stress", {"minutes": 1, "limit": 90})[0], 400)
        self.assertEqual(self.ask("POST", "/stress", {"minutes": 1, "limit": 900, "confirmed": True})[0], 409)
        self.assertEqual(self.ask("POST", "/files/search", {"q": "a"})[0], 409)

    def test_names_of_files_need_the_key_of_the_console(self):
        for percorso in ("/files/search", "/move/candidates"):
            self.assertIn(self.request("GET", "/api/v1" + percorso)[0], (404, 405))
            self.assertIn(self.request("POST", "/api/v1" + percorso, {"q": "budget"}, token=None)[0], (401, 403))

    def test_the_rules_of_the_runs(self):
        from wmm.agent import appsettings
        casa = tempfile.TemporaryDirectory(prefix="wmm-test-")
        self.addCleanup(casa.cleanup)
        percorso = os.path.join(casa.name, "x.txt")
        Path(percorso).write_text("x", encoding="utf-8")
        richieste = (("/files/delete-later", {"path": percorso}), ("/move", {"path": casa.name, "disk": "D"}), ("/move/00000000/back", {}))
        with mock.patch.object(locks, "delete_at_restart", return_value={"path": percorso, "restart": True}) as cancella:
            for regola, valido in (({"block_high_risk": True}, None), ({"require_reason": True}, {"reason": "ticket 12"}),
                                   ({"confirm_high_with_name": True}, {"confirm_name": self.agent.hostname})):
                regole = dict(appsettings.load(self.agent.data_dir), **regola)
                with mock.patch.object(appsettings, "load", return_value=regole):
                    for dove, corpo in richieste:
                        self.assertIn(self.ask("POST", dove, dict(corpo, confirmed=True))[0], (400, 409), (regola, dove))
                    self.assertEqual(cancella.call_count, 0 if valido is None or "reason" in valido else 1)
                    if valido:
                        self.assertEqual(self.ask("POST", "/files/delete-later", dict(richieste[0][1], confirmed=True, **valido))[0], 200)

    def test_permissions(self):
        self.ask("POST", "/auth/setup", {"username": "admin", "password": "Adm1n!Speed2026"})
        conti = self.agent.accounts
        conti.create_user({"username": "vera", "role_id": "viewer", "password": "V1ewer!Speed2026"})
        vera = {"X-WMM-Session": self.ask("POST", "/auth/login", {"username": "vera", "password": "V1ewer!Speed2026"})[1]["token"]}
        self.assertEqual(self.ask("GET", "/recorder", headers=vera)[0], 200)
        for metodo, percorso in (("POST", "/files/search"), ("POST", "/files/versions"), ("POST", "/move"), ("POST", "/profiles/game/on"), ("POST", "/stress"),
                                 ("POST", "/files/delete-later"), ("POST", "/files/reveal"), ("DELETE", "/recorder")):
            self.assertEqual(self.ask(metodo, percorso, None if metodo == "GET" else {}, headers=vera)[0], 403, percorso)


if __name__ == "__main__":
    unittest.main()
