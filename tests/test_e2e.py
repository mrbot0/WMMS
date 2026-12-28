"""Browser test of the console: every page in headless Chromium against an agent in preview mode with test data.
Needs Node.js and Playwright (npm i -g playwright && npx playwright install chromium, or WMM_PLAYWRIGHT=<node_modules>);
without them the test is skipped, so the suite still runs on any PC."""
import glob
import json
import os
import re
import shutil
import subprocess
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from tests import test_api, test_apps
from wmm.agent import apps, appsettings, updater

SCRIPT = Path(__file__).parent / "e2e" / "console_check.js"
I18N_SCRIPT = Path(__file__).parent / "e2e" / "i18n_check.js"
FLOWS_SCRIPT = Path(__file__).parent / "e2e" / "flows_check.js"
SPEED_SCRIPT = Path(__file__).parent / "e2e" / "speed_check.js"
NETWORK_SCRIPT = Path(__file__).parent / "e2e" / "network_check.js"
PRIVACY_SCRIPT = Path(__file__).parent / "e2e" / "privacy_check.js"
SUPPORT_SCRIPT = Path(__file__).parent / "e2e" / "support_check.js"
NAVIGATION_SCRIPT = Path(__file__).parent / "e2e" / "navigation_check.js"
EVERYONE_SCRIPT = Path(__file__).parent / "e2e" / "everyone_check.js"
LANGUAGE_SCRIPT = Path(__file__).parent / "e2e" / "language_check.js"
AGENTS_SCRIPT = Path(__file__).parent / "e2e" / "agents_check.js"
ROLES_SCRIPT = Path(__file__).parent / "e2e" / "roles_check.js"
REMOVAL_SCRIPT = Path(__file__).parent / "e2e" / "removal_check.js"
I18N_BASELINE = Path(__file__).parent / "e2e" / "i18n_baseline.json"


def playwright_modules():
    """The node_modules folder that holds Playwright: WMM_PLAYWRIGHT, the global npm folder or the npx cache."""
    candidati = [os.environ.get("WMM_PLAYWRIGHT", "")]
    npm = shutil.which("npm")
    if npm:
        try:
            candidati.append(subprocess.run([npm, "root", "-g"], capture_output=True, text=True, timeout=20).stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    candidati += sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\npm-cache\_npx\*\node_modules")))
    for cartella in candidati:
        if cartella and (Path(cartella) / "playwright" / "package.json").exists() and browser_installed(Path(cartella)):
            return cartella
    return None


def browser_installed(cartella: Path) -> bool:
    """Every Playwright version needs its own Chromium build: use a copy whose build is already downloaded."""
    try:
        browsers = json.loads((cartella / "playwright-core" / "browsers.json").read_text(encoding="utf-8"))["browsers"]
    except (OSError, ValueError, KeyError):
        return False
    radice = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright"))
    for voce in browsers:
        if voce.get("name") == "chromium-headless-shell":
            return (radice / f"chromium_headless_shell-{voce.get('revision')}").is_dir()
    return False


MODULES = playwright_modules() if shutil.which("node") else None
_SOURCE = None


def from_the_app(testo: str) -> bool:
    """Text written by the app (in its JavaScript or Python), not data of this PC such as the description of a Windows
    service or the name of a program: those stay as Windows or their makers wrote them."""
    global _SOURCE
    if _SOURCE is None:
        radice = Path(__file__).resolve().parent.parent / "wmm"
        _SOURCE = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in list(radice.rglob("*.js")) + list(radice.rglob("*.py"))
                            if "i18n_" not in f.name)
    pezzi = [p.strip() for p in re.split(r"[\d%°·:()\[\]/]+", testo) if len(p.strip()) >= 10 and " " in p.strip()]
    return any(p in _SOURCE for p in pezzi)


# Names, units and codes that are the same in both languages.
SAME = {"Windows", "Dashboard", "Boost", "Backup", "Computer", "Hardware", "Software", "Driver", "Server", "Client", "Router", "Password", "Online", "Offline", "Email", "Script",
        "Browser", "Download", "Firewall", "Playbook", "Defender", "Microsoft", "Antivirus", "Audio", "BitLocker", "Cloudflare 1.1.1.1", "Desktop", "English", "Firmware", "Google 8.8.8.8", "Italiano",
        "Microsoft Defender", "Provider", "Secure Boot", "Segoe UI", "Slot", "Standard", "Windows Firewall", "Windows Maintenance Manager", "Windows Update"}


def short_literals():
    """Every text written in the JavaScript of the console: a miss equal to one of them was simply never translated."""
    radice, fuori = Path(__file__).resolve().parent.parent / "wmm" / "web" / "js", set()
    for f in radice.rglob("*.js"):
        if f.name.startswith("i18n"):
            continue
        testo = re.sub(r"\bdata-no-i18n[^>]*>[^<]*<", "", f.read_text(encoding="utf-8"))
        for doppi, singoli in re.findall(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'', testo):
            pezzo = doppi or singoli
            fuori.add(pezzo.strip())
            fuori.update(p.strip() for p in re.findall(r"(?:^|>)([^<>]+)(?=<|$)", pezzo))
    return fuori


def left_in_english(misses):
    """2.19: short texts too (one word is enough), not only the sentences of the first check."""
    scritti = short_literals()
    return [m for m in misses if m in scritti and m not in SAME and not re.search(r"^[~<]? ?\d+ min$|[àèìòù]", m) and re.search(r"[a-z]{3}", m) and not re.search(r"^[a-z_]+$|https?:|\.\w{2,4}$|[\\/_@=]", m)]


def analyses():
    """Services and programs of every kind, so every text of the analyses is on screen: the same on every PC, and quick."""
    from wmm.agent import process_audit, service_audit
    pf = "C:\\Program Files\\"

    def svc(nome, cartella, azienda="Foo", **altro):
        return dict({"name": nome, "display": nome, "start": "Auto", "state": "Running", "company": azienda, "path": pf + cartella, "memory_mb": 20, "shared": 1}, **altro)
    servizi = [svc(n, "x.exe", "Microsoft Corporation") for n in ("DiagTrack", "RemoteRegistry", "Spooler", "SysMain", "SharedAccess", "GamingServices", "bthserv", "edgeupdate")] + [
        svc("FooUpdate", "Foo\\u.exe"), svc("FooHelper", "Foo\\h.exe", dependents=["Other"]), svc("Razer", "Razer\\r.exe"), svc("AnyDesk", "AnyDesk\\a.exe"),
        svc("FooTelemetry", "Foo\\t.exe"), svc("FooBig", "Foo\\b.exe", memory_mb=900), svc("Odd", "", path="C:\\Users\\x\\AppData\\odd.exe")]
    contesto = {"printers": 0, "bluetooth": 0, "xbox": False, "phone_link": True, "ssd": True, "admin": False}

    def proc(pid, nome, **altro):
        return dict({"pid": pid, "name": nome, "path": pf + "X\\" + nome, "memory_mb": 50, "cpu": 0, "uptime_s": 9000, "services": [], "critical": False}, **altro)
    nomi = ["explorer.exe", "msedge.exe", "Widgets.exe", "GameBar.exe", "FooUpdate.exe", "FooHelper.exe", "Razer.exe", "steam.exe", "Discord.exe", "chrome.exe", "node.exe", "Editor.exe"]
    righe = [proc(100 + i, n) for i, n in enumerate(nomi)]
    genitori = {r["pid"]: 0 if r["name"] == "node.exe" else 100 for r in righe}
    return (service_audit.analyze({"services": servizi, "context": contesto}, ["FooUpdate"]),
            process_audit.analyze(righe, genitori, {100, 111}, {111}))


SAMPLE = [test_apps.app("VLC media player", "3.0.18", installed="2023-01-01"), test_apps.app("Some Game", last_used="2026-10-30"),
          test_apps.app("OneLaunch"), test_apps.app("TeamViewer")]


@unittest.skipUnless(MODULES, "Node.js with Playwright is not installed")
class Console(unittest.TestCase):
    tearDown = test_api.ApiTests.tearDown

    def setUp(self):
        from wmm.agent import process_audit, service_audit
        servizi, processi = analyses()
        for modulo, dati in ((service_audit, servizi), (process_audit, processi)):
            finto = mock.patch.object(modulo, "collect", return_value=dati)
            finto.start()
            self.addCleanup(finto.stop)
        test_api.ApiTests.setUp(self)
        appsettings.save(self.agent.data_dir, {"console_lang": "en"})  # or every page would wait for the answer of the first start (2.26)
        # GitHub answers few questions per hour: the pages of these tests do not ask it.
        finto = mock.patch.object(updater, "check", return_value={"available": False, "current": "0", "latest": None, "reason": "The project has no release yet."})
        finto.start()
        self.addCleanup(finto.stop)

    admin = True

    def programs(self):
        """The programs of a pretend PC, and no network adapter: the shared fixture refuses network scans on purpose."""
        dati = {"apps": SAMPLE, "store": [], "browsers": [{"id": "chrome", "name": "Google Chrome", "cache_mb": 900.0, "files": 10, "running": False}],
                "installers": {"files": [], "count": 0, "mb": 0, "folder": "C:\\Users\\x\\Downloads"}, "errors": [], "winget": True,
                "usage_source": "test", "scanned": "2026-11-03T10:00:00", "rules": apps.RULES_INFO}
        dati["suggestions"] = apps.suggestions(SAMPLE, [], dati["browsers"])
        for oggetto, nome, valore in ((apps, "scan", dati), (test_api.inventory, "collect_network", {"adapters": [], "targets": [], "errors": []})):
            finto = mock.patch.object(oggetto, nome, return_value=valore)
            finto.start()
            self.addCleanup(finto.stop)

    def test_every_page_loads_without_errors(self):
        self.agent.preview = True  # nothing the pages do can change this PC
        self.programs()
        risultato = subprocess.run(["node", str(SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=600, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the browser check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito, indent=1))
        self.assertGreaterEqual(esito.get("pages", 0), 27)

    def test_critical_flows(self):
        """2.11: sign-in, what a role sees, a run that needs approval, the decision, users and clients (accounts on)."""
        from wmm.agent import accounts as A, actions as azioni
        self.agent.preview = True
        conti = self.agent.accounts
        conti.setup("admin", "Adm1n!Flows2026")
        conti.create_user({"username": "vera", "role_id": "viewer", "password": "V1ewer!Flows2026"})
        # Help desk: sees every page and may run every tool, but not without a second person (no approvals.bypass).
        ruolo = conti.create_role({"name": "Help desk", "permissions": sorted(p for p in A.ALL if p.startswith(("run.", "view.")))})
        conti.create_user({"username": "luca", "role_id": ruolo["id"], "password": "H3lpdesk!Flows2026"})
        appsettings.save(self.agent.data_dir, {"approval_levels": ["moderate", "high"]})
        strumento = next(a.id for a in azioni.CATALOG.values() if a.risk == "moderate" and a.kind != "report" and not a.id.startswith("custom."))
        self.agent._central_server.save_tenant({"name": "Rossi Impianti"})
        dati = {"admin": ["admin", "Adm1n!Flows2026"], "viewer": ["vera", "V1ewer!Flows2026"], "helpdesk": ["luca", "H3lpdesk!Flows2026"],
                "tool": strumento, "tenant": "Rossi Impianti"}
        risultato = subprocess.run(["node", str(FLOWS_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token, json.dumps(dati)], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=600, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the flows check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito, indent=1))
        self.assertGreaterEqual(esito.get("steps", 0), 9)

    def test_removal_of_the_program(self):
        """2.29: the question of the uninstallation, for a PC where the program is installed (this folder is not)."""
        self.agent.preview = self.agent.jobs.preview = True
        cosa = {"kind": "copy", "root": r"C:\Program Files\WindowsMaintenanceManager", "data_dir": r"C:\Program Files\WindowsMaintenanceManager\dati", "data_size": 12 * 1024 * 1024,
                "tasks": ["WMM-Autostart", "WMM-Schedule-1"], "decoys": 4, "blocked": ["game.exe"], "refusal": ""}
        with mock.patch("wmm.uninstall.facts", return_value=cosa):
            risultato = subprocess.run(["node", str(REMOVAL_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token] + [x for x in [os.environ.get("WMM_PICTURES")] if x], capture_output=True,
                                       text=True, encoding="utf-8", errors="replace", timeout=300, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the check of the removal: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertGreater(esito["steps"], 12)
        self.assertEqual(left_in_english(esito["misses"]), [])

    def test_roles_with_some_areas(self):
        """2.28.1: the shared pages for a role that sees six areas, for one that sees none and for the Auditor, on a PC scanned on two days."""
        from tests import test_v2281
        self.agent.preview = self.agent.jobs.preview = True
        conti, store, pc = self.agent.accounts, self.agent.store, self.agent.machine_id
        test_v2281.fill(self.agent)
        with store._db() as db:  # the first scans become the ones of yesterday, so that before and after have two days to compare
            db.execute("UPDATE scans SET created = ?", ((datetime.now() - timedelta(days=1)).isoformat(timespec="seconds"),))
        for a, punti in test_v2281.SCORES.items():
            store.save_scan(pc, a, punti + 1, store.last_scan(pc, a)["data"])
        conti.setup("admin", "Adm1n!Aree2026")
        for nome, ruolo in (("sara", test_v2281.without("storage", "security", "integrity")), ("nino", ["view.dashboard", "view.history", "view.recommendations", "view.activity"])):
            conti.create_user({"username": nome, "role_id": conti.create_role({"name": "Role " + nome, "permissions": sorted(ruolo)})["id"], "password": "Ar3a!Pochi2026"})
        conti.create_user({"username": "rita", "role_id": "auditor", "password": "Ar3a!Pochi2026"})
        with mock.patch.object(type(self.agent), "services_audit", return_value=None), mock.patch.object(type(self.agent), "processes_audit", return_value=None), \
                mock.patch("wmm.agent.boost.read_state", return_value=dict(test_v2281.STATE)):
            risultato = subprocess.run(["node", str(ROLES_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token, json.dumps({k: [n, "Ar3a!Pochi2026"] for k, n in (("some", "sara"), ("none", "nino"), ("all", "rita"))})]
                                       + [x for x in [os.environ.get("WMM_PICTURES")] if x], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the check of the roles: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertGreater(esito["steps"], 40)
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def test_speed_and_files(self):
        """2.20: the new tabs of Performance and Storage with a slow day, a game and a locked file, in Italian."""
        import time
        from datetime import datetime, timedelta
        from wmm.agent import filesearch, frames, locks, mover, shadows, speed, stress
        self.agent.preview = True
        ieri = (datetime.now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        registratore = self.agent.recorder
        for minuto in range(14 * 60, 16 * 60 + 30):
            lento = 15 * 60 + 30 <= minuto < 15 * 60 + 40
            registratore._write(int((ieri + timedelta(minutes=minuto)).timestamp()), [{"cpu": 12.0, "mem": 60.0, "disk": 99.0 if lento else 5.0, "net": 1000.0, "watts": 50.0,
                                "top": {"cpu": [["TiWorker", 11.0]], "io": [["TiWorker", 42_000_000]], "mem": [["chrome", 2400]]}}])
        misure = iter([1.0, 1.2, 1.4])

        def misura(data_dir, label="", parti=None):
            k = next(misure)
            valori = {n: v / k if n == "start_ms" else v * k for n, v in speed.REFERENCE.items()}
            return vera(data_dir, label, {"tutto": lambda: valori})
        vera = speed.measure
        file = "C:\\Users\\x\\bilancio.xlsx"
        calda = {"active": False, "started": time.time() - 9, "minutes": 5, "limit": 90, "memory": False, "samples": [{"s": 60, "cpu": 96.0, "gpu": 60.0, "clock": 100.0, "watts": 90.0}],
                 "errors": 0, "stopped_by": "heat", "blind": False, "loaded": True}
        calda["verdict"] = stress.verdict(calda)
        partita = {"active": False, "program": "gioco.exe", "seconds": 60, "started": 0, "error": "", "installed": True, "programs": ["gioco.exe"], "admin": True,
                   "result": {"fps": 61.0, "low1": 58.0, "worst_ms": 22.0, "usual_ms": 16.4, "stutter_count": 0, "stutters": [], "seconds": 60, "limit": "gpu", "line": [16, 17, 16],
                              "causes": [{"tone": "info", "title": "The graphics card sets the speed", "text": "Lower the resolution, the shadows or the effects to get more frames."}]}}
        disco = [{"letter": x, "fs": "NTFS", "free": 200 << 30, "total": 900 << 30, "ok": True} for x in "CD"]
        finti = [(speed, "measure", misura), (self.agent, "capture_view", lambda: partita),
                 (speed, "busy", lambda *a: 5), (filesearch.FileSearch, "search", lambda *a: {"query": "bilancio", "source": "disk", "files": 900000, "more": False, "why": "", "ms": 12, "results": [
                     {"path": file, "name": "bilancio.xlsx", "folder": "C:\\Users\\x", "size": 20480, "modified": "2026-12-20T10:00:00", "dir": False}]}),
                 (locks, "who", lambda p: {"path": p, "folder": False, "files": 1, "partial": False, "running": [], "programs": [
                     {"pid": 4242, "name": "Microsoft Excel", "exe": "EXCEL.EXE", "path": "", "kind": "", "service": "", "own": False, "critical": False}]}),
                 (shadows, "versions", lambda p: {"path": p, "folder": False, "exists": True, "copies": 2, "missing": [], "versions": [
                     {"copy": "2026-12-20T03:00:00", "modified": "2026-12-19T18:00:00", "size": 20000, "same": False}, {"copy": "2026-12-24T03:00:00", "modified": "2026-12-20T10:00:00", "size": 20480, "same": True}]}),
                 (mover, "disks", lambda *a: disco), (mover, "candidates", lambda *a: [{"path": "C:\\Games\\Heavy Game", "name": "Heavy Game", "kind": "Games", "bytes": 40 << 30, "files": 900, "problem": "", "partial": False}]),
                 (mover.Mover, "check", lambda *a: {"path": "C:\\Games\\Heavy Game", "disk": "D", "target": "D:\\Games\\Heavy Game", "files": 900, "bytes": 40 << 30, "running": []}),
                 (stress.StressTest, "start", lambda *a: calda), (stress.StressTest, "status", lambda *a: calda), (frames.Capture, "status", lambda *a: partita)]
        for oggetto, nome, finto in finti:
            p = mock.patch.object(oggetto, nome, finto)
            p.start()
            self.addCleanup(p.stop)
        misura(self.agent.data_dir)
        risultato = subprocess.run(["node", str(SPEED_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token, json.dumps({"day": ieri.strftime("%Y-%m-%d"), "file": file})],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the speed check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def test_network(self):
        """2.21: the new tabs of Network with a house of test data, in Italian, also at the width of a phone."""
        from wmm.agent import doh, lanspeed, netblock, netpath, traffic, wake, wifiqr
        self.agent.preview = True
        gioco, bloccato = "C:\\Games\\gioco.exe", "C:\\Tools\\spia.exe"
        programmi = [{"id": "a", "name": "Gioco Pesante", "exe": "gioco.exe", "path": gioco, "kind": "program", "exists": True, "down": 40 << 30, "up": 1 << 30},
                     {"id": "b", "name": "Spia", "exe": "spia.exe", "path": bloccato, "kind": "program", "exists": True, "down": 1 << 30, "up": 1 << 20},
                     {"id": "system", "name": "Windows", "exe": "", "path": "", "kind": "system", "down": 1 << 30, "up": 0}]
        passi = [{"n": n + 1, "ip": ip, "name": "", "best": ms, "worst": ms, "lost": 0 if ip else 4, "arrived": ip == "8.8.8.8"}
                 for n, (ip, ms) in enumerate([("192.168.1.1", 1), ("100.64.0.1", 80), ("", None), ("8.8.8.8", 90)])]
        cavo, aria = {"kind": "cable", "mbps": 1000}, {"kind": "wifi", "mbps": 433}
        misura = {"name": "STUDIO", "ip": "192.168.1.20", "ms": 2.4, "worst": 9.0, "down": 140.0, "up": 120.5, "here": cavo, "there": aria, "verdict": lanspeed.judge(140.0, 120.5, cavo, aria)}
        finti = [(test_api.inventory, "collect_network", lambda *a, **k: {"adapters": [], "targets": [], "errors": []}),
                 (traffic.Usage, "get", lambda s, giorni, fresco=False: {"days": giorni, "programs": programmi, "network": "Casa", "down": 42 << 30, "up": 1 << 30, "error": "", "reading": False, "at": 1}),
                 (traffic.Now, "read", lambda s: {"admin": True, "ready": True, "down": 5_000_000, "up": 1000, "programs": [{"name": "Gioco Pesante", "path": gioco, "down": 5_000_000, "up": 1000, "connections": 4}]}),
                 (netblock, "blocked", lambda: [{"path": bloccato, "name": "spia.exe", "on": True, "exists": True}]), (netblock, "firewall_off", lambda: ["Public"]), (netblock, "check", lambda p: p),
                 (netpath, "trace", lambda host: dict(netpath.judge([dict(p) for p in passi], True), host=host, ip="8.8.8.8", steps=[dict(p, zone=z, delay=d) for p, z, d in zip(
                     passi, ("home", "provider", "internet", "internet"), (1, 80, 90, 90))], arrived=True)),
                 (doh, "state", lambda: {"supported": True, "company": False, "adapters": [{"guid": "x", "name": "Wi-Fi", "encrypted": False, "v4": doh._describe({"servers": [], "doh": {}}, False),
                                                                                       "v6": doh._describe({"servers": [], "doh": {}}, True)}],
                                         "services": [{"id": k, "name": v["name"], "about": v["about"], "servers": v["v4"]} for k, v in doh.SERVERS.items()]}),
                 (lanspeed.Waiting, "status", lambda s: {"active": True, "code": "48219930", "port": 8792, "tests": 1, "left": 540}), (lanspeed.Measuring, "start", lambda s, *a: {"active": True}),
                 (lanspeed.Measuring, "status", lambda s: {"active": False, "result": misura}), (wake, "own_addresses", lambda: ["192.168.1.10"]),
                 (wake.Waker, "start", lambda s, *a: {"active": True}), (wake.Waker, "status", lambda s: {"active": False, "mac": "1C-69-7A-12-34-56", "ip": "192.168.1.20", "name": "STUDIO", "answered": True, "seconds": 31}),
                 (wake, "this_pc", lambda: {"fast": True, "adapters": [{"name": "Ethernet", "description": "Intel I225", "mac": "1C-69-7A-12-34-57", "possible": True, "unknown": False, "ready": False}]}),
                 (type(self.agent), "wake_view", lambda s: {"devices": [{"name": "STUDIO", "ip": "192.168.1.20", "mac": "1C:69:7A:12:34:56", "type": "Windows PC", "off": True}], "scanned": None,
                                                            "state": s.waker.status(), "addresses": ["192.168.1.10"]}),
                 (wifiqr, "saved", lambda: [{"profile": "Casa", "ssid": "Casa", "security": "WPA2", "hidden": False, "shareable": True, "current": True}]),
                 (wifiqr, "card", lambda p: {"ssid": "Casa", "security": "WPA2", "password": "pa:ss1234", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><path d="M0 0h9v9H0z"/></svg>'})]
        for oggetto, nome, finto in finti:
            p = mock.patch.object(oggetto, nome, finto)
            p.start()
            self.addCleanup(p.stop)
        self.agent.admin = True  # nothing changes: preview mode
        risultato = subprocess.run(["node", str(NETWORK_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                                   env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the network check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def test_support(self):
        """2.23: printers, tests of the devices (a pretend microphone and webcam), time of use, rescue drive; in Italian, also at
        the width of a phone. The spooler, the readings of Windows and the USB drive are given here."""
        from tests.test_v223 import FakeSpooler, document
        from wmm.agent import printers, rescue, usage
        from wmm.server import routes223
        s = FakeSpooler({"name": "HP Ufficio", "status": 0x8, "jobs": 2}, {"name": "\\\\srv\\Alfa", "attributes": 0x10}, {"name": "Microsoft Print to PDF", "port": "PORTPROMPT:"})
        s.code["HP Ufficio"] = [document(4, 0x2), document(5, 0, document="Lettera.docx")]

        def svuota(nome, comando):
            if comando == 3:
                s.p[0].update(jobs=0, status=0)
        s.command = svuota
        s.job = lambda nome, numero, comando: s.code[nome].pop(0)
        oggi = time.strftime("%Y-%m-%d")
        chiavetta = {"letter": "U", "label": "RECOVERY", "bytes": 32 << 30, "free": 20 << 30, "starts": True, "setup": False, "tools": False}

        def scrivi(*a):
            time.sleep(1)
            chiavetta["tools"] = True
            return {"drivers": 3, "errors": [], "path": "U:\\WMM-Rescue"}
        storia = {"days": [{"day": oggi, "seconds": 5400, "spans": [[480, 570]], "people": {"marta": 5000, "ugo": 100}}, {"day": "2026-12-25", "seconds": 0, "spans": [], "people": {}}],
                  "programs": [{"name": "Editor di prova", "seconds": 7200, "last": oggi}], "error": ""}
        finti = [(printers, "Spooler", lambda: s), (usage, "history", lambda: storia), (usage.Meter, "start", lambda m: None), (rescue, "environment", lambda: False), (rescue, "drives", lambda: [dict(chiavetta)]),
                 (rescue, "add_tools", scrivi), (rescue, "wizard", lambda: {})]
        for oggetto, nome, finto in finti:
            p = mock.patch.object(oggetto, nome, finto)
            p.start()
            self.addCleanup(p.stop)
        predefinita = mock.patch.dict(routes223.PRINTER_ACTIONS, {"default": ("printers.default", "Default printer: {}", "safe", lambda n: s.set_default(n) or {})})  # not the registry of this PC
        predefinita.start()
        self.addCleanup(predefinita.stop)

        def componenti(fresh=False):
            time.sleep(1.5)  # as on a real PC, the list of the components arrives after the page
            return dict({k: [] for k in ("cpu", "memory", "gpu", "disks", "network", "monitors", "audio", "devices")}, system={}, memory_slots={}, seconds=1.5, read_at=oggi)
        self.agent.hardware.inventory = componenti
        misura = self.agent.meter
        misura._waiting = {(oggi, "marta", ""): 5400, (oggi, "marta", "Editor di prova"): 3600, (oggi, "ugo", ""): 600}
        misura.flush()
        risultato = subprocess.run(["node", str(SUPPORT_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                                   env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the support check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def test_privacy_and_programs(self):
        """2.22: the new tabs of Security, Applications and Updates, in Italian, also at the width of a phone. The changes are
        made for the page, but what would touch this PC (uninstallers, winget, policies, DISM, pnputil) is given here."""
        from wmm.agent import apps, consent, driverstore, pcmove, pwned, quarantine, suspicious, winupdates
        oggi = "2026-12-26T09:30:00"
        zoom = {"capability": "webcam", "app": "C:\\Zoom\\Zoom.exe", "name": "Zoom", "desktop": True, "system": False, "last": oggi, "until": None, "times": 1, "seconds": 4000, "now": True, "refused": 0, "recent": []}
        usi = [zoom, dict(zoom, capability="microphone", now=False, until=oggi, times=7), dict(zoom, capability="location", app="Meteo_8wekyb3d8bbwe", name="Meteo", desktop=False, now=False, last="", times=0, seconds=0, refused=2)]
        permessi = {"permissions": [{"id": k, "name": v[0], "policy": bool(v[1])} for k, v in consent.PERMISSIONS.items()], "desktop": {"webcam": 1},
                    "apps": [{"id": "Meteo_8wekyb3d8bbwe", "name": "Meteo", "allowed": 2, "can": {"location": "allow", "webcam": "blocked", "microphone": "forced", "broadFileSystemAccess": "allow", "contacts": "deny", "email": "ask"}}]}
        spia = {"path": "C:\\Temp\\spia.exe", "name": "spia.exe", "sha256": "ab", "level": "high", "reasons": ["Unsigned"], "reasons_it": ["Senza firma"], "sources": [{"source": "running"}], "signer": "", "company": ""}
        ultimo = {"checked": oggi, "items": 1, "files": 1, "rows": [spia], "counts": {"high": 1, "medium": 0, "low": 0}, "virustotal": False}
        chiusi = []

        def programma(c, nome, **altro):
            return dict({"id": c * 16, "name": nome, "publisher": "Foo", "version": "1.0", "installed": "2026-01-01", "size_mb": 10.0, "key": "k", "scope": "machine", "uninstall": "x.exe", "quiet": True, "folder": "", "broken": False, "url": "",
                         "category": "app", "startup": False, "last_used": None, "issues": [], "status": "ok", "usage": "unknown", "days_unused": None, "removable": True}, **altro)
        programmi = [programma("a", "Alfa"), programma("b", "Beta", quiet=False), programma("c", "Gamma Runtime", category="runtime"), programma("d", "Delta", uninstall="", removable=False), programma("e", "Mozilla Firefox")]
        elenco = {"apps": programmi, "store": [], "browsers": [], "installers": [], "suggestions": [], "errors": [], "usage_source": "", "winget": True, "scanned": oggi, "rules": dict(apps.RULES_INFO)}
        rete = {"ssid": "Casa", "kind": "wpa2psk", "hidden": False, "key": "segreta99"}
        vecchio = pcmove.clean({"format": "wmm-pc/1", "pc": "VECCHIO", "date": oggi, "programs": ["Git.Git"], "wifi": [rete], "printers": ["\\\\srv\\hp"], "drives": [{"letter": "Z", "path": "\\\\nas\\foto"}], "preferences": {"seconds": 1}})
        copia = {"id": "here/2026", "path": "C:\\Copie\\2026", "date": oggi, "pc": "PC", "bytes": 5 << 20, "drivers": [{"id": "a/a.inf", "name": "a.inf", "maker": "Intel", "kind": "Network", "version": "1.2", "date": "2025-09-14"},
                                                                                                                   {"id": "b/b.inf", "name": "b.inf", "maker": "Realtek", "kind": "Audio", "version": "3", "date": ""}]}

        def piano(esiti):
            def lavora(voce, coda):
                time.sleep(1)
                return esiti.get(voce["name"], ("done", ""))
            return lavora
        finti = [(consent, "view", lambda d: {"rows": usi, "source": "admin", "bytes": 0, "days": 30, "last": oggi}), (consent, "permissions", lambda: permessi), (consent, "block", lambda *a: {}),
                 (pwned, "ending", lambda x: {"1E4C9B93F3F0682250B6CF8331B7EE68FD8": 9545824} if x == "5BAA6" else {}),
                 (suspicious, "last", lambda d: ultimo), (quarantine, "check", lambda p: p), (quarantine, "isolate", lambda *a: chiusi.append({"id": "0" * 12, "name": "spia.exe", "path": spia["path"], "date": oggi, "bytes": 9, "why": ""}) or {}),
                 (quarantine, "entries", lambda d: list(chiusi)), (quarantine, "restore", lambda d, i: chiusi.clear() or {}),
                 (apps, "scan", lambda *a, **k: elenco), (apps, "read_installed", lambda: programmi), (apps, "recycle", lambda p: None),
                 (apps, "leftovers", lambda a, altri: [{"id": a["id"][:12], "kind": "folder", "path": "C:\\ProgramData\\" + a["name"], "size_mb": 3.0}, {"id": "f" * 12, "kind": "folder", "path": "C:\\Users\\io\\AppData\\Roaming\\" + a["name"], "size_mb": 1.0}]),
                 (pcmove, "collect", lambda parti, console: (dict(vecchio), ["printers: no spooler"])), (pcmove, "apply", lambda d: {"done": 4, "errors": []}),
                 (winupdates, "installed", lambda admin: [{"kb": "KB5143899", "title": "2026-12 Update", "kind": "Update", "date": "2026-12-16", "package": "Package_for_RollupFix~31bf3856ad364e35~amd64~~26100.4061.1.9"},
                                                          {"kb": "KB5054156", "title": "", "kind": "Update", "date": "", "package": ""}]),
                 (winupdates, "remove", lambda p: time.sleep(1) or {"restart": True}), (winupdates, "pause", lambda g: {"until": oggi}),
                 (driverstore, "places", lambda d: [{"id": "here", "path": "x", "free": 9 << 30}, {"id": "U", "path": "U:\\x", "free": 9 << 30}]), (driverstore, "backups", lambda d: [copia]),
                 (driverstore, "export", lambda d, p: time.sleep(1) or {"drivers": 2, "path": "U:\\x"}), (driverstore, "restore", lambda d, i, s: {"done": len(s), "errors": [], "restart": False})]
        for oggetto, nome, finto in finti:
            p = mock.patch.object(oggetto, nome, finto)
            p.start()
            self.addCleanup(p.stop)
        self.agent.removals._work = piano({"Beta": ("kept", "Its uninstaller closed without removing it.")})
        self.agent.installs._work = piano({"GIMP": ("failed", "winget ended with code 5")})
        risultato = subprocess.run(["node", str(PRIVACY_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                                   env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the privacy check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def test_agents(self):
        """2.27, 2.28, 2.30: the agents on a pretend PC with something to do, while its owner is using it: they look, talk, search and think
        with a model, write what they did and download another model. What runs only pretends; the models, Ollama and the two sites are not real."""
        from tests import test_v228, test_v230
        from wmm.agent.agents import models, observe, pool, research
        from wmm.server import routes227
        fornitori = models.PROVIDERS
        modello = test_v228.fake_server(self)
        modello.answers = ['{"move":"answer","text":"ok"}', '{"move":"look"}', '{"move":"answer","text":"Hai 300 GB liberi su **C:**.\\n- Foto <img src=x onerror=\\"window.hacked=1\\">\\n- Giochi"}']
        siti = test_v228.Research("test_two_sites_and_only_those")
        siti.asked = []
        test_v230.fake_ollama(self, here=["granite4.2:3b"])
        self.agent.preview = self.agent.jobs.preview = True
        chiudi, valore = self.agent.store.close_run, {"root": "HKCU", "key": r"Software\WMM-test", "name": "Prova", "existed": True, "type": 4, "value": 1, "after_existed": True, "after_type": 4, "after_value": 0}

        def scrivi(numero, stato, nota, liberati, log, verifica=None, cambi=None):
            """What pretends changes nothing: here it looks like it did, so that the register has something to tell."""
            chiudi(numero, "ok", nota, liberati, log, {"label": "Internet connection and name resolution", "before": "no", "after": "Internet, DNS ok", "verdict": "fixed"}, [valore])
        p = mock.patch.object(self.agent.store, "close_run", scrivi)
        p.start()
        self.addCleanup(p.stop)
        gb = 1024 ** 3
        dati = {"collect_storage": {"categories": [{"id": "browser_cache", "bytes": gb}], "volumes": [{"letter": "C", "free_gb": 300, "total_gb": 500}], "disks": [{"media": "SSD"}], "windows_old_bytes": 0,
                                    "storage_sense": True, "errors": []},
                "collect_network": {"adapters": [{"name": "Ethernet", "status": "Up"}], "targets": [], "dns_ok": True, "errors": []},
                "collect_security": {"defender": {"antivirus": True, "realtime": True, "mode": "Normal", "signature_age_days": 9, "quick_scan_age_days": 30, "full_scan_age_days": 10}, "firewall": [], "uac": {"enabled": True},
                                     "restore_points": [{"created": "2026-01-02T10:00:00"}], "errors": []}}
        libere = {c: False for c in observe.conditions()}
        letture = {"storage": {"delivery_mb": 1500, "windows_logs_mb": 5, "ie_cache_mb": 3}, "security": {"remote_help_on": True, "no_password_first": False}}
        finti = [(test_api.inventory, k, mock.Mock(side_effect=lambda *a, v=v: json.loads(json.dumps(v)))) for k, v in dati.items()]
        finti += [(observe, "measure", lambda area: letture.get(area, {})), (research, "OPEN", siti.open),
                  (models, "PROVIDERS", {**{k: p for k, p in models.PROVIDERS.items() if k == "ollama"}, **{k: p for k, p in fornitori.items() if not p.local}}), (pool, "memory_gb", lambda: 16), (observe, "read_checks", lambda ids, *a: {}), (observe, "as_system", lambda: False), (observe, "conditions", lambda: dict(libere, in_use=True)),
                  (routes227, "conditions", lambda: dict(libere, in_use=True))]
        for oggetto, nome, finto in finti:
            p = mock.patch.object(oggetto, nome, finto)
            p.start()
            self.addCleanup(p.stop)
        risultato = subprocess.run(["node", str(AGENTS_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token] + [x for x in [os.environ.get("WMM_PICTURES")] if x], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=300, env=dict(os.environ, NODE_PATH=MODULES, MODEL_URL=f"http://127.0.0.1:{modello.server_port}/v1"))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the check of the agents: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        self.assertEqual(esito.get("failures"), [], json.dumps(esito.get("failures"), indent=1, ensure_ascii=False))
        self.assertEqual(left_in_english(esito["misses"]), [])
        self.assertEqual([m for m in esito["misses"] if re.search(r"\b(the|of|is|was|with|from|and)\b", m) and from_the_app(m)], [])

    def navigation(self, parte):
        self.agent.preview = True
        self.programs()
        r = subprocess.run(["node", str(NAVIGATION_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token, parte], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300, env=dict(os.environ, NODE_PATH=MODULES))
        self.assertEqual(r.returncode, 0, r.stdout[-500:] + r.stderr[-3000:])

    def test_navigation_index(self):
        """2.24: the tabs and the options of Settings that the search lists are the ones of the pages."""
        self.navigation("index")

    def test_navigation_search(self):
        """2.24: the shorter menu and the search of everything, in Italian."""
        self.navigation("find")

    def test_navigation_beside(self):
        """2.24: two pages side by side."""
        self.navigation("beside")

    def test_navigation_running(self):
        """2.24: what is running on every page, and pages that come at once."""
        self.navigation("running")

    def everyone(self, parte, base=None, chiave=None):
        r = subprocess.run(["node", str(EVERYONE_SCRIPT), base or f"http://127.0.0.1:{self.port}", chiave or self.agent.token, parte], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=400, env=dict(os.environ, NODE_PATH=MODULES))
        self.assertEqual(r.returncode, 0, r.stdout[-300:] + r.stderr[-5000:])

    def test_everyone_pages(self):
        """2.25: every page and tab with a name for each control, readable colors in both themes, whole on a tablet and a phone."""
        self.agent.preview = True
        self.programs()
        self.everyone("pages")

    def test_everyone_words(self):
        """2.25: simple names for the tools, the technical one on request, in both languages."""
        self.agent.preview = True
        self.everyone("words")

    def test_everyone_cards(self):
        """2.25: cards moved and resized with the mouse and the keyboard."""
        self.agent.preview = True
        self.programs()
        self.everyone("cards")

    def test_everyone_arrange(self):
        """2.25.1: a card moved on every page and tab, with the effects on: nothing breaks and the log of the page stays empty."""
        self.agent.preview = True
        self.programs()
        self.everyone("arrange")

    def test_everyone_narrow(self):
        """2.25.1: the same in a window where the columns fold."""
        self.agent.preview = True
        self.programs()
        self.everyone("narrow")

    def test_everyone_keys(self):
        """2.25: dialogs, tabs and menu with the keyboard only."""
        self.agent.preview = True
        self.programs()
        self.everyone("keys")

    def test_everyone_phone(self):
        """2.25: the console from a phone and from a tablet, in Italian."""
        from tests.test_v225 import phone_console
        server, codice, corse = phone_console(self)
        self.everyone("phone", f"http://127.0.0.1:{server.server_address[1]}", codice)
        self.assertEqual(corse, [(["network.flush_dns"], "ticket 12")])

    def language(self, parte):
        appsettings.save(self.agent.data_dir, {"console_lang": ""})
        r = subprocess.run(["node", str(LANGUAGE_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token, parte], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300, env=dict(os.environ, NODE_PATH=MODULES))
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-3000:])

    def test_language_first_start(self):
        """2.26: the language is asked once, before anything else, and holds for every browser."""
        self.agent.preview = True
        self.programs()
        self.language("first")

    def test_language_before_the_sign_in(self):
        self.agent.accounts.setup("admin", "Adm1n!Lingua2026")
        self.language("signin")

    def test_italian_is_complete(self):
        """2.11: every page and tab in Italian; English sentences on screen must be in the baseline (which only shrinks)."""
        self.agent.preview = True
        rete = {"adapters": [], "targets": [], "errors": []}
        with mock.patch.object(test_api.inventory, "collect_network", return_value=rete):
            risultato = subprocess.run(["node", str(I18N_SCRIPT), f"http://127.0.0.1:{self.port}", self.agent.token], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=900, env=dict(os.environ, NODE_PATH=MODULES))
        try:
            esito = json.loads(risultato.stdout or "{}")
        except ValueError:
            self.fail(f"no result from the Italian check: {risultato.stdout[-500:]} {risultato.stderr[-500:]}")
        if os.environ.get("WMM_I18N_REPORT"):
            Path(os.environ["WMM_I18N_REPORT"]).write_text(json.dumps(esito, indent=1, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(esito.get("problems"), [])
        noti = set(json.loads(I18N_BASELINE.read_text(encoding="utf-8"))) if I18N_BASELINE.exists() else set()
        nuovi = [s for s in esito.get("untranslated", []) if s not in noti and from_the_app(s)]
        self.assertEqual(nuovi, [], "English text without Italian: add it to wmm/web/js/i18n_pages.js")
        self.assertEqual(left_in_english(esito.get("misses", [])), [], "short English texts without Italian: add them to wmm/web/js/i18n_pages.js")


if __name__ == "__main__":
    unittest.main()
