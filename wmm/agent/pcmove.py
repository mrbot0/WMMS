"""From the old PC to the new one (2.22): programs, Wi-Fi, printers and folders of the network, preferences of Windows and of
this console in one file sealed with a password, because the passwords of the Wi-Fi are inside.

The file only says what to do again, it never carries commands: on the new PC every entry is checked as if a stranger had
written it. Programs are identifiers for winget, preferences only those of the list below with the values that Windows knows,
the Wi-Fi is written again from its name and password. Documents are not here: they are copied by a backup or by OneDrive."""
from __future__ import annotations

import ctypes
import json
import platform
import re
import subprocess
import tempfile
import winreg
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple
from xml.sax.saxutils import escape

from . import appsettings, centralmove, deploy, undo, wifiqr

HEAD = b"WMM-PC-1\n"
PARTS = ("programs", "wifi", "printers", "drives", "preferences", "console")
MAX = 500
SHARE = re.compile(r"\\\\[A-Za-z0-9._\-]{1,80}(?:\\[^\\/:*?\"<>|\x00-\x1f]{1,120}){1,6}")
WIFI = {"open": ("open", "none"), "owe": ("OWE", "AES"), "wpa2psk": ("WPA2PSK", "AES"), "wpa3sae": ("WPA3SAE", "AES")}
_CV = r"Software\Microsoft\Windows\CurrentVersion"
_ADV = _CV + r"\Explorer\Advanced"
# id -> (what it is, key of the person, value, values that Windows knows)
PREFERENCES: Dict[str, Tuple[str, str, str, Tuple[int, ...]]] = {
    "extensions": ("Extensions of the files shown or hidden", _ADV, "HideFileExt", (0, 1)),
    "hidden": ("Hidden files shown or not", _ADV, "Hidden", (1, 2)),
    "explorer_opens": ("Where File Explorer opens", _ADV, "LaunchTo", (1, 2, 3)),
    "taskbar_side": ("Taskbar icons on the left or in the middle", _ADV, "TaskbarAl", (0, 1)),
    "taskbar_group": ("Windows grouped on the taskbar", _ADV, "TaskbarGlomLevel", (0, 1, 2)),
    "task_view": ("Task view button", _ADV, "ShowTaskViewButton", (0, 1)),
    "seconds": ("Seconds in the clock", _ADV, "ShowSecondsInSystemClock", (0, 1)),
    "end_task": ("End task on the taskbar", _ADV + r"\TaskbarDeveloperSettings", "TaskbarEndTask", (0, 1)),
    "start_layout": ("Layout of the Start menu", _ADV, "Start_Layout", (0, 1, 2)),
    "search_box": ("Search on the taskbar", _CV + r"\Search", "SearchboxTaskbarMode", (0, 1, 2, 3)),
    "apps_light": ("Light or dark programs", _CV + r"\Themes\Personalize", "AppsUseLightTheme", (0, 1)),
    "windows_light": ("Light or dark Windows", _CV + r"\Themes\Personalize", "SystemUsesLightTheme", (0, 1)),
    "transparency": ("Transparency effects", _CV + r"\Themes\Personalize", "EnableTransparency", (0, 1)),
    "clipboard": ("Clipboard history", r"Software\Microsoft\Clipboard", "EnableClipboardHistory", (0, 1)),
    "storage_sense": ("Automatic cleaning of the disk", _CV + r"\StorageSense\Parameters\StoragePolicy", "01", (0, 1)),
    "game_mode": ("Game Mode", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", (0, 1)),
}


class MoveError(ValueError):
    status = 409


# ---------- what is on this PC ----------

def read_programs() -> List[str]:
    """The programs that winget knows, by identifier."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "programs.json"
        try:
            subprocess.run(["winget", "export", "-o", str(f), "--accept-source-agreements", "--disable-interactivity"], capture_output=True, stdin=subprocess.DEVNULL, timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return parse_export(f.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            raise MoveError("winget is not installed (App Installer from the Microsoft Store).") from None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise MoveError("winget did not give the list of the programs.") from None


def parse_export(testo: str) -> List[str]:
    fuori = []
    for fonte in json.loads(testo).get("Sources") or []:
        if (fonte.get("SourceDetails") or {}).get("Name") == "winget":
            fuori += [str(p.get("PackageIdentifier") or "") for p in fonte.get("Packages") or []]
    return sorted({p for p in fuori if deploy.valid_id(p)}, key=str.lower)


def read_wifi() -> List[dict]:
    """The networks with a password that everyone shares; those of a company are tied to a person and stay out."""
    fuori = []
    for rete in wifiqr.saved():
        if not rete["shareable"]:
            continue
        d = wifiqr.parse(wifiqr._with_key(rete["profile"]))
        if d["kind"] in WIFI and (d["kind"] in ("open", "owe") or (d["key"] and not d["protected"])):
            fuori.append({"ssid": d["ssid"], "kind": d["kind"], "hidden": d["hidden"], "key": d["key"]})
    return fuori


def _children(chiave: str) -> List[str]:
    fuori: List[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chiave) as k:
            while True:
                fuori.append(winreg.EnumKey(k, len(fuori)))
    except OSError:
        return fuori


def read_printers() -> List[str]:
    """Those shared by another PC or by a server: the others need the driver of their maker."""
    return [n.replace(",", "\\") for n in _children(r"Printers\Connections")]


def _user_value(chiave: str, nome: str) -> Any:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chiave) as k:
            return winreg.QueryValueEx(k, nome)[0]
    except OSError:
        return None


def read_drives() -> List[dict]:
    return [{"letter": x.upper(), "path": str(_user_value(f"Network\\{x}", "RemotePath") or "")} for x in _children("Network")]


def read_preferences() -> Dict[str, int]:
    return {i: v for i, (_, chiave, nome, _) in PREFERENCES.items() if isinstance(v := _user_value(chiave, nome), int)}


READERS: Dict[str, Callable[[], Any]] = {"programs": read_programs, "wifi": read_wifi, "printers": read_printers, "drives": read_drives, "preferences": read_preferences}


def collect(parti: List[str], console: Callable[[], dict], lettori: Dict[str, Callable[[], Any]] = READERS) -> Tuple[dict, List[str]]:
    """What goes in the file, and why a part is missing."""
    if not isinstance(parti, list) or not parti or any(p not in PARTS for p in parti):
        raise MoveError("Choose what to take to the new PC.")
    d: Dict[str, Any] = {"format": "wmm-pc/1", "pc": platform.node(), "date": datetime.now().isoformat(timespec="seconds")}
    mancano = []
    for p in PARTS:
        if p in parti:
            try:
                d[p] = console() if p == "console" else lettori[p]()
            except (OSError, ValueError) as e:  # a PC without Wi-Fi, for example
                mancano.append(f"{p}: {e}")
    return clean(d), mancano


# ---------- the file ----------

def clean(d: Any) -> dict:
    """Only what this program knows how to do again; everything else is dropped."""
    if not isinstance(d, dict) or d.get("format") != "wmm-pc/1":
        raise MoveError("This is not a file made by Move to a new PC.")

    def lista(nome: str) -> List[Any]:
        return d[nome][:MAX] if isinstance(d.get(nome), list) else []
    reti = []
    for r in lista("wifi"):
        if not isinstance(r, dict) or r.get("kind") not in WIFI:
            continue
        ssid, chiave = str(r.get("ssid") or ""), str(r.get("key") or "")
        libera = r["kind"] in ("open", "owe")
        if 1 <= len(ssid.encode("utf-8")) <= 32 and ssid.isprintable() and (libera or re.fullmatch(r"[\x20-\x7e]{8,63}|[0-9A-Fa-f]{64}", chiave)):
            reti.append({"ssid": ssid, "kind": r["kind"], "hidden": r.get("hidden") is True, "key": "" if libera else chiave})
    preferenze = d["preferences"] if isinstance(d.get("preferences"), dict) else {}
    fuori: Dict[str, Any] = {
        "format": "wmm-pc/1", "pc": str(d.get("pc") or "")[:80], "date": str(d.get("date") or "")[:25],
        "programs": [p for p in lista("programs") if isinstance(p, str) and deploy.valid_id(p)],
        "wifi": reti,
        "printers": [p for p in lista("printers") if isinstance(p, str) and SHARE.fullmatch(p) and p.count("\\") == 3],
        "drives": [{"letter": x["letter"], "path": x["path"]} for x in lista("drives")
                   if isinstance(x, dict) and re.fullmatch(r"[D-Z]", str(x.get("letter"))) and SHARE.fullmatch(str(x.get("path")))],
        "preferences": {i: v for i, v in preferenze.items() if i in PREFERENCES and type(v) is int and v in PREFERENCES[i][3]}}
    if isinstance(d.get("console"), dict) and d["console"].get("format") == "wmm-config/1":
        fuori["console"] = d["console"]
    return fuori


def seal(d: dict, password: str) -> bytes:
    return HEAD + centralmove.seal(password, json.dumps(d, ensure_ascii=False).encode("utf-8"))


def unseal(blob: bytes, password: str) -> dict:
    if not blob.startswith(HEAD):
        raise MoveError("This is not a file made by Move to a new PC.")
    try:
        return clean(json.loads(centralmove.unseal(password, blob[len(HEAD):]).decode("utf-8")))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise MoveError("This is not a file made by Move to a new PC.") from None


def summary(d: dict) -> dict:
    """What the page shows before anything is done: no password of the Wi-Fi."""
    return {"pc": d["pc"], "date": d["date"], "programs": d["programs"], "wifi": [{"ssid": r["ssid"], "security": wifiqr.KINDS[r["kind"]]} for r in d["wifi"]], "printers": d["printers"],
            "drives": d["drives"], "preferences": [{"id": i, "name": PREFERENCES[i][0]} for i in d["preferences"]], "console": "console" in d}


# ---------- on the new PC ----------

def wifi_xml(r: dict) -> str:
    aut, cifra = WIFI[r["kind"]]
    chiave = "" if not r["key"] else (f"<sharedKey><keyType>{'networkKey' if len(r['key']) == 64 else 'passPhrase'}</keyType><protected>false</protected>"
                                      f"<keyMaterial>{escape(r['key'])}</keyMaterial></sharedKey>")
    return ('<?xml version="1.0"?><WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">'
            f"<name>{escape(r['ssid'])}</name><SSIDConfig><SSID><hex>{r['ssid'].encode('utf-8').hex().upper()}</hex><name>{escape(r['ssid'])}</name></SSID>"
            f"<nonBroadcast>{'true' if r['hidden'] else 'false'}</nonBroadcast></SSIDConfig><connectionType>ESS</connectionType>"
            f"<connectionMode>{'auto' if r['key'] else 'manual'}</connectionMode><MSM><security><authEncryption><authentication>{aut}</authentication><encryption>{cifra}</encryption>"
            f"<useOneX>false</useOneX></authEncryption>{chiave}</security></MSM></WLANProfile>")


def add_wifi(r: dict) -> None:
    with wifiqr._open() as (wlan, handle, schede):
        if not schede:
            raise MoveError("This PC has no Wi-Fi.")
        for scheda in schede:
            motivo = ctypes.c_ulong()
            codice = wlan.WlanSetProfile(handle, ctypes.byref(scheda), 0, ctypes.c_wchar_p(wifi_xml(r)), None, False, None, ctypes.byref(motivo))
            if codice not in (0, 183):  # 183: this PC already knows it, and keeps its own password
                raise OSError(f"Windows refused this network (code {codice}).")


def add_printer(p: str) -> None:
    spool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    if not spool.AddPrinterConnectionW(ctypes.c_wchar_p(p)):
        raise ctypes.WinError(ctypes.get_last_error())


def add_drive(x: dict) -> None:
    r = subprocess.run(["net", "use", x["letter"] + ":", x["path"], "/persistent:yes"], capture_output=True, stdin=subprocess.DEVNULL, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise OSError((r.stderr or r.stdout).decode("oem", "replace").strip()[:200] or "Windows could not connect this folder.")


def set_preference(ident: str, valore: int) -> None:
    _, chiave, nome, ammessi = PREFERENCES[ident]
    if valore not in ammessi:
        raise MoveError("Unknown value.")
    undo.before_write(undo.HKCU, chiave, nome)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, chiave, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, valore)


def choose(d: dict, scelte: Any) -> dict:
    """The part of the file that was ticked: {part: [names]}, compared with what the page showed."""
    if not isinstance(scelte, dict):
        raise MoveError("Choose what to bring to this PC.")

    def presi(nome: str) -> List[str]:
        return [str(x) for x in scelte[nome]] if isinstance(scelte.get(nome), list) else []
    fuori = {"programs": [p for p in d["programs"] if p in presi("programs")], "wifi": [r for r in d["wifi"] if r["ssid"] in presi("wifi")],
             "printers": [p for p in d["printers"] if p in presi("printers")], "drives": [x for x in d["drives"] if x["letter"] in presi("drives")],
             "preferences": {i: v for i, v in d["preferences"].items() if i in presi("preferences")}}
    if scelte.get("console") is True and "console" in d:
        fuori["console"] = d["console"]
    if not any(fuori.values()):
        raise MoveError("Choose what to bring to this PC.")
    return fuori


def apply(d: dict, wifi: Callable[[dict], None] = add_wifi, printer: Callable[[str], None] = add_printer, drive: Callable[[dict], None] = add_drive,
          preference: Callable[[str, int], None] = set_preference) -> dict:
    """Everything but the programs, which take longer and have their own list, and the console. One that fails does not stop the others."""
    fatti, errori = 0, []
    lavori: List[Tuple[str, Callable[[], None]]] = [(r["ssid"], lambda r=r: wifi(r)) for r in d["wifi"]]  # type: ignore[misc]
    lavori += [(p, lambda p=p: printer(p)) for p in d["printers"]]  # type: ignore[misc]
    lavori += [(f"{x['letter']}: {x['path']}", lambda x=x: drive(x)) for x in d["drives"]]  # type: ignore[misc]
    lavori += [(PREFERENCES[i][0], lambda i=i, v=v: preference(i, v)) for i, v in d["preferences"].items()]  # type: ignore[misc]
    for nome, fai in lavori:
        try:
            fai()
            fatti += 1
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            errori.append(f"{nome}: {getattr(e, 'strerror', None) or e}"[:300])
    return {"done": fatti, "errors": errori}


def console_export(dati: Path, store) -> dict:
    """Without the roles and the rules of the accounts: the new PC has its own people."""
    return {k: v for k, v in appsettings.export_config(dati, store).items() if k not in ("roles", "account_policy")}
