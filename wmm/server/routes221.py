"""2.21, the network: traffic of each program, no internet for one program, the path of the connection, encrypted DNS, the
speed between two PCs of the house, turning on another PC, the Wi-Fi as a QR code. AgentNet is mixed into Agent, HandlerNet
into Handler (api.py); permissions.py merges RULES.

Reading needs the page; tests and packets sent on the network run.network.safe; what changes this PC, and the Wi-Fi
password, run.network.moderate. Every change is written in History, and nothing written there holds a password or a code."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any, Optional

from ..agent import doh, fleet, lanspeed, netblock, netpath, netscan, processes, traffic, wake, wifiqr
from .errors import ApiError

ERRORS = (traffic.TrafficError, netblock.BlockError, netpath.PathError, doh.DohError, lanspeed.LanError, wake.WakeError, wifiqr.WifiError)
# What can have Wake on LAN, computers first: phones, televisions and lamps cannot, nor can an invented address (the & 2 below).
COMPUTERS = ["Windows PC", "Mac / Apple device", "Linux / Raspberry Pi", "NAS", "Unknown", ""]


def _close_rule(nome: str) -> None:
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={nome}"], capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class AgentNet:
    """Mixed into Agent; the parts are made the first time they are used (AgentSpeed._part)."""
    _part: Any

    @property
    def usage(self) -> traffic.Usage:
        return self._part("usage", traffic.Usage)

    @property
    def traffic_now(self) -> traffic.Now:
        agente: Any = self
        return self._part("traffic_now", lambda: traffic.Now(agente.admin))

    @property
    def lan_waiting(self) -> lanspeed.Waiting:
        return self._part("lan_waiting", lambda: lanspeed.Waiting(fleet.firewall_rule, _close_rule))

    @property
    def lan_measure(self) -> lanspeed.Measuring:
        return self._part("lan_measure", lanspeed.Measuring)

    @property
    def waker(self) -> wake.Waker:
        return self._part("waker", wake.Waker)

    def start_net(self) -> None:
        """Called by the program when it starts to serve: a port left open by a console that was closed meanwhile is shut."""
        agente: Any = self
        if agente.admin and not agente.preview:
            threading.Thread(target=lambda: _close_rule(lanspeed.RULE), name="wmm-net-tidy", daemon=True).start()

    def wake_view(self) -> dict:
        """The PCs seen by the last scan of the network that have an address to wake, and this one."""
        agente: Any = self
        scansione = netscan.for_data_dir(agente.data_dir).last() or {}
        viste = [{"name": str(d.get("name") or d.get("title") or d.get("vendor") or ""), "ip": str(d.get("ip") or ""), "mac": str(d.get("mac") or ""), "type": str(d.get("type") or ""), "off": spento}
                 for spento, righe in ((False, scansione.get("devices")), (True, scansione.get("missing"))) for d in righe or []
                 if d.get("mac") and not d.get("this_pc") and not d.get("gateway") and str(d.get("type") or "") in COMPUTERS and not int(str(d["mac"])[:2], 16) & 2]
        viste.sort(key=lambda v: COMPUTERS.index(str(v["type"])))
        return {"devices": viste, "scanned": scansione.get("scanned"), "state": self.waker.status(), "addresses": wake.own_addresses()}


class HandlerNet:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _body: Any
    _json: Any
    _confirmed: Any
    _check_change: Any

    def _net(self, funzione, *a, **k):
        try:
            return funzione(*a, **k)
        except ERRORS as errore:
            raise ApiError(getattr(errore, "status", 409), str(errore)) from None
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as errore:
            raise ApiError(502, (getattr(errore, "strerror", None) or str(errore))[:300]) from None

    def _net_change(self, action_id: str, descrizione: str, cambia) -> dict:
        def protetto() -> dict:
            try:
                return cambia()
            except ERRORS as errore:
                raise processes.ControlError(str(errore)) from None
        return self.agent._logged_change(action_id, descrizione, protetto)

    # ---------- programs ----------

    def net_usage(self, query):
        try:
            giorni = int(query.get("days", "30"))
        except ValueError:
            raise ApiError(400, "The period is 1, 7 or 30 days.") from None
        if giorni not in traffic.PERIODS:
            raise ApiError(400, "The period is 1, 7 or 30 days.")
        d = self._net(self.agent.usage.get, giorni, query.get("fresh") == "1")
        self._json(200, dict(d, blocked=netblock.blocked(), firewall_off=netblock.firewall_off(), admin=self.agent.admin))

    def net_now(self, query):
        self._json(200, self._net(self.agent.traffic_now.read))

    def net_block(self, query):
        corpo = self._body()
        self._confirmed(corpo, "network.block", "moderate")
        percorso = self._net(netblock.check, corpo.get("path"))
        self._json(200, self._net_change("network.block", f"No internet for {os.path.basename(percorso)}", lambda: netblock.block(percorso)))

    def net_allow(self, query):
        corpo = self._body()
        self._check_change("network.block", "network", "moderate", corpo)
        percorso = str(corpo.get("path") or "")[:500]
        self._json(200, self._net_change("network.block", f"Internet again for {os.path.basename(percorso)}", lambda: netblock.allow(percorso)))

    # ---------- the way to a site, encrypted DNS ----------

    def net_path(self, query):
        self._json(200, self._net(netpath.trace, str(self._body().get("host") or "")[:300]))

    def net_doh(self, query):
        self._json(200, dict(self._net(doh.state), admin=self.agent.admin))

    def net_doh_set(self, query):
        corpo = self._body()
        self._confirmed(corpo, "network.doh", "moderate")
        servizio, stretto = str(corpo.get("service") or ""), corpo.get("strict") is True
        if servizio and servizio not in doh.SERVERS:
            raise ApiError(400, "Unknown DNS service.")
        testo = f"Encrypted DNS with {doh.SERVERS[servizio]['name']}" if servizio else "DNS of the router again"
        self._json(200, self._net_change("network.doh", testo, lambda: doh.turn_on(servizio, stretto) if servizio else doh.turn_off()))

    # ---------- between the PCs of the house ----------

    def net_lan(self, query):
        self._json(200, {"waiting": self.agent.lan_waiting.status(), "measure": self.agent.lan_measure.status(), "addresses": self._net(wake.own_addresses), "admin": self.agent.admin})

    def net_lan_wait(self, query):
        self._confirmed(self._body(), "network.lan_speed", "moderate")

        def apri() -> dict:
            self.agent.lan_waiting.start()
            return {}  # what is returned here is kept in History: the code is read from net_lan
        self._json(200, self._net_change("network.lan_speed", "Port open for ten minutes to measure the speed between two PCs", apri))

    def net_lan_stop(self, query):
        self._body()
        self._json(200, self.agent.lan_waiting.stop())

    def net_lan_run(self, query):
        corpo = self._body()
        self._json(202, self._net(self.agent.lan_measure.start, str(corpo.get("address") or "")[:60], str(corpo.get("code") or "")[:20]))

    def net_wake(self, query):
        self._json(200, self._net(self.agent.wake_view))

    def net_wake_send(self, query):
        corpo = self._body()
        self._json(202, self._net(self.agent.waker.start, str(corpo.get("mac") or "")[:40], str(corpo.get("ip") or "")[:20], str(corpo.get("name") or "")))

    def net_wake_this(self, query):
        self._json(200, dict(self._net(wake.this_pc), admin=self.agent.admin))

    def net_wake_this_set(self, query):
        corpo = self._body()
        self._confirmed(corpo, "network.wake", "moderate")
        nome, acceso = str(corpo.get("name") or "")[:200], corpo.get("on") is True
        self._json(200, self._net_change("network.wake", f"{'This PC can' if acceso else 'This PC cannot'} be turned on from the network ({nome})", lambda: wake.set_this_pc(nome, acceso)))

    # ---------- the Wi-Fi for the guests ----------

    def net_wifi(self, query):
        self._json(200, {"networks": self._net(wifiqr.saved), "admin": self.agent.admin})

    def net_wifi_card(self, query):
        profilo = str(self._body().get("profile") or "")
        carta = self._net(wifiqr.card, profilo)
        # Reading a password is not a change, but who did it stays written.
        self.agent.accounts.audit((self.user or {}).get("username", "local"), "network.wifi_password", carta["ssid"][:100], "")
        self._json(200, carta)


NET_ROUTES = [
    ("GET", "/network/usage", HandlerNet.net_usage),
    ("GET", "/network/now", HandlerNet.net_now),
    ("POST", "/network/block", HandlerNet.net_block),
    ("POST", "/network/allow", HandlerNet.net_allow),
    ("POST", "/network/path", HandlerNet.net_path),
    ("GET", "/network/dns", HandlerNet.net_doh),
    ("POST", "/network/dns", HandlerNet.net_doh_set),
    ("GET", "/network/lan-speed", HandlerNet.net_lan),
    ("POST", "/network/lan-speed/wait", HandlerNet.net_lan_wait),
    ("POST", "/network/lan-speed/stop", HandlerNet.net_lan_stop),
    ("POST", "/network/lan-speed", HandlerNet.net_lan_run),
    ("GET", "/network/wake", HandlerNet.net_wake),
    ("POST", "/network/wake", HandlerNet.net_wake_send),
    ("GET", "/network/wake/this", HandlerNet.net_wake_this),
    ("POST", "/network/wake/this", HandlerNet.net_wake_this_set),
    ("GET", "/network/wifi-card", HandlerNet.net_wifi),
    ("POST", "/network/wifi-card", HandlerNet.net_wifi_card),
]

_N = "view.network"
_SAFE, _CHANGE = (_N, "run.network.safe"), (_N, "run.network.moderate")
RULES = {
    "net_usage": _N, "net_now": _N, "net_block": _CHANGE, "net_allow": _CHANGE, "net_path": _SAFE, "net_doh": _N, "net_doh_set": _CHANGE,
    "net_lan": _SAFE, "net_lan_wait": _CHANGE, "net_lan_stop": _CHANGE, "net_lan_run": _SAFE,  # the code of the waiting PC is on this page
    "net_wake": (_N, "view.netscan"), "net_wake_send": _SAFE, "net_wake_this": _N, "net_wake_this_set": _CHANGE,
    "net_wifi": _N, "net_wifi_card": _CHANGE,  # the password of the house
}
