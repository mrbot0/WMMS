"""The Wi-Fi of this PC as a QR code (2.21): guests point the camera of the phone and are connected, nobody dictates the password.

The saved networks are read with the Wi-Fi functions of Windows; the password never touches a file, a command line or the
History. Company networks (each person has their own name and password) have nothing to share and are refused."""
from __future__ import annotations

import contextlib
import ctypes
import xml.etree.ElementTree as ET
from ctypes import wintypes
from typing import Callable, Iterator, List, Optional, Tuple

from . import qrcode
from .radio import _Guid, _InterfaceInfo, _InterfaceList

PLAINTEXT_KEY = 4
KINDS = {"open": "Open", "owe": "Open, encrypted", "wep": "WEP", "wpapsk": "WPA", "wpa2psk": "WPA2", "wpa3sae": "WPA3"}


class WifiError(ValueError):
    status = 409


class _Profile(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar * 256), ("flags", wintypes.DWORD)]


class _ProfileList(ctypes.Structure):
    _fields_ = [("dwNumberOfItems", wintypes.DWORD), ("dwIndex", wintypes.DWORD), ("items", _Profile * 1)]


@contextlib.contextmanager
def _open() -> Iterator[Tuple]:
    try:
        wlan = ctypes.WinDLL("wlanapi")
    except OSError:
        raise WifiError("This PC has no Wi-Fi.") from None
    handle, versione = wintypes.HANDLE(), wintypes.DWORD()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(versione), ctypes.byref(handle)):
        raise WifiError("This PC has no Wi-Fi, or its Wi-Fi service is off.")
    lista = ctypes.POINTER(_InterfaceList)()
    try:
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(lista)) or not lista:
            raise WifiError("This PC has no Wi-Fi.")
        n = lista.contents.dwNumberOfItems
        voci = ctypes.cast(ctypes.addressof(lista.contents.InterfaceInfo), ctypes.POINTER(_InterfaceInfo * n)).contents if n else []
        yield wlan, handle, [_Guid.from_buffer_copy(v.InterfaceGuid) for v in voci]
    finally:
        if lista:
            wlan.WlanFreeMemory(lista)
        wlan.WlanCloseHandle(handle, None)


def _xml(wlan, handle, scheda: _Guid, nome: str, chiave: bool) -> str:
    testo, bandiere, accesso = wintypes.LPWSTR(), wintypes.DWORD(PLAINTEXT_KEY if chiave else 0), wintypes.DWORD()
    codice = wlan.WlanGetProfile(handle, ctypes.byref(scheda), nome, None, ctypes.byref(testo), ctypes.byref(bandiere), ctypes.byref(accesso))
    if codice == 5:
        raise WifiError("Windows gives the password only to an administrator: start the console as administrator.")
    if codice:
        raise WifiError("This network is no longer saved on this PC.")
    try:
        return testo.value or ""
    finally:
        wlan.WlanFreeMemory(testo)


def _current(wlan, handle, scheda: _Guid) -> str:
    n, dati, tipo = wintypes.DWORD(), ctypes.c_void_p(), ctypes.c_int()
    if wlan.WlanQueryInterface(handle, ctypes.byref(scheda), 7, None, ctypes.byref(n), ctypes.byref(dati), ctypes.byref(tipo)):  # current connection
        return ""
    try:
        return ctypes.wstring_at((dati.value or 0) + 8, 256).split("\0")[0]  # after the state and the mode
    finally:
        wlan.WlanFreeMemory(dati)


def parse(testo: str) -> dict:
    """What a saved network says: name, protection, password if it was asked for and given."""
    radice = ET.fromstring(testo)
    s = "{*}"

    def leggi(percorso: str) -> str:
        return (radice.findtext("/".join(s + p for p in percorso.split("/"))) or "").strip()
    grezzo = leggi("SSIDConfig/SSID/hex")
    try:
        ssid = bytes.fromhex(grezzo).decode("utf-8") if grezzo else leggi("SSIDConfig/SSID/name")
    except ValueError:
        ssid = leggi("SSIDConfig/SSID/name")
    auth = leggi("MSM/security/authEncryption/authentication").lower()
    cifra = leggi("MSM/security/authEncryption/encryption").lower()
    tipo = "wep" if cifra == "wep" else {"open": "open", "shared": "wep"}.get(auth, auth)
    return {"ssid": ssid, "kind": tipo, "security": KINDS.get(tipo, "Company network"), "hidden": leggi("SSIDConfig/nonBroadcast").lower() == "true",
            "shareable": tipo in KINDS, "key": leggi("MSM/security/sharedKey/keyMaterial"), "protected": leggi("MSM/security/sharedKey/protected").lower() == "true"}


def saved() -> List[dict]:
    """The networks this PC knows, the connected one first; never with their password."""
    fuori: List[dict] = []
    with _open() as (wlan, handle, schede):
        for scheda in schede:
            ora = _current(wlan, handle, scheda)
            lista = ctypes.POINTER(_ProfileList)()
            if wlan.WlanGetProfileList(handle, ctypes.byref(scheda), None, ctypes.byref(lista)) or not lista:
                continue
            try:
                n = lista.contents.dwNumberOfItems
                nomi = [v.name for v in ctypes.cast(ctypes.addressof(lista.contents.items), ctypes.POINTER(_Profile * n)).contents] if n else []
            finally:
                wlan.WlanFreeMemory(lista)
            for nome in nomi:
                if any(v["profile"] == nome for v in fuori):
                    continue
                try:
                    d = parse(_xml(wlan, handle, scheda, nome, False))
                except (WifiError, ET.ParseError):
                    continue
                fuori.append({"profile": nome, "ssid": d["ssid"], "security": d["security"], "hidden": d["hidden"], "shareable": d["shareable"], "current": nome == ora})
    return sorted(fuori, key=lambda v: (not v["current"], not v["shareable"], v["ssid"].lower()))


def _escape(testo: str) -> str:
    return "".join("\\" + c if c in '\\;,:"' else c for c in testo)


def text(d: dict) -> str:
    """The form that the camera of every phone understands."""
    if not d["shareable"]:
        raise WifiError("This is a company network: every person has their own access, there is no password to share.")
    if d["kind"] in ("open", "owe"):
        tipo, chiave = "nopass", ""
    else:
        tipo, chiave = "WEP" if d["kind"] == "wep" else "WPA", d["key"]
        if not chiave or d["protected"]:
            raise WifiError("Windows gives the password only to an administrator: start the console as administrator.")
    return f"WIFI:T:{tipo};S:{_escape(d['ssid'])};" + (f"P:{_escape(chiave)};" if chiave else "") + ("H:true;" if d["hidden"] else "") + ";"


def _with_key(profilo: str) -> str:
    with _open() as (wlan, handle, schede):
        ultimo: Optional[WifiError] = None
        for scheda in schede:
            try:
                return _xml(wlan, handle, scheda, profilo, True)
            except WifiError as e:
                ultimo = e
        raise ultimo or WifiError("This network is no longer saved on this PC.")


def card(profilo: str, leggi: Callable[[str], str] = _with_key) -> dict:
    """The card to show or print: the code, the name of the network and its password."""
    if not isinstance(profilo, str) or not 0 < len(profilo) <= 255:
        raise WifiError("Choose a network.")
    d = parse(leggi(profilo))
    try:
        disegno = qrcode.svg(text(d), 6)
    except ValueError as e:
        raise e if isinstance(e, WifiError) else WifiError("The name and the password are too long for a code.") from None
    return {"ssid": d["ssid"], "security": d["security"], "password": d["key"], "svg": disegno}
