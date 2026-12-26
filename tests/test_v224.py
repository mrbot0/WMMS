"""Tests for 2.24: what is running with the time left, the icon next to the clock. No icon is put in the taskbar of this PC:
the calls to Windows are answered by FakeShell, and nothing the menu starts reaches a real tool."""
import os
import re
import struct
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import test_api
from tests.test_v222 import wait_for
from wmm.agent import actions, bulk, jobs, profiles, tray
from wmm.server import api, routes224
from wmm.server.errors import ApiError

JS = Path(__file__).resolve().parent.parent / "wmm" / "web" / "js"
GOOD = {"score": 91, "issues": 1, "progress": [], "accounts": False, "can_change": True, "can_stop": True, "profile": "game"}


class FakeShell:
    """Windows as the icon sees it: a queue of messages, and the list of what was asked."""

    def __init__(self, choice="", yes=True, taskbar=True):
        self.choice, self.yes, self.taskbar = choice, yes, taskbar
        self.said, self.tips, self.menus, self.questions, self.icons, self.destroyed = [], [], [], [], [], []
        self.queue, self.wait = [], threading.Condition()
        self.proc = None
        self.u, self.k = self, self

    def notify(self, cosa, d):
        if cosa in (tray.NIM_ADD, tray.NIM_MODIFY) and not self.taskbar:
            return False
        self.said.append(cosa)
        if d.uFlags & tray.NIF_TIP:
            self.tips.append(d.szTip)
        if d.uFlags & tray.NIF_INFO:
            self.tips.append("! " + d.szInfo if d.dwInfoFlags & tray.NIIF_WARNING == tray.NIIF_WARNING else "> " + d.szInfo)
        return True

    def icon(self, stato):
        self.icons.append(stato)
        return len(self.icons)

    def choose(self, hwnd, voci):
        self.menus.append(voci)
        return self.choice

    def ask(self, testo):
        self.questions.append(testo)
        return self.yes

    # user32 and kernel32
    def GetModuleHandleW(self, nome): return 1
    def RegisterClassW(self, classe):
        self.proc = classe._obj.lpfnWndProc
        return 1
    def RegisterWindowMessageW(self, nome): return 0xC123
    def CreateWindowExW(self, *a): return 77
    def ChangeWindowMessageFilterEx(self, *a): return 1
    def SetTimer(self, *a): return 1
    def DefWindowProcW(self, *a): return 0
    def UnregisterClassW(self, *a): return 1
    def DestroyIcon(self, i): self.destroyed.append(i)
    def DestroyWindow(self, hwnd): self.PostMessageW(hwnd, tray.WM_DESTROY, 0, 0)
    def PostQuitMessage(self, codice): self.PostMessageW(0, "quit", 0, 0)

    def PostMessageW(self, *m):
        with self.wait:
            self.queue.append(m)
            self.wait.notify()

    def GetMessageW(self, dove, *a):
        with self.wait:
            self.wait.wait_for(lambda: self.queue, 10)
            self.now = self.queue.pop(0) if self.queue else (0, "quit", 0, 0)
        return 0 if self.now[1] == "quit" else 1

    def DispatchMessageW(self, m): self.proc(*self.now)


@unittest.skipUnless(os.name == "nt", "Windows only")
class TrayTests(unittest.TestCase):
    def tray(self, shell, stato=None, fai=None, lang="en"):
        t = tray.Tray(lambda: stato if stato is not None else dict(GOOD), fai or (lambda c: ""), lang, shell)
        t.start()
        self.addCleanup(t.stop)
        return t

    def test_what_it_says(self):
        en, it = tray.WORDS["en"], tray.WORDS["it"]
        self.assertEqual(set(en), set(it))
        self.assertEqual([re.findall(r"\{\w+\}", en[k]) for k in en], [re.findall(r"\{\w+\}", it[k]) for k in en])
        self.assertEqual(tray.lines(GOOD, en), ["Health of the PC: 91 of 100", "1 thing to improve"])
        self.assertEqual(tray.lines(dict(GOOD, issues=0), it), ["Salute del PC: 91 su 100", "Niente da migliorare"])
        self.assertEqual(tray.lines({"score": None}, en), ["The PC was never checked"])
        corsa = {"kind": "run", "percent": 45.4, "left": 130}
        self.assertEqual(tray.lines(dict(GOOD, issues=3, progress=[corsa, {"kind": "scan"}]), it), ["Manutenzione: 45%", "circa 2 min alla fine", "Salute del PC: 91 su 100", "3 cose da migliorare"])
        self.assertEqual(tray.lines(dict(GOOD, progress=[{"kind": "scan", "percent": None, "left": None}]), en)[0], "Checking the PC…")
        self.assertEqual([tray.how_long(s, en) for s in (None, 12, 70, 3600)], ["", "less than a minute left", "about 1 min left", "about 60 min left"])
        self.assertEqual([tray.look(dict(GOOD, score=p)) for p in (80, 79, 59, None)], ["ok", "attention", "problem", "unknown"])
        self.assertEqual(tray.look(dict(GOOD, progress=[corsa])), "busy")

    def test_what_it_offers(self):
        def comandi(**k):
            return [(v[0], bool(v[2] & tray.MF_GRAYED)) for v in tray.menu(dict(GOOD, **k), tray.WORDS["en"]) if v[0]]
        self.assertEqual(comandi(), [("open", False), ("tune", False), ("scan", False), ("slow", False), ("hide", False), ("stop", False)])
        self.assertEqual(comandi(accounts=True), [("open", False)])  # who may do what is decided after the sign-in
        self.assertEqual(comandi(can_change=False, can_stop=False), [("open", False), ("scan", False), ("slow", False), ("hide", False)])
        self.assertEqual(comandi(progress=[{"kind": "run", "percent": 1, "left": None}])[1:3], [("tune", True), ("scan", True)])
        profili = next(v for v in tray.menu(GOOD, tray.WORDS["en"]) if v[3])[3]
        self.assertEqual([(v[0], bool(v[2] & tray.MF_CHECKED)) for v in profili], [("profile:game", True), ("profile:work", False), ("profile:quiet", False), ("profile:", False)])
        self.assertEqual({v[0][8:] for v in profili if v[0] != "profile:"}, set(profiles.PROFILES))

    def test_the_drawing(self):
        for lato in (16, 20, 32):
            d = tray.picture(lato, "ok")
            self.assertEqual(struct.unpack("<IiiHH", d[:16]), (40, lato, lato * 2, 1, 32))
            self.assertEqual(len(d), 40 + lato * lato * 4 + ((lato + 31) // 32) * 4 * lato)

        def pixel(d, x, y):  # from the top left
            return d[40 + ((31 - y) * 32 + x) * 4:][:4]
        d = tray.picture(32, "problem")
        r, g, b = tray.COLORS["problem"]
        self.assertEqual(pixel(d, 24, 24), bytes((b, g, r, 255)))
        self.assertEqual((pixel(d, 0, 0)[3], pixel(d, 2, 16)), (0, bytes((0xBD, 0x6C, 0x0F, 255))))
        self.assertEqual(len({tray.picture(16, s) for s in tray.COLORS}), len(tray.COLORS))

    def test_a_life(self):
        s, stato, chiesti = FakeShell(choice="tune"), dict(GOOD), []
        t = self.tray(s, stato, lambda c: chiesti.append(c) or "Done.")
        self.assertTrue(t.running and t.visible)
        self.assertEqual((s.said, s.icons), ([tray.NIM_ADD, tray.NIM_SETVERSION], ["ok"]))
        self.assertIn("91 of 100", s.tips[0])
        s.PostMessageW(77, tray.WM_TIMER, 0, 0)  # nothing new: nothing is asked of Windows
        stato["progress"] = [{"kind": "run", "percent": 10, "left": None}]
        s.PostMessageW(77, tray.WM_TIMER, 0, 0)
        self.assertTrue(wait_for(lambda: len(s.said) == 3))
        self.assertEqual((s.said[2], s.icons, s.destroyed), (tray.NIM_MODIFY, ["ok", "busy"], [1]))
        s.PostMessageW(77, tray.WM_ICON, 0, tray.NIN_SELECT)
        self.assertTrue(wait_for(lambda: chiesti == ["open"]))
        s.PostMessageW(77, tray.WM_ICON, 0, tray.WM_CONTEXTMENU)
        self.assertTrue(wait_for(lambda: chiesti == ["open", "tune"] and "> Done." in s.tips))
        s.PostMessageW(77, 0xC123, 0, 0)  # Explorer started again
        self.assertTrue(wait_for(lambda: s.said.count(tray.NIM_ADD) == 2))
        t.stop()
        self.assertFalse(t.running or t.visible)
        self.assertEqual((s.said[-1], s.destroyed, t.error), (tray.NIM_DELETE, [1, 2], ""))
        t.start()  # turned on again in Settings
        self.assertTrue(t.visible)

    def test_errors(self):
        def rotto(comando):
            raise ApiError(409, "It could not start.")
        s = FakeShell(choice="tune")
        t = self.tray(s, fai=rotto)
        s.PostMessageW(77, tray.WM_ICON, 0, tray.WM_CONTEXTMENU)
        self.assertTrue(wait_for(lambda: "! It could not start." in s.tips))
        with mock.patch.object(t, "_status", side_effect=OSError("database busy")):
            s.PostMessageW(77, tray.WM_TIMER, 0, 0)
            self.assertTrue(wait_for(lambda: t.error == "database busy"))
        self.assertTrue(t.running)

    def test_no_taskbar_yet(self):  # Windows starts the console before its taskbar: tried again
        s = FakeShell(taskbar=False)
        t = self.tray(s)
        self.assertTrue(t.running and not t.visible)
        s.taskbar = True
        s.PostMessageW(77, tray.WM_TIMER, 0, 0)
        self.assertTrue(wait_for(lambda: t.visible))

    def test_stop_asks_first(self):
        s, chiesti = FakeShell(choice="stop", yes=False), []
        t = self.tray(s, fai=lambda c: chiesti.append(c) or "")
        t._menu()
        self.assertEqual((len(s.questions), chiesti), (1, []))
        s.yes = True
        t._menu()
        self.assertTrue(wait_for(lambda: chiesti == ["stop"]))

    def test_the_real_window(self):
        """The window, its messages and the picture are the ones of Windows; only the icon in the taskbar is not asked for."""
        vero = tray.Shell()
        with mock.patch.object(tray.Shell, "notify", return_value=True) as detto:
            t = self.tray(vero)
            self.assertTrue(t.visible, t.error)
            self.assertTrue(t._icon)
            t.say("x")
            self.assertTrue(wait_for(lambda: len(detto.call_args_list) >= 3))
            t.stop()
        self.assertEqual((t.running, t.error, detto.call_args_list[-1].args[0]), (False, "", tray.NIM_DELETE))


class TimeLeftTests(unittest.TestCase):
    def job(self, passati, percento=None, fatti=1):
        j = jobs.Job(["a", "b", "c"], "manual", [1.0, 2.0, 5.0])
        j.active, j.results, j.step_percent = True, [{}] * fatti, percento
        j.step_started = j.clock() - passati
        return j.seconds_left()

    def test_a_run(self):
        self.assertAlmostEqual(self.job(30), 390, delta=2)  # 2 min less 30 s, and the 5 min of the last one
        self.assertAlmostEqual(self.job(60, 50), 360, delta=2)  # the step says it is half way
        self.assertAlmostEqual(self.job(150), 312, delta=2)  # a little late
        self.assertIsNone(self.job(400))  # much later than usual: no number is better than a wrong one
        self.assertIsNone(self.job(1, fatti=3))

    def test_the_pace(self):
        self.assertEqual((routes224._pace(5, 10, 20), routes224._pace(0, 10, 20), routes224._pace(10, 10, 20)), (20, None, None))


class RoutesTests(unittest.TestCase):
    admin = True
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request

    def ask(self, metodo, percorso, corpo=None, **k):
        stato, dati, _ = self.request(metodo, "/api/v1" + percorso, corpo, **k)
        return stato, dati

    def patch(self, oggetto, nome, valore):
        p = mock.patch.object(oggetto, nome, valore)
        self.addCleanup(p.stop)
        return p.start()

    def test_everything_in_progress(self):
        a = self.agent
        self.assertEqual(self.ask("GET", "/activity")[1]["progress"], [])
        self.assertNotIn("removals", a.__dict__.get("_speed_parts") or {})  # looking makes nothing
        corsa = {"id": "j", "active": True, "current": "cleanup.temp", "titles": ["x"], "done": 1, "total": 4, "percent": 30, "left": 50, "estimated": True, "started": 1.0}
        self.patch(a.jobs, "list", lambda: [corsa, dict(corsa, id="old", active=False)])
        t = a.tasks.start("scan", "Full scan · all areas", 10)
        a.tasks._tasks[t]["started"] = time.time() - 40
        for i in range(4):
            a.tasks.step(t, f"Area {i}")
        a.tasks.start("scan", "Wi-Fi scan", 1)
        fermo = threading.Event()
        coda = a._part("removals", lambda: bulk.Queue(lambda voce, q: (fermo.wait(10), ("done", ""))[1]))
        coda.start([{"id": "1", "name": "Foo"}, {"id": "2", "name": "Bar"}])
        a._speed_parts["mover"] = mock.Mock(status=lambda: {"active": True, "percent": 12, "left": 90})
        a._speed_parts["stress"] = mock.Mock(state={"active": True, "started": time.time() - 60, "minutes": 5})
        righe = {r["id"] if r["kind"] != "scan" else r["title"]: r for r in self.ask("GET", "/activity")[1]["progress"]}
        fermo.set()
        self.assertEqual(list(righe), ["j", "Wi-Fi scan", "Full scan · all areas", "removals", "mover", "stress"])
        self.assertEqual((righe["j"]["percent"], righe["j"]["left"], righe["j"]["title"]), (30, 50, "cleanup.temp"))
        self.assertEqual((righe["Full scan · all areas"]["percent"], righe["Full scan · all areas"]["step"]), (40, "Area 3"))
        self.assertAlmostEqual(righe["Full scan · all areas"]["left"], 60, delta=3)
        self.assertEqual((righe["Wi-Fi scan"]["percent"], righe["Wi-Fi scan"]["left"]), (None, None))
        self.assertEqual((righe["removals"]["title"], righe["removals"]["step"], righe["removals"]["total"], righe["removals"]["left"]), ("Removing programs", "Foo", 2, None))
        self.assertAlmostEqual(righe["stress"]["left"], 240, delta=3)
        pagine = {r["page"][2:].split("?")[0] for r in righe.values()}
        testo = "".join(f.read_text(encoding="utf-8") for f in JS.rglob("*.js"))
        for p in pagine:
            self.assertRegex(testo, rf"Pages\.{p}\b|\"{p}\"")

    def test_a_list_and_its_pace(self):
        voci = [{"name": "A", "state": "done", "seconds": 10}, {"name": "B", "state": "skipped", "seconds": 0}, {"name": "C", "state": "running", "seconds": 3}, {"name": "D", "state": "waiting", "seconds": 0}]
        r = self.agent._queue_line("removals", "Removing programs", "#/apps", voci)
        self.assertEqual((r["done"], r["total"], r["percent"], r["left"], r["step"]), (2, 4, 50, 20, "C"))
        r = self.agent._queue_line("upkeep", "", "", voci[2:3])
        self.assertEqual((r["title"], r["step"], r["percent"], r["left"]), ("C", "", None, None))

    def test_the_setting(self):
        a, finta = self.agent, mock.Mock(running=False, visible=False, error="")
        self.assertEqual(self.ask("GET", "/tray"), (200, {"enabled": True, "visible": False, "possible": True, "error": ""}))
        self.patch(routes224, "as_system", lambda: True)
        a.start_tray(lambda *x: finta)
        self.assertIsNone(a._tray)  # the background agent has no desktop
        self.patch(routes224, "as_system", lambda: False)
        a.start_tray(lambda *x: finta)
        finta.start.assert_called_once()
        finta.running = True
        self.assertEqual(self.ask("PUT", "/settings", {"tray": "0"})[0], 200)
        finta.stop.assert_called_once()
        self.assertFalse(self.ask("GET", "/tray")[1]["enabled"])
        self.assertEqual(self.ask("PUT", "/settings", {"tray": "maybe"})[0], 400)

    def test_its_status(self):
        a = self.agent
        s = a.tray_status()
        self.assertEqual((s["score"], s["issues"], s["profile"], s["can_stop"]), (None, 0, "", True))
        a.scan("cleanup")
        self.assertIsNone(a.tray_status()["score"])  # read once a minute
        a._tray_score = None
        s = a.tray_status()
        self.assertEqual((s["score"], s["issues"]), (a.dashboard()["scores"]["overall"], len(a.recommendations())))

    def test_its_commands(self):
        a, aperti, w = self.agent, [], tray.WORDS["en"]
        a.port = 8765
        self.patch(routes224.webbrowser, "open", aperti.append)
        self.assertEqual((a.tray_do("open"), a.tray_do("slow")), ("", ""))
        self.assertEqual(aperti, [f"http://127.0.0.1:8765/#k={a.token}", f"http://127.0.0.1:8765/#k={a.token}&p=performance?tab=slowdowns"])
        self.assertIn("&p=([a-z-]+", (JS / "api.js").read_text(encoding="utf-8"))
        self.assertEqual(a.tray_do("hide"), w["hidden"])
        self.assertEqual(a.store.settings()["tray"], "0")
        self.patch(a, "scan_all", lambda: {"scores": {"overall": 88}})
        self.assertEqual(a.tray_do("scan"), "The check is over: 88 of 100.")
        via = []
        self.patch(a, "profile_on", via.append)
        self.patch(a, "profile_off", lambda: via.append("off"))
        self.assertEqual((a.tray_do("profile:work"), a.tray_do("profile:"), via), ("Profile on: Work", w["profile_off"], ["work", "off"]))
        with self.assertRaises(ApiError):
            a.tray_do("format c:")
        with mock.patch.object(a, "shutdown") as spento:
            a.tray_do("stop")
        spento.assert_called_once()
        a.admin = False
        with self.assertRaisesRegex(ApiError, "without administrator rights"):
            a.tray_do("tune")

    def test_the_tune_up(self):
        a, w = self.agent, tray.WORDS["en"]
        passi, partiti = next(p["actions"] for p in actions.PLAYBOOKS if p["id"] == "quick"), []
        esito = {"active": False, "results": [{"status": "ok", "bytes_freed": 3 << 20}, {"status": "ok", "bytes_freed": None}]}
        self.patch(a, "start_run", lambda ids, confirmed: partiti.append((ids, confirmed)) or "j")
        self.patch(a.jobs, "status", lambda i: esito)
        self.assertEqual(a.tray_do("tune"), "Done. 3.0 MB freed.")
        self.assertEqual(partiti[0][1], False)
        self.assertEqual(partiti[0][0], [i for i in passi if actions.CATALOG[i].risk == "safe"])  # nobody can confirm from a menu
        self.assertTrue(partiti[0][0])
        esito["results"][0]["bytes_freed"] = 0
        self.assertEqual(a.tray_do("tune"), "Done. Everything went well.")
        esito["results"][0]["status"] = "error"
        with self.assertRaisesRegex(ApiError, "1 of 2 did not work"):
            a.tray_do("tune")
        self.patch(a, "start_run", mock.Mock(side_effect=ApiError(409, "blocked by the policy")))
        with self.assertRaisesRegex(ApiError, w["refused"]):
            a.tray_do("tune")
        # The rule "write the reason" counts here too: nothing starts, and the page that asks for it opens.
        aperti = []
        a.port = 8765
        self.patch(routes224.webbrowser, "open", aperti.append)
        self.patch(a, "start_run", lambda ids, confirmed: self.fail("started without a reason"))
        self.patch(routes224.appsettings, "load", lambda cartella, vere=routes224.appsettings.load: dict(vere(cartella), require_reason=True))
        with self.assertRaisesRegex(ApiError, w["reason"]):
            a.tray_do("tune")
        self.assertTrue(aperti[0].endswith("&p=playbooks"))
        self.patch(a, "progress", lambda: [{"kind": "run"}])
        for comando in ("tune", "scan"):
            with self.assertRaisesRegex(ApiError, "already running"):
                a.tray_do(comando)

    def test_with_accounts_it_only_opens(self):
        a, aperti = self.agent, []
        self.patch(routes224.webbrowser, "open", aperti.append)
        self.patch(type(a.accounts), "enabled", property(lambda s: True))
        self.patch(a, "start_run", mock.Mock(side_effect=AssertionError("no tool from the icon")))
        self.patch(a, "shutdown", mock.Mock(side_effect=AssertionError("not without signing in")))
        for comando in ("tune", "stop", "profile:game", "scan", "hide"):
            self.assertEqual(a.tray_do(comando), "")
        self.assertEqual(len(aperti), 5)
        s = a.tray_status()
        self.assertEqual((s["accounts"], s["profile"]), (True, ""))

    def test_the_icon_goes_before_the_program(self):
        self.agent._tray = finta = mock.Mock()
        with mock.patch.object(api.shutdown, "stop_self") as fine:
            fine.side_effect = lambda: finta.stop.assert_called_once()
            self.agent._stop_self()
        fine.assert_called_once()


if __name__ == "__main__":
    unittest.main()
