"""Tests for 2.21, the network: traffic, blocked programs, the path of the connection, encrypted DNS, the speed between two
PCs, Wake on LAN and the Wi-Fi card. Nothing leaves this PC: servers, rules and adapters are given by the tests, except for
two checks that only an administrator can make (the CI): a real rule for a program made here, the DNS of the loopback."""
import ctypes
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from uuid import UUID

from tests import test_api
from wmm.agent import doh, lanspeed, netblock, netpath, traffic, undo, wake, wifiqr
from wmm.agent.core import is_admin
from wmm.server import api


def wait_for(domanda, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        if domanda():
            return True
        time.sleep(0.02)
    return False


class TrafficTests(unittest.TestCase):
    def test_versions_of_a_program_are_one_row(self):
        unita = {"\\device\\harddiskvolume3": "Q:"}
        voci = [["\\Device\\HarddiskVolume3\\Discord\\app-1.0.9001\\Discord.exe", "", 100, 10], ["\\Device\\HarddiskVolume3\\Discord\\app-1.0.9002\\Discord.exe", "", 200, 20],
                ["Microsoft.GamingApp_8wekyb3d8bbwe!App", "", 50, 0], ["Claude_pzs8sxrjxfjjc", "Claude", 70, 1], ["System", "", 5, 5], ["{unknown}", "", 1, 0], ["\\Device\\HarddiskVolume3\\zero.exe", "", 0, 0]]
        righe = traffic.group(voci, unita, lambda p: "", lambda f: {x: "Xbox" for x in f})
        self.assertEqual([(r["name"], r["down"], r["up"], r["kind"]) for r in righe], [("Discord", 300, 30, "program"), ("Claude", 70, 1, "store"), ("Xbox", 50, 0, "store"), ("Windows", 6, 5, "system")])
        self.assertFalse(righe[0]["exists"])

    def test_programs_of_windows_and_their_names(self):
        percorso = os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe")
        lettera, resto = percorso[:2], percorso[2:]
        r = traffic.group([["\\Device\\HarddiskVolume1" + resto, "", 9, 9]], {"\\device\\harddiskvolume1": lettera})[0]
        self.assertEqual((r["kind"], r["exists"], os.path.normcase(r["path"])), ("system", True, os.path.normcase(percorso)))
        self.assertTrue(r["name"])
        self.assertIn(os.environ["SystemDrive"].upper(), traffic.drives().values())

    def test_read_once_in_the_background(self):
        ora, letture, via = [1000.0], [], threading.Event()

        def leggi(giorni):
            letture.append(giorni)
            via.wait(5)
            if giorni == 7:
                raise traffic.TrafficError("no")
            return {"network": "Casa", "programs": [["Claude_pzs8sxrjxfjjc", "Claude", 7, 3]]}
        u = traffic.Usage(leggi, lambda: ora[0])
        self.assertTrue(u.get(30)["reading"])
        self.assertTrue(u.get(30)["reading"])
        via.set()
        self.assertTrue(wait_for(lambda: not u.get(30)["reading"]))
        d = u.get(30)
        self.assertEqual((d["network"], d["down"], d["up"], letture), ("Casa", 7, 3, [30]))
        ora[0] += traffic.FRESH + 1
        self.assertTrue(u.get(30)["reading"])  # old: read again, meanwhile the figures of before
        self.assertEqual(u.get(30)["down"], 7)
        self.assertTrue(wait_for(lambda: u._reading is None))
        u.get(7)
        self.assertTrue(wait_for(lambda: u.get(7)["error"] == "no"))
        with self.assertRaises(traffic.TrafficError):
            u.get(365)

    def test_speed_between_two_requests(self):
        ora, conti = [10.0], {b"a": (1000, 0), b"b": (0, 0), b"l": (9, 9)}
        righe = [{"v6": False, "row": b"a", "pid": 1, "remote": "9.9.9.9"}, {"v6": False, "row": b"b", "pid": 2, "remote": "1.1.1.1"}, {"v6": False, "row": b"l", "pid": 3, "remote": "127.0.0.1"}]
        n = traffic.Now(True, lambda: righe, lambda v, nuova: conti[v["row"]], lambda pid: {"name": f"p{pid}", "path": f"C:\\p{pid}.exe"}, lambda: ora[0])
        self.assertFalse(n.read()["ready"])
        ora[0] += 2
        conti[b"a"], conti[b"b"] = (21000, 0), (0, 4000)
        d = n.read()
        self.assertEqual([(p["name"], p["down"], p["up"]) for p in d["programs"]], [("p1", 10000, 0), ("p2", 0, 2000)])  # never what stays inside the PC
        ora[0] += 60
        conti[b"a"] = (99999, 0)
        self.assertEqual(n.read()["down"], 0)
        senza = traffic.Now(False, lambda: righe, lambda *a: self.fail("counters need an administrator"), lambda pid: {"name": "x"}, lambda: ora[0]).read()
        self.assertEqual((senza["programs"][0]["connections"], senza["admin"]), (2, False))

    def test_connections_of_this_pc(self):
        with socket.socket() as s, socket.socket() as c:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            c.connect(s.getsockname())
            self.assertIn(("127.0.0.1", os.getpid()), [(v["remote"], v["pid"]) for v in traffic.connections()])


class BlockTests(unittest.TestCase):
    """The rules live in a list, as the registry keeps them."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="wmm-test-")
        self.addCleanup(tmp.cleanup)
        self.exe = str(Path(os.path.realpath(tmp.name)) / "gioco.exe")
        Path(self.exe).write_bytes(b"MZ")
        self.rules = ["v2.32|Action=Block|Active=TRUE|Dir=Out|App=C:\\altro.exe|Name=Something else|", "v2.32|Action=Allow|Active=TRUE|Dir=In|App=C:\\x.exe|Name=WMM block - x|"]
        for nome, finto in (("NETSH", self.netsh), ("STORED", lambda: self.rules)):
            p = mock.patch.object(netblock, nome, finto)
            p.start()
            self.addCleanup(p.stop)

    def netsh(self, a):
        d = dict(x.split("=", 1) for x in a[2:])
        if a[0] == "delete":
            self.rules = [r for r in self.rules if f"|Name={d['name']}|" not in r]
        else:
            self.rules.append(f"v2.32|Action=Block|Active=TRUE|Dir={d['dir'].capitalize()}|App={d['program']}|Name={d['name']}|")

    def test_block_allow_and_undo(self):
        self.assertEqual(netblock.blocked(), [])
        diario = undo.begin()
        try:
            self.assertTrue(netblock.block(self.exe)["blocked"])
            netblock.block(self.exe)  # twice is the same
        finally:
            undo.end()
        self.assertEqual(netblock.blocked(), [{"path": self.exe, "name": "gioco.exe", "on": True, "exists": True}])
        self.assertEqual(len(self.rules), 4)
        voci = undo.finished(diario)
        self.assertEqual(len(voci), 1)
        self.assertIn("gioco.exe", undo.describe(voci[0]))
        self.assertEqual(undo.restore(voci), (1, []))
        self.assertEqual(netblock.blocked(), [])
        self.assertEqual(len(self.rules), 2)  # the rules of others are not touched
        netblock.block(self.exe)
        diario = undo.begin()
        try:
            netblock.allow(self.exe.upper())
        finally:
            undo.end()
        self.assertEqual(netblock.blocked(), [])
        undo.restore(undo.finished(diario))
        self.assertEqual(len(netblock.blocked()), 1)
        os.remove(self.exe)
        self.assertFalse(netblock.blocked()[0]["exists"])
        netblock.allow(self.exe)  # also when the program is gone
        self.assertEqual(undo.restore(undo.finished(diario))[0], 0)
        with self.assertRaises(netblock.BlockError):
            netblock.allow("C:\\altro.exe")

    def test_refused(self):
        for p in (os.path.join(os.environ["SystemRoot"], "System32", "svchost.exe"), sys.executable, self.exe + "x", self.exe[:-4], "", None, "gioco.exe", "C:\\a|b.exe", "\\\\server\\x.exe",
                  os.path.join(os.path.dirname(self.exe), "..", "x.exe"), "%SystemRoot%\\explorer.exe"):
            with self.assertRaises(netblock.BlockError, msg=str(p)):
                netblock.block(p)
        self.assertEqual(len(self.rules), 2)

    def test_not_kept_by_windows(self):
        with mock.patch.object(netblock, "NETSH", lambda a: None), self.assertRaises(OSError):
            netblock.block(self.exe)


class PathTests(unittest.TestCase):
    def steps(self, *righe):
        return [{"n": n + 1, "ip": ip, "name": "", "best": ms, "worst": ms, "lost": persi, "arrived": False} for n, (ip, ms, persi) in enumerate(righe)]

    def test_who_is_late(self):
        casi = [([("192.168.1.1", 1, 0), ("172.25.0.1", 4, 0), ("8.8.8.8", 9, 0)], "ok", "A good connection: 9 ms.", None),
                ([("192.168.1.1", 90, 0), ("172.25.0.1", 92, 0), ("8.8.8.8", 99, 0)], "warning", "The delay starts at home: 90 ms", 1),
                ([("192.168.1.1", 1, 0), ("100.64.0.1", 80, 0), ("8.8.8.8", 90, 0)], "warning", "The delay starts at your provider: 79 ms", 2),
                ([("192.168.1.1", 1, 0), ("172.25.0.1", 4, 0), ("80.1.1.1", 6, 0), ("80.1.1.2", 7, 0), ("4.4.4.4", 180, 0), ("8.8.8.8", 181, 0)], "warning", "The delay is far from you (173 ms at step 5)", 5),
                ([("192.168.1.1", 2, 3), ("172.25.0.1", 4, 3), ("8.8.8.8", 9, 3)], "error", "Packets are lost in your home network", 1),
                ([("192.168.1.1", 300, 0), ("172.25.0.1", 4, 0), ("8.8.8.8", 9, 0)], "ok", "A good connection", None)]  # a router slow to answer, not to pass
        for righe, tono, testo, passo in casi:
            d = netpath.judge(self.steps(*righe), True)
            self.assertEqual((d["tone"], d["step"]), (tono, passo), righe)
            self.assertTrue(d["text"].startswith(testo), d["text"])
        passi = self.steps(("192.168.1.1", 1, 0), ("192.168.0.1", 1, 0), ("172.25.0.1", 4, 0), ("", None, 4), ("80.1.1.1", 9, 0))
        self.assertIn("does not answer", netpath.judge(passi, False)["text"])
        self.assertEqual([p["zone"] for p in passi], ["home", "home", "provider", "internet", "internet"])
        self.assertIn("not even your router", netpath.judge([], False)["text"])

    def test_trace(self):
        strada = {1: ("192.168.1.1", 1, False), 2: ("172.25.0.1", 3, False), 4: ("93.184.215.14", 8, True)}
        chiesti = []

        def chiedi(ip, passi):
            chiesti.append(passi)
            return strada.get(passi) or (("93.184.215.14", 8, True) if passi > 4 else None)
        with mock.patch.object(netpath, "resolve", return_value=("example.com", "93.184.215.14")):
            d = netpath.trace("example.com", chiedi, lambda ip: "modem.casa" if ip.startswith("192") else ip)
        self.assertEqual([(p["ip"], p["name"]) for p in d["steps"]], [("192.168.1.1", "modem.casa"), ("172.25.0.1", ""), ("", ""), ("93.184.215.14", "")])
        self.assertTrue(d["arrived"])
        self.assertEqual(len(chiesti), netpath.STEPS + (netpath.ASKS - 1) * 4)  # after the first time no step past the site

    def test_names(self):
        self.assertEqual(netpath.resolve("http://127.0.0.1:80/x"), ("127.0.0.1", "127.0.0.1"))
        for cattivo in ("", "a b", "-x", "x;calc", "a" * 300):
            with self.assertRaises(netpath.PathError):
                netpath.resolve(cattivo)

    def test_this_pc_answers(self):
        self.assertEqual((netpath.ask("127.0.0.1", 30) or ("", 0, False))[2], True)


class DnsTests(unittest.TestCase):
    GUID = "aaaaaaaa-0000-0000-0000-000000000001"

    def setUp(self):
        self.now = {False: {"servers": ["192.168.1.9"], "doh": {}}, True: {"servers": [], "doh": {}}}
        self.names = True
        for nome, finto in (("READ", lambda g, v6: self.now[v6]), ("WRITE", self.write), ("ADAPTERS", lambda: [{"guid": self.GUID, "name": "Wi-Fi"}]), ("NAMES", lambda: self.names), ("ASK", lambda s, ip: True),
                            ("supported", lambda: True)):
            p = mock.patch.object(doh, nome, finto)
            p.start()
            self.addCleanup(p.stop)

    def write(self, guid, v6, voce):
        self.now[v6] = {"servers": list(voce["servers"]), "doh": dict(voce["doh"])}

    def test_on_off_and_undo(self):
        prima = dict(self.now)
        diario = undo.begin()
        try:
            doh.turn_on("quad9", True)
        finally:
            undo.end()
        a = doh.state()["adapters"][0]
        self.assertTrue(a["encrypted"])
        self.assertEqual((a["v4"]["service"], a["v4"]["strict"], a["v4"]["servers"]), ("quad9", True, ["9.9.9.9", "149.112.112.112"]))
        self.assertEqual(self.now[True]["servers"][0], "2620:fe::fe")
        voci = undo.finished(diario)
        self.assertEqual(len(voci), 2)
        self.assertEqual(undo.restore(voci), (2, []))
        self.assertEqual(self.now, prima)
        doh.turn_on("cloudflare")
        self.assertFalse(doh.state()["adapters"][0]["v4"]["strict"])
        doh.turn_off()
        self.assertEqual(self.now, {v: {"servers": [], "doh": {}} for v in (False, True)})
        self.assertFalse(doh.state()["adapters"][0]["encrypted"])

    def test_put_back_when_names_stop(self):
        prima, self.names = dict(self.now), False
        with self.assertRaises(doh.DohError):
            doh.turn_on("google")
        self.assertEqual(self.now, prima)

    def test_nothing_changes_when_the_network_refuses(self):
        prima = dict(self.now)

        def rifiuta(server, ip):
            raise OSError("refused")
        with mock.patch.object(doh, "ASK", rifiuta), self.assertRaises(doh.DohError):
            doh.turn_on("google")
        with self.assertRaises(doh.DohError):
            doh.turn_on("evil")
        self.assertEqual(self.now, prima)

    def test_undo_with_a_wrong_adapter(self):
        fatti, errori = undo.restore([{"kind": "dns", "guid": "x", "v6": False, "existed": True, "value": {"servers": [], "doh": {}}}])
        self.assertEqual((fatti, len(errori)), (0, 1))


class LanTests(unittest.TestCase):
    def setUp(self):
        self.rules = []
        p = mock.patch.object(lanspeed, "SECONDS", 0.7)
        p.start()
        self.addCleanup(p.stop)
        self.w = lanspeed.Waiting(lambda porta, nome: self.rules.append((porta, nome)), lambda nome: self.rules.clear(), port=0)
        self.addCleanup(self.w.stop)

    def test_two_pcs(self):
        s = self.w.start()
        self.assertEqual(self.rules, [(s["port"], lanspeed.RULE)])
        with self.assertRaises(lanspeed.LanError):
            lanspeed.measure("127.0.0.1", "00000000" if s["code"] != "00000000" else "11111111", s["port"])
        passi = []
        d = lanspeed.measure("127.0.0.1", s["code"][:4] + " " + s["code"][4:], s["port"], passi.append)
        self.assertEqual(passi, ["ping", "down", "up"])
        self.assertGreater(min(d["down"], d["up"]), 100)
        self.assertEqual(self.w.status()["tests"], 1)
        self.w.stop()
        self.assertEqual(self.rules, [])
        self.assertNotIn("code", self.w.status())
        with self.assertRaises(lanspeed.LanError):
            lanspeed.measure("127.0.0.1", s["code"], s["port"])

    def test_wrong_codes_close_the_port(self):
        s = self.w.start()
        for _ in range(lanspeed.TRIES):
            with self.assertRaises(lanspeed.LanError):
                lanspeed.measure("127.0.0.1", f"{(int(s['code']) + 1) % 10 ** 8:08d}", s["port"])
        self.assertTrue(wait_for(lambda: not self.w.status()["active"]))
        self.assertIn("Too many wrong codes", self.w.status()["why"])
        self.assertEqual(self.rules, [])

    def test_rubbish_does_not_stop_it(self):
        s = self.w.start()
        for dati in (b"GET / HTTP/1.1\r\n\r\n", b"[1]\n", b"\n", b"x" * 3000):
            with socket.create_connection(("127.0.0.1", s["port"]), 3) as c:
                c.sendall(dati)
        self.assertTrue(lanspeed.measure("127.0.0.1", s["code"], s["port"])["name"])

    def test_a_refused_rule_leaves_nothing_open(self):
        def rifiuta(porta, nome):
            raise OSError("no")
        w = lanspeed.Waiting(rifiuta, lambda nome: None, port=0)
        with self.assertRaises(OSError):
            w.start()
        self.assertFalse(w.status()["active"])

    def test_only_at_home(self):
        for ip in ("8.8.8.8", "", "example.com", "169.254.1.1", "0.0.0.0"):
            with self.assertRaises(lanspeed.LanError):
                lanspeed.measure(ip, "12345678")
        with self.assertRaises(lanspeed.LanError):
            lanspeed.measure("192.168.1.2", "123")

    def test_what_holds_it_back(self):
        cavo, lento, aria = {"kind": "cable", "mbps": 1000}, {"kind": "cable", "mbps": 100}, {"kind": "wifi", "mbps": 866}
        for giu, su, qui, la, tono, testo in ((940, 930, cavo, cavo, "ok", "A full gigabit"), (94, 94, cavo, lento, "warning", "The cable of the other PC is working at 100"), (93, 94, cavo, cavo, "warning", "Something on the way"),
                                              (400, 500, aria, cavo, "ok", "Good for Wi-Fi (this PC)"), (100, 90, aria, aria, "warning", "The Wi-Fi of this PC and the other PC"), (900, 20, cavo, aria, "error", "The Wi-Fi of the other PC is weak"),
                                              (400, 400, cavo, cavo, "warning", "Less than a cable"), (2300, 2300, cavo, cavo, "ok", "Faster than a gigabit")):
            d = lanspeed.judge(giu, su, qui, la)
            self.assertEqual(d["tone"], tono)
            self.assertTrue(d["text"].startswith(testo), d["text"])


class WakeTests(unittest.TestCase):
    def test_packet(self):
        mac = wake.check_mac("1c:69:7a:12:34:56")
        self.assertEqual(mac, "1C-69-7A-12-34-56")
        self.assertEqual(wake.packet(mac), b"\xff" * 6 + bytes.fromhex("1c697a123456") * 16)
        for cattivo in ("", None, "1C-69-7A-12-34", "FF-FF-FF-FF-FF-FF", "00-00-00-00-00-00", "1C-69-7A-12-34-56 & calc"):
            with self.assertRaises(wake.WakeError):
                wake.check_mac(cattivo)

    def test_the_packet_leaves(self):
        ricevuti = []
        with mock.patch.object(wake.socket.socket, "sendto", lambda s, dati, a: ricevuti.append((len(dati), a))):
            self.assertEqual(wake.send("1C-69-7A-12-34-56", ["127.0.0.1"]), 1)
            with self.assertRaises(wake.WakeError):
                wake.send("1C-69-7A-12-34-56", [])
        self.assertEqual(ricevuti, [(102, ("255.255.255.255", 9)), (102, ("255.255.255.255", 7))])

    def test_until_it_answers(self):
        inviati, risposte = [], iter([None, None, 3])
        w = wake.Waker(inviati.append, lambda ip: next(risposte), 0.01, 5)
        self.assertTrue(w.start("1C-69-7A-12-34-56", "192.168.1.7", "Studio")["active"])
        self.assertTrue(wait_for(lambda: not w.status()["active"]))
        self.assertTrue(w.status()["answered"])
        self.assertEqual(len(inviati), 3)
        muto = wake.Waker(inviati.append, lambda ip: None, 0.01, 1)  # long enough for the second start to find it at work
        muto.start("1C-69-7A-12-34-56", "192.168.1.7")
        with self.assertRaises(wake.WakeError):
            muto.start("1C-69-7A-12-34-56", "192.168.1.8")
        self.assertTrue(wait_for(lambda: not muto.status()["active"]))
        self.assertFalse(muto.status()["answered"])
        with self.assertRaises(wake.WakeError):
            muto.start("1C-69-7A-12-34-56", "8.8.8.8")
        self.assertFalse(muto.start("1C-69-7A-12-34-56")["active"])

    def test_this_pc(self):
        schede = [{"name": "Ethernet", "description": "Intel", "mac": "1C-69-7A-12-34-56", "magic": "Disabled", "armed": False}, {"name": "Wi-Fi", "description": "AX200", "mac": "", "magic": "", "armed": False}]

        def scrivi(nome, magico, armata):
            schede[0].update(magic=magico, armed=armata)
        with mock.patch.object(wake, "READ", lambda: {"adapters": schede, "fast": True}), mock.patch.object(wake, "WRITE", scrivi):
            d = wake.this_pc()
            self.assertEqual([(a["possible"], a["ready"], a["unknown"]) for a in d["adapters"]], [(True, False, False), (False, False, True)])
            self.assertTrue(d["fast"])
            diario = undo.begin()
            try:
                wake.set_this_pc("Ethernet", True)
            finally:
                undo.end()
            self.assertTrue(wake.this_pc()["adapters"][0]["ready"])
            self.assertEqual(undo.restore(undo.finished(diario)), (1, []))
            self.assertFalse(wake.this_pc()["adapters"][0]["ready"])
            for nome in ("Wi-Fi", "Nothing"):
                with self.assertRaises(wake.WakeError):
                    wake.set_this_pc(nome, True)


XML = """<?xml version="1.0"?><WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1"><name>Casa</name><SSIDConfig><SSID>{ssid}</SSID>{nascosta}</SSIDConfig>
<MSM><security><authEncryption><authentication>{auth}</authentication><encryption>{cifra}</encryption></authEncryption>{chiave}</security></MSM></WLANProfile>"""


class WifiTests(unittest.TestCase):
    def xml(self, ssid="<name>Casa; mia</name>", auth="WPA2PSK", cifra="AES", chiave="<sharedKey><protected>false</protected><keyMaterial>pa:ss\\1234</keyMaterial></sharedKey>", nascosta=""):
        return XML.format(ssid=ssid, auth=auth, cifra=cifra, chiave=chiave, nascosta=nascosta)

    def test_what_the_phone_reads(self):
        self.assertEqual(wifiqr.text(wifiqr.parse(self.xml())), r"WIFI:T:WPA;S:Casa\; mia;P:pa\:ss\\1234;;")
        self.assertEqual(wifiqr.text(wifiqr.parse(self.xml(ssid="<hex>436166C3A8</hex><name>Caf??</name>", auth="open", cifra="none", chiave="", nascosta="<nonBroadcast>true</nonBroadcast>"))), "WIFI:T:nopass;S:Cafè;H:true;;")
        protetta = self.xml(chiave="<sharedKey><protected>true</protected><keyMaterial>0100</keyMaterial></sharedKey>")
        for testo in (protetta, self.xml(auth="WPA2", chiave="")):
            with self.assertRaises(wifiqr.WifiError):
                wifiqr.text(wifiqr.parse(testo))

    def test_card(self):
        d = wifiqr.card("Casa", lambda p: self.xml())
        self.assertEqual((d["ssid"], d["password"]), ("Casa; mia", "pa:ss\\1234"))
        self.assertTrue(d["svg"].startswith("<svg"))
        self.assertNotIn("pa:ss", d["svg"])
        for p in ("", None, "x" * 300):
            with self.assertRaises(wifiqr.WifiError):
                wifiqr.card(p, lambda p: self.xml())


class RoutesTests(unittest.TestCase):
    preview = False
    admin = True
    setUp = test_api.ApiTests.setUp
    tearDown = test_api.ApiTests.tearDown
    request = test_api.ApiTests.request

    def ask(self, metodo, percorso, corpo=None, **k):
        stato, dati, _ = self.request(metodo, "/api/v1" + percorso, corpo, **k)
        return stato, dati

    def last_run(self):
        return self.ask("GET", "/history?limit=3")[1]["runs"][0]

    def test_block_from_the_page_and_undo_from_history(self):
        with tempfile.TemporaryDirectory(prefix="wmm-test-") as d:
            exe, stato = str(Path(os.path.realpath(d)) / "gioco.exe"), {}
            Path(exe).write_bytes(b"MZ")
            with mock.patch.object(netblock, "_write", lambda p, su: stato.update({p: su})), mock.patch.object(netblock, "_read", lambda v: stato.get(v["path"], False)), \
                    mock.patch.dict(undo.OTHER_READERS, firewall=lambda v: stato.get(v["path"], False)):
                self.assertEqual(self.ask("POST", "/network/block", {"path": exe})[0], 400)  # not confirmed
                self.assertEqual(self.ask("POST", "/network/block", {"path": os.path.join(os.environ["SystemRoot"], "explorer.exe"), "confirmed": True})[0], 409)
                codice, r = self.ask("POST", "/network/block", {"path": exe, "confirmed": True})
                self.assertEqual((codice, r["undo_count"], stato[exe]), (200, 1, True))
                self.assertEqual(self.last_run()["action_id"], "network.block")
                self.assertEqual(self.ask("POST", f"/history/runs/{r['run_id']}/undo", {})[0], 200)
                self.assertFalse(stato[exe])

    def test_usage(self):
        self.agent.usage._reader = lambda giorni: {"network": "Casa", "programs": [["Claude_pzs8sxrjxfjjc", "Claude", 7, 3]]}
        self.assertTrue(wait_for(lambda: self.ask("GET", "/network/usage?days=7")[1]["reading"] is False))
        d = self.ask("GET", "/network/usage?days=7")[1]
        self.assertEqual((d["programs"][0]["name"], d["admin"]), ("Claude", True))
        for giorni in ("2", "x"):
            self.assertEqual(self.ask("GET", f"/network/usage?days={giorni}")[0], 400)

    def test_the_code_is_not_written_in_history(self):
        with mock.patch("wmm.server.routes221.fleet.firewall_rule"), mock.patch("wmm.server.routes221._close_rule") as chiudi, mock.patch.object(lanspeed, "PORT", 0):
            self.agent.lan_waiting._port = 0
            self.assertEqual(self.ask("POST", "/network/lan-speed/wait", {})[0], 400)
            codice, r = self.ask("POST", "/network/lan-speed/wait", {"confirmed": True})
            self.assertEqual(codice, 200)
            segreto = self.ask("GET", "/network/lan-speed")[1]["waiting"]["code"]
            self.assertEqual(len(segreto), 8)
            riga = self.last_run()
            self.assertNotIn(segreto, str(self.ask("GET", f"/history/runs/{riga['id']}/log")[1]) + str(riga) + str(r))
            self.assertFalse(self.ask("POST", "/network/lan-speed/stop", {})[1]["active"])
            chiudi.assert_called()
        self.assertEqual(self.ask("POST", "/network/lan-speed", {"address": "8.8.8.8", "code": "12345678"})[0], 202)
        self.assertTrue(wait_for(lambda: self.ask("GET", "/network/lan-speed")[1]["measure"].get("error")))

    def test_only_what_can_be_woken(self):
        righe = [{"ip": "192.168.1.1", "mac": "10:00:00:00:00:01", "type": "Router / gateway", "gateway": True}, {"ip": "192.168.1.2", "mac": "10:00:00:00:00:02", "type": "TV / media"},
                 {"ip": "192.168.1.3", "mac": "12:00:00:00:00:03", "type": "Unknown"}, {"ip": "192.168.1.4", "mac": "10:00:00:00:00:04", "type": "Unknown"}, {"ip": "192.168.1.5", "mac": "10:00:00:00:00:05", "type": "Windows PC", "name": "STUDIO"},
                 {"ip": "192.168.1.6", "mac": "", "type": "Windows PC"}]
        with mock.patch("wmm.server.routes221.netscan.for_data_dir") as rete:
            rete.return_value.last.return_value = {"devices": righe, "scanned": "x"}
            self.assertEqual([x["ip"] for x in self.ask("GET", "/network/wake")[1]["devices"]], ["192.168.1.5", "192.168.1.4"])
        self.assertEqual(self.ask("POST", "/network/wake", {"mac": "x"})[0], 409)

    def test_wifi_password_is_written_in_the_audit_log_without_the_password(self):
        with mock.patch.object(wifiqr, "card", return_value={"ssid": "Casa", "security": "WPA2", "password": "segreta99", "svg": "<svg/>"}):
            self.assertEqual(self.ask("POST", "/network/wifi-card", {"profile": "Casa"})[1]["password"], "segreta99")
        voci = self.agent.accounts.audit_list(action="network.wifi_password")["entries"]
        self.assertEqual((len(voci), voci[0]["target"]), (1, "Casa"))
        self.assertNotIn("segreta99", str(voci))

    def test_dns(self):
        self.assertEqual(self.ask("POST", "/network/dns", {"service": "evil", "confirmed": True})[0], 400)
        with mock.patch.object(doh, "turn_on", side_effect=doh.DohError("no")):
            self.assertEqual(self.ask("POST", "/network/dns", {"service": "google", "confirmed": True})[0], 409)
        self.assertEqual(self.last_run()["status"], "error")


@unittest.skipUnless(is_admin(), "needs an administrator (the CI is one)")
class RealTests(unittest.TestCase):
    def test_a_real_rule(self):
        with tempfile.TemporaryDirectory(prefix="wmm-test-") as d:
            exe = str(Path(os.path.realpath(d)) / "wmm-prova.exe")
            shutil.copyfile(os.path.join(os.environ["SystemRoot"], "System32", "where.exe"), exe)
            diario = undo.begin()
            try:
                self.addCleanup(netblock._write, exe, False)
                netblock.block(exe)
            finally:
                undo.end()
            mia = [b for b in netblock.blocked() if b["path"] == exe]
            self.assertEqual([(b["on"], b["exists"]) for b in mia], [(True, True)])
            self.assertEqual(undo.restore(undo.finished(diario)), (1, []))
            self.assertFalse([b for b in netblock.blocked() if b["path"] == exe])

    @unittest.skipUnless(doh.supported(), "Windows 11 only")
    def test_dns_written_and_read_again(self):
        """On the loopback, that nobody asks for names."""
        ip, luid, guid = ctypes.WinDLL("iphlpapi"), ctypes.c_uint64(), (ctypes.c_ubyte * 16)()
        self.assertEqual(ip.ConvertInterfaceIndexToLuid(1, ctypes.byref(luid)), 0)
        self.assertEqual(ip.ConvertInterfaceLuidToGuid(ctypes.byref(luid), ctypes.byref(guid)), 0)
        g = str(UUID(bytes_le=bytes(guid)))
        prima = doh.read(g, False)
        self.addCleanup(doh.write, g, False, prima)
        s = doh.SERVERS["quad9"]
        voluto = {"servers": s["v4"], "doh": {str(i): [s["template"], doh.ENABLE | doh.FALLBACK] for i in range(2)}}
        doh.write(g, False, voluto)
        self.assertEqual(doh._describe(doh.read(g, False), False), {"servers": s["v4"], "service": "quad9", "encrypted": True, "strict": False})
        doh.write(g, False, prima)
        self.assertEqual(doh.read(g, False), prima)



class RouteTests(unittest.TestCase):
    def test_no_address_answers_for_another(self):
        """A new fixed address must not hide one with a pattern, as /network/wifi hid the Wi-Fi scanner's."""
        rotte = [(m, p.pattern) for m, p, _ in api.ROUTES]
        doppi = [(m, p, q) for i, (m, p) in enumerate(rotte) if not re.search(r"[(\[\\]", p)
                 for j, (n, q) in enumerate(rotte) if i != j and m == n and re.fullmatch(q, p)]
        self.assertEqual([d for d in doppi if not d[1].startswith("/api/v1/roles/")], [])  # those two are listed first on purpose


if __name__ == "__main__":
    unittest.main()
