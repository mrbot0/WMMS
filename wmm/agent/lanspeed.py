"""How fast two PCs of the house exchange data (2.21): one waits and shows a code, the other writes its address and the code.

It measures cables, switch, router and Wi-Fi without the internet, and says what holds the speed back. The PC that waits
opens one port for ten minutes, to the home network only, and sends nothing but random bytes; the code never travels, only
the proof of knowing it."""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import struct
import threading
import time
from ctypes import wintypes
from typing import Any, Callable, Dict, List, Optional, Tuple

PORT = 8792
RULE = "WMM speed between PCs"
OPEN_FOR = 600  # seconds
TRIES = 5
SECONDS = 4.0
BLOCK = 1 << 18
MB = 1_000_000


class LanError(ValueError):
    status = 409


def private(ip: str) -> bool:
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return a.is_private and not a.is_link_local and not a.is_unspecified


def link(ip: str) -> dict:
    """The card used to reach that address: {"kind": cable, wifi or other, "mbps": its speed}."""
    api, indice = ctypes.WinDLL("iphlpapi"), wintypes.DWORD()
    if api.GetBestInterface(wintypes.DWORD(struct.unpack("<I", socket.inet_aton(ip))[0]), ctypes.byref(indice)):
        return {"kind": "other", "mbps": 0}
    riga = ctypes.create_string_buffer(860)  # MIB_IFROW
    struct.pack_into("<I", riga, 512, indice.value)
    if api.GetIfEntry(riga):
        return {"kind": "other", "mbps": 0}
    tipo, _, veloce = struct.unpack_from("<III", riga, 516)
    return {"kind": {6: "cable", 71: "wifi"}.get(tipo, "other"), "mbps": round(veloce / MB)}


def _proof(codice: str, sfida: str, chi: str) -> str:
    return hmac.new(codice.encode(), f"wmm-speed|{sfida}|{chi}".encode(), hashlib.sha256).hexdigest()


def _line(s: socket.socket) -> dict:
    dati = b""
    while not dati.endswith(b"\n"):
        pezzo = s.recv(1)
        if not pezzo or len(dati) > 1000:
            raise LanError("The other PC closed the connection.")
        dati += pezzo
    d = json.loads(dati)
    if not isinstance(d, dict):
        raise LanError("The other PC did not answer as expected.")
    return d


def _say(s: socket.socket, **dati) -> None:
    s.sendall(json.dumps(dati).encode() + b"\n")


def _pour(s: socket.socket, secondi: float) -> None:
    blocco, fine = os.urandom(BLOCK), time.perf_counter() + secondi
    while time.perf_counter() < fine:
        s.sendall(blocco)
    s.shutdown(socket.SHUT_WR)


def _drain(s: socket.socket, limite: float) -> float:
    """Mbit per second; the first half second, when the connection is still speeding up, is not counted."""
    vista = memoryview(bytearray(BLOCK))
    inizio = time.perf_counter()
    contati, da = 0, inizio
    while True:
        n = s.recv_into(vista)
        ora = time.perf_counter()
        if not n or ora - inizio > limite:
            break
        contati += n
        if da == inizio and ora - inizio >= 0.5:
            contati, da = 0, ora
    return round(contati * 8 / MB / max(0.05, ora - da), 1)


class Waiting:
    """The PC that waits."""

    def __init__(self, firewall: Callable[[int, str], Any], chiudi: Callable[[str], Any], clock: Callable[[], float] = time.time, port: int = PORT,
                 address: Callable[[str], bool] = private):
        self._open_rule, self._close_rule, self.clock, self._port, self._allowed = firewall, chiudi, clock, port, address
        self._lock = threading.Lock()
        self._socket: Optional[socket.socket] = None
        self._state: Dict[str, Any] = {"active": False}

    def status(self) -> dict:
        with self._lock:
            s = {k: v for k, v in self._state.items() if k != "until"}
            return dict(s, left=max(0, round(self._state["until"] - self.clock()))) if s.get("active") else s

    def start(self) -> dict:
        with self._lock:
            if self._state.get("active"):
                return dict(self._state)
            presa = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                presa.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                presa.bind(("0.0.0.0", self._port))
                presa.listen(4)
                presa.settimeout(1.0)
                self._open_rule(presa.getsockname()[1], RULE)
            except OSError:
                presa.close()
                raise
            self._socket = presa
            self._state = {"active": True, "code": f"{secrets.randbelow(10 ** 8):08d}", "port": presa.getsockname()[1], "until": self.clock() + OPEN_FOR, "tests": 0, "wrong": 0,
                           "last": "", "why": ""}
        threading.Thread(target=self._serve, args=(presa,), name="wmm-lan-speed", daemon=True).start()
        return self.status()

    def stop(self, perche: str = "") -> dict:
        with self._lock:
            presa, self._socket = self._socket, None
            attivo = self._state.get("active")
            if attivo:
                self._state = {"active": False, "tests": self._state["tests"], "last": self._state["last"], "why": perche}
        if presa:
            presa.close()
        if attivo:
            self._close_rule(RULE)
        return self.status()

    def _serve(self, presa: socket.socket) -> None:
        while self._socket is presa:
            if self.clock() > self._state.get("until", 0):
                self.stop("The ten minutes are over.")
                return
            try:
                c, chi = presa.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with c:
                if not self._allowed(chi[0]):
                    continue
                try:
                    c.settimeout(10)
                    self._answer(c, chi[0])
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            if self._state.get("wrong", 0) >= TRIES:
                self.stop("Too many wrong codes: turn it on again for a new one.")
                return

    def _answer(self, c: socket.socket, chi: str) -> None:
        sfida, codice = secrets.token_hex(16), str(self._state["code"])
        _say(c, wmm="speed", v=1, challenge=sfida)
        d = _line(c)
        if not hmac.compare_digest(str(d.get("proof", "")), _proof(codice, sfida, "client")):
            with self._lock:
                self._state["wrong"] = self._state.get("wrong", 0) + 1
            _say(c, error="code")
            return
        # The one that waits proves it knows the code too, so nobody else can answer in its place.
        _say(c, ok=True, proof=_proof(codice, sfida, "server"), name=socket.gethostname()[:60], link=link(chi))
        cosa = d.get("do")
        if cosa == "ping":
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while True:
                b = c.recv(1)
                if not b:
                    break
                c.sendall(b)
        elif cosa == "down":
            _pour(c, SECONDS)
        elif cosa == "up":
            _say(c, mbps=_drain(c, SECONDS + 6))
            with self._lock:
                self._state["tests"] = self._state.get("tests", 0) + 1
                self._state["last"] = chi


# ---------- the PC that measures ----------

def _connect(ip: str, porta: int, codice: str, cosa: str) -> Tuple[socket.socket, dict]:
    try:
        s = socket.create_connection((ip, porta), timeout=6)
    except OSError:
        raise LanError("The other PC does not answer: check the address, that it is waiting, and that its network is set as Private in Windows.") from None
    try:
        d = _line(s)
        sfida = str(d.get("challenge", ""))
        if d.get("wmm") != "speed" or len(sfida) != 32:
            raise LanError("At that address there is something else.")
        _say(s, proof=_proof(codice, sfida, "client"), do=cosa)
        d = _line(s)
        if d.get("error") == "code" or not hmac.compare_digest(str(d.get("proof", "")), _proof(codice, sfida, "server")):
            raise LanError("The code is wrong: read it again on the other PC.")
        return s, d
    except (OSError, ValueError) as e:
        s.close()
        raise e if isinstance(e, LanError) else LanError("The other PC did not answer as expected.") from None


def measure(ip: str, codice: str, porta: int = PORT, passo: Optional[Callable[[str], None]] = None, address: Callable[[str], bool] = private) -> dict:
    ip, codice = str(ip or "").strip(), "".join(c for c in str(codice or "") if c.isdigit())
    if not address(ip):
        raise LanError("Write the address the other PC shows, for example 192.168.1.20.")
    if len(codice) != 8:
        raise LanError("The code has eight figures.")
    dico = passo or (lambda x: None)
    dico("ping")
    s, altro = _connect(ip, porta, codice, "ping")
    tempi: List[float] = []
    with s:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for _ in range(20):
            t = time.perf_counter()
            s.sendall(b".")
            if not s.recv(1):
                break
            tempi.append(1000 * (time.perf_counter() - t))
    dico("down")
    s, _ = _connect(ip, porta, codice, "down")
    with s:
        giu = _drain(s, SECONDS + 6)
    dico("up")
    s, _ = _connect(ip, porta, codice, "up")
    with s:
        s.settimeout(20)
        _pour(s, SECONDS)
        su = float(_line(s).get("mbps") or 0)
    qui, detto = link(ip), altro.get("link")
    detto = detto if isinstance(detto, dict) else {}
    la = {"kind": detto["kind"] if detto.get("kind") in ("cable", "wifi") else "other", "mbps": int(detto.get("mbps") or 0)}
    ordinati = sorted(tempi)
    return {"name": str(altro.get("name") or ip)[:60], "ip": ip, "ms": round(ordinati[len(ordinati) // 2], 1) if ordinati else None, "worst": round(ordinati[-1], 1) if ordinati else None,
            "down": giu, "up": su, "here": qui, "there": la, "verdict": judge(giu, su, qui, la)}


def judge(giu: float, su: float, qui: dict, la: dict) -> dict:
    """What holds the speed back, from the slower direction and from how the two PCs are connected."""
    v = min(giu, su)
    wifi = [n for n, x in (("this PC", qui), ("the other PC", la)) if x["kind"] == "wifi"]
    lenti = [n for n, x in (("this PC", qui), ("the other PC", la)) if x["kind"] == "cable" and 0 < x["mbps"] <= 100]
    if v >= 2000:
        return {"tone": "ok", "text": "Faster than a gigabit: cable, switch and cards all give their best."}
    if v >= 800:
        return {"tone": "ok", "text": "A full gigabit: cable, router and cards give their best."}
    if lenti:
        return {"tone": "warning", "text": f"The cable of {' and of '.join(lenti)} is working at 100 Mbit: try another cable (all eight wires are needed) or another port of the router."}
    if not wifi and 70 <= v <= 100:
        return {"tone": "warning", "text": "Something on the way stops at 100 Mbit: an old switch, a cable with broken wires or a slow port of the router."}
    if wifi:
        chi = " and ".join(wifi)
        if v >= 250:
            return {"tone": "ok", "text": f"Good for Wi-Fi ({chi}). With a cable it would be about 940 Mbit."}
        if v >= 60:
            return {"tone": "warning", "text": f"The Wi-Fi of {chi} holds it back: enough for films, slow for large copies. Move closer to the router, use the 5 GHz network, or a cable."}
        return {"tone": "error", "text": f"The Wi-Fi of {chi} is weak: move closer to the router, use the 5 GHz network, or a cable."}
    return {"tone": "warning", "text": "Less than a cable should give (about 940 Mbit): one of the PCs may be busy, or the cable or the switch is old."}


class Measuring:
    """One measure at a time, in the background; the page follows `status`."""

    def __init__(self, misura: Callable[..., dict] = measure):
        self._measure = misura
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {"active": False}

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def start(self, ip: str, codice: str) -> dict:
        with self._lock:
            if self._state.get("active"):
                raise LanError("A measure is already running.")
            self._state = {"active": True, "step": "ping"}
        threading.Thread(target=self._run, args=(ip, codice), name="wmm-lan-measure", daemon=True).start()
        return self.status()

    def _run(self, ip: str, codice: str) -> None:
        def passo(quale: str) -> None:
            with self._lock:
                self._state["step"] = quale
        try:
            esito = {"result": self._measure(ip, codice, passo=passo)}
        except (LanError, OSError, ValueError) as e:
            esito = {"error": str(e) if isinstance(e, LanError) else "The connection with the other PC was lost."}  # type: ignore[dict-item]
        with self._lock:
            self._state = dict(esito, active=False)
