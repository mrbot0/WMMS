"""The path of the connection (2.21): every router between this PC and a site, and the point where the delay starts.

Each step is asked four times with the ICMP functions of Windows (no console, no administrator). Many routers answer slowly
or not at all to these questions while they pass the traffic at full speed, so a slow step counts only when all the
steps after it are slow too: the delay of a step is the smallest time seen from there on."""
from __future__ import annotations

import concurrent.futures as cf
import ctypes
import ipaddress
import re
import socket
import struct
from ctypes import wintypes
from typing import Callable, Dict, List, Optional, Tuple

from .netscan import _Options, _Reply, name_of

STEPS, ASKS, WAIT_MS = 30, 4, 1200
_EXPIRED = (11013, 11014)  # the time to live ended on the way: this is a router
HOST = re.compile(r"(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*")


class PathError(ValueError):
    status = 400


def resolve(destinazione: str) -> Tuple[str, str]:
    """(name, IPv4 address) of the site to reach."""
    nome = re.sub(r"^https?://", "", str(destinazione or "").strip(), flags=re.I).split("/")[0].split(":")[0]
    if not HOST.fullmatch(nome):
        raise PathError("Write the name of a site, for example www.google.com, or an address such as 1.1.1.1.")
    try:
        ip = socket.getaddrinfo(nome, None, socket.AF_INET)[0][4][0]
    except (OSError, UnicodeError):
        raise PathError("This name was not found: check how it is written, or the DNS.") from None
    return nome, str(ip)


def ask(ip: str, passi: int, attesa: int = WAIT_MS) -> Optional[Tuple[str, int, bool]]:
    """(address that answered, ms, arrived) with that many steps allowed; None when nobody answers."""
    api = ctypes.WinDLL("iphlpapi")
    api.IcmpCreateFile.restype = wintypes.HANDLE
    maniglia = api.IcmpCreateFile()
    if not maniglia or maniglia == wintypes.HANDLE(-1).value:
        return None
    try:
        dati, opzioni = b"wmm-path", _Options(passi, 0, 0, 0, None)
        buffer = ctypes.create_string_buffer(ctypes.sizeof(_Reply) + len(dati) + 64)
        meta = struct.unpack("<I", socket.inet_aton(ip))[0]
        if not api.IcmpSendEcho(wintypes.HANDLE(maniglia), wintypes.ULONG(meta), dati, len(dati), ctypes.byref(opzioni), buffer, len(buffer), attesa):
            return None
        r = _Reply.from_buffer(buffer)
        if r.Status != 0 and r.Status not in _EXPIRED:
            return None
        return socket.inet_ntoa(struct.pack("<I", r.Address)), int(r.RoundTripTime), r.Status == 0
    finally:
        api.IcmpCloseHandle(wintypes.HANDLE(maniglia))


def where(ip: str) -> str:
    """home, provider (its private or shared addresses) or internet."""
    a = ipaddress.ip_address(ip)
    if a in ipaddress.ip_network("100.64.0.0/10"):
        return "provider"
    return "home" if a.is_private else "internet"


def trace(destinazione: str, chiedi: Callable[[str, int], Optional[Tuple[str, int, bool]]] = ask, nome_di: Callable[[str], str] = name_of) -> dict:
    """All the steps at once, four times: the first time tells how far the site is, the others stop there."""
    nome, ip = resolve(destinazione)
    giri: List[List[Optional[Tuple[str, int, bool]]]] = []
    quanti = STEPS
    nomi: Dict[str, cf.Future] = {}
    chi = cf.ThreadPoolExecutor(max_workers=12, thread_name_prefix="wmm-names")
    try:
        with cf.ThreadPoolExecutor(max_workers=STEPS, thread_name_prefix="wmm-path") as pool:
            for _ in range(ASKS):
                giro = list(pool.map(lambda n: chiedi(ip, n + 1), range(quanti)))
                giri.append(giro)
                arrivati = [n for n, r in enumerate(giro) if r and r[2]]
                risposti = [n for n, r in enumerate(giro) if r]
                if len(giri) == 1:
                    quanti = arrivati[0] + 1 if arrivati else min(STEPS, (risposti[-1] + 3) if risposti else 3)
                for r in giro[:quanti]:
                    if r and r[0] not in nomi:
                        nomi[r[0]] = chi.submit(nome_di, r[0])
        cf.wait(list(nomi.values()), timeout=2.5)
    finally:
        chi.shutdown(wait=False, cancel_futures=True)
    passi: List[dict] = []
    for n in range(quanti):
        buone = [g[n] for g in giri if n < len(g) and g[n]]
        primo = buone[0][0] if buone else ""  # type: ignore[index]
        tempi = [r[1] for r in buone if r]
        trovato = nomi[primo].result() if primo in nomi and nomi[primo].done() and not nomi[primo].exception() else ""
        passi.append({"n": n + 1, "ip": primo, "name": trovato if trovato != primo else "", "best": min(tempi) if tempi else None, "worst": max(tempi) if tempi else None,
                      "lost": ASKS - len(buone), "arrived": any(r[2] for r in buone if r)})
        if passi[-1]["arrived"]:
            break
    arrivato = bool(passi) and passi[-1]["arrived"]
    if not arrivato:  # the silent steps at the end say nothing
        while passi and not passi[-1]["ip"]:
            passi.pop()
    return dict(judge(passi, arrivato), host=nome, ip=ip, steps=passi, arrived=arrivato)


def judge(passi: List[dict], arrivato: bool) -> dict:
    """Where the delay starts. Every step gets "delay" (the smallest time from there on) and "zone"."""
    if not passi:
        return {"tone": "error", "text": "Nobody answered, not even your router: check the cable or the Wi-Fi.", "step": None, "total": None}
    fuori_casa = False
    minimo: Optional[int] = None
    for p in reversed(passi):
        if p["best"] is not None:
            minimo = p["best"] if minimo is None else min(minimo, p["best"])
        p["delay"] = minimo
    for i, p in enumerate(passi):
        zona = where(p["ip"]) if p["ip"] else ""
        if zona == "home" and i > 0:
            # A second router at home nearly always uses 192.168; other private addresses after the first are the provider's.
            zona = "home" if not fuori_casa and i == 1 and p["ip"].startswith("192.168.") else "provider"
        if zona in ("provider", "internet"):
            fuori_casa = True
        p["zone"] = zona or ("internet" if fuori_casa else "")
    salti, prima = [], 0
    for p in passi:
        if p["delay"] is not None:
            salti.append((p["delay"] - prima, p))
            prima = p["delay"]
    totale = prima
    ultimo = passi[-1]
    if arrivato and ultimo["lost"] >= 2:
        # Lost packets matter only when they are still lost at the end; they start at the first step that loses as much.
        primo = next((p for i, p in enumerate(passi) if all(x["lost"] >= 1 for x in passi[i:])), ultimo)
        dove = {"home": "in your home network: try the cable, or move closer to the router", "provider": "in the network of your provider: call them and read them this page"}.get(
            primo["zone"], "far from you: nothing to change on this PC")
        return {"tone": "error", "text": f"Packets are lost {dove}.", "step": primo["n"], "total": totale}
    if not salti or totale < 40:
        return {"tone": "ok", "text": f"A good connection: {totale} ms." if arrivato else f"The path is good up to the last step that answers ({totale} ms); this site does not answer.", "step": None, "total": totale}
    salto, colpevole = max(salti, key=lambda s: s[0])
    zona = colpevole["zone"]
    if zona == "home":
        testo = f"The delay starts at home: {salto} ms before your router. Use a cable, or move closer to the Wi-Fi."
    elif zona == "provider" or colpevole["n"] <= 3:
        testo = f"The delay starts at your provider: {salto} ms on its first steps. Restart the router; if it stays, call them."
    else:
        testo = f"The delay is far from you ({salto} ms at step {colpevole['n']}): the site is distant or its network is slow. Nothing to change on this PC."
    return {"tone": "warning", "text": testo, "step": colpevole["n"], "total": totale}
