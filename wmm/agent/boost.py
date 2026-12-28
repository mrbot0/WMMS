"""Boost: ten checks on what really slows this PC down, for the homepage.

Every check reads the state of this PC first: what is already right says so and proposes nothing, what cannot be read
is "unknown". No placebo: each fix removes work the PC is doing now (programs in memory, start-up, recording, uploads)
or a limit someone set (processor speed, TRIM, page file). The fixes are actions of the catalog, so they get the usual
confirmation, restore point, History and undo."""
from __future__ import annotations

import ctypes
import os
import shutil
import winreg
from ctypes import wintypes
from typing import Callable, List, Optional

from . import inventory

GB = 1024 ** 3
POWER_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"
POWER_KEY = r"SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes"
CPU_MAX = r"54533251-82be-4824-96c1-47b60b740d00\bc5038f7-23e0-4960-96da-33abaf5935ec"
MEMORY_KEY = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
EDGE = r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
MUCH_SPACE = 1 * GB
WORTH_CLEANING = GB // 4


def _read(radice: int, chiave: str, valore: str):
    try:
        with winreg.OpenKey(radice, chiave) as k:
            return winreg.QueryValueEx(k, valore)[0]
    except OSError:
        return None


class _Memory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD), ("total", ctypes.c_uint64), ("free", ctypes.c_uint64)] + [
        (f"x{i}", ctypes.c_uint64) for i in range(5)]


class _Power(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("battery", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                ("life", wintypes.DWORD), ("full", wintypes.DWORD)]


def read_state() -> dict:
    """The settings and figures the checks need: registry and Windows API only, a few milliseconds."""
    memoria = _Memory()
    memoria.length = ctypes.sizeof(memoria)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memoria))
    corrente = _Power()
    letta = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(corrente))
    hklm, hkcu = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
    piano = str(_read(hklm, POWER_KEY, "ActivePowerScheme") or "").lower()
    disco = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    avvio = [v for v in inventory.startup_items() if v["enabled"]]
    return {
        "memory_free_gb": round(memoria.free / GB, 1), "memory_total_gb": round(memoria.total / GB, 1),
        "laptop": bool(letta) and not corrente.battery & 128 and corrente.battery != 255,
        "disk_free_gb": round(disco.free / GB), "disk_free_pct": round(100 * disco.free / disco.total),
        "startup": [v["name"] for v in avvio], "startup_optional": [v["name"] for v in avvio if not inventory.is_essential_startup(v)],
        "power_plan": piano, "cpu_max_pct": _read(hklm, rf"{POWER_KEY}\{piano}\{CPU_MAX}", "ACSettingIndex") if piano else None,
        "trim_off": _read(hklm, r"SYSTEM\CurrentControlSet\Control\FileSystem", "DisableDeleteNotification"),
        "game_dvr": _read(hkcu, r"System\GameConfigStore", "GameDVR_Enabled"),
        "game_capture": _read(hkcu, r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled"),
        "edge": os.path.isfile(os.path.expandvars(EDGE)),
        "edge_preload": _read(hklm, r"SOFTWARE\Policies\Microsoft\Edge", "StartupBoostEnabled"),
        "edge_background": _read(hklm, r"SOFTWARE\Policies\Microsoft\Edge", "BackgroundModeEnabled"),
        "delivery_policy": _read(hklm, r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization", "DODownloadMode"),
        "delivery_choice": _read(winreg.HKEY_USERS, r"S-1-5-20\Software\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Settings", "DownloadMode"),
        "delivery_mode": _read(hklm, r"SOFTWARE\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Config", "DODownloadMode"),
        "pagefile": _read(hklm, MEMORY_KEY, "PagingFiles"),
    }


def _item(chiave: str, aspetto: str, titolo: str, stato: str, dettaglio: str, perche: str, azioni: Optional[List[str]] = None,
          alto: bool = False, da_confermare: int = 0, pagina: str = "") -> dict:
    return {"id": chiave, "aspect": aspetto, "title": titolo, "status": stato, "detail": dettaglio, "why": perche, "actions": azioni or [],
            "impact": "high" if alto else "low", "selected": stato == "improve" and not alto and bool(azioni),
            "to_confirm": da_confermare, "page": pagina}


def _processes(audit: Optional[dict]) -> dict:
    titolo, perche = "Close programs you are not using", "Programs without a window keep memory and processor that the ones you use could have."
    if not audit or not audit.get("readable"):
        return _item("processes", "Memory", titolo, "unknown", "The running programs could not be analysed.", perche, pagina="processes")
    bassi = [f for f in audit["findings"] if f["impact"] == "low"]
    alti = [f for f in audit["findings"] if f["impact"] != "low"]
    mb = sum(f["memory_mb"] for f in bassi)
    if bassi:
        dettaglio = f"{len(bassi)} program{'' if len(bassi) == 1 else 's'} without a window, {mb} MB of memory."
    elif alti:
        dettaglio = f"{sum(f['memory_mb'] for f in alti)} MB in programs only you can judge."
    else:
        dettaglio = "Nothing useless is running."
    return _item("processes", "Memory", titolo, "improve" if bassi or alti else "ok", dettaglio, perche,
                 ["performance.close_unused"] if bassi else [], da_confermare=len(alti), pagina="processes")


def _services(audit: Optional[dict]) -> dict:
    titolo, perche = "Turn off useless services", "Services start with Windows and stay on all day, even for things this PC does not have."
    if not audit or not audit.get("services"):
        return _item("services", "Memory", titolo, "unknown", "The services could not be analysed.", perche, pagina="services")
    bassi = [f for f in audit["findings"] if f["impact"] == "low"]
    alti = [f for f in audit["findings"] if f["impact"] != "low"]
    if bassi:
        dettaglio = "1 service does nothing useful here." if len(bassi) == 1 else f"{len(bassi)} services do nothing useful here."
    elif alti:
        dettaglio = f"{len(alti)} service{'' if len(alti) == 1 else 's'} only you can judge."
    else:
        dettaglio = "No useless service is on."
    return _item("services", "Memory", titolo, "improve" if bassi or alti else "ok", dettaglio, perche,
                 ["services.safe"] if bassi else [], da_confermare=len(alti), pagina="services")


def items(s: dict, processi: Optional[dict], servizi: Optional[dict], recuperabili: Optional[int]) -> List[dict]:
    voci = [_processes(processi), _services(servizi)]

    n = len(s["startup_optional"])
    voci.append(_item("startup", "Start-up", "Lighten the start of Windows", "improve" if n else "ok",
                      f"{n} programs that are not essential start with Windows." if n else "Only essential programs start with Windows.",
                      "Fewer programs at sign-in: the desktop is ready sooner and memory stays free.", ["startup.optimize"] if n else [], alto=True, pagina="startup"))

    poco = s["disk_free_pct"] < 15
    if recuperabili is None and not poco:
        voci.append(_item("space", "Disk", "Free space on the system disk", "unknown", f"{s['disk_free_gb']} GB free. Scan Cleanup to know how much can be freed.",
                          "An SSD that is almost full writes more slowly, and Windows needs room for updates and the page file.", pagina="cleanup"))
    else:
        utile = poco or (recuperabili or 0) >= MUCH_SPACE
        pulibile = recuperabili is None or recuperabili >= WORTH_CLEANING  # little space and nothing to clean: show what takes it
        voci.append(_item("space", "Disk", "Free space on the system disk", "improve" if utile else "ok",
                          f"{s['disk_free_gb']} GB free: enough." if not utile
                          else f"Only {s['disk_free_gb']} GB free ({s['disk_free_pct']}%)." if recuperabili is None or not pulibile
                          else f"{s['disk_free_gb']} GB free, {round(recuperabili / GB, 1)} GB of temporary files to remove.",
                          "An SSD that is almost full writes more slowly, and Windows needs room for updates and the page file.",
                          ["cleanup.temp"] if utile and pulibile else [], pagina="cleanup" if pulibile else "storage"))

    spento = s["trim_off"] == 1
    voci.append(_item("trim", "Disk", "Keep the SSD fast (TRIM)", "improve" if spento else "ok", "TRIM is off." if spento else "TRIM is on.",
                      "Without TRIM an SSD does not know which blocks are free, and writing gets slower month after month.",
                      ["storage.trim_enable"] if spento else []))

    massimo = s["cpu_max_pct"]
    limitato = isinstance(massimo, int) and 0 < massimo < 100
    risparmio = s["power_plan"] == POWER_SAVER
    if limitato:
        dettaglio = f"The power plan stops the processor at {massimo}% of its speed."
    elif risparmio:
        dettaglio = "The Power saver plan is active."
    else:
        dettaglio = "The power plan lets the processor reach full speed."
    voci.append(_item("power", "Processor", "Full speed for the processor", "improve" if limitato or risparmio else "ok" if s["power_plan"] else "unknown",
                      dettaglio if s["power_plan"] or limitato else "The power plan cannot be read.",
                      "Power saving plans keep the processor slow even when you are working.",
                      ["performance.power_high"] if limitato or risparmio else [], alto=bool(s["laptop"]), pagina="performance"))

    registra = s["game_dvr"] != 0 or s["game_capture"] == 1
    voci.append(_item("games", "Games", "No recording while you play", "improve" if registra else "ok",
                      "Windows is ready to record games in the background." if registra else "Game recording is off.",
                      "Recording takes graphics card and disk time from the game. Clips with the Game Bar stop working.",
                      ["performance.game_dvr_off"] if registra else [], pagina="performance"))

    if not s["edge"]:
        voci.append(_item("edge", "Memory", "Edge only when you open it", "ok", "Edge is not installed.", "Edge loads itself at sign-in and stays on after you close it."))
    else:
        resta = s["edge_preload"] != 0 or s["edge_background"] != 0
        voci.append(_item("edge", "Memory", "Edge only when you open it", "improve" if resta else "ok",
                          "Edge may load itself at sign-in and stay on after you close it." if resta else "Edge starts only when you open it.",
                          "Edge loads itself at sign-in and stays on after you close it.", ["startup.edge_boost_off"] if resta else []))

    # Nothing set means the Windows default: the PCs of the same network only.
    modo = next((m for m in (s["delivery_policy"], s["delivery_choice"], s["delivery_mode"]) if m is not None), 1)
    carica = modo in (2, 3)
    voci.append(_item("uploads", "Network", "No update uploads to strangers", "improve" if carica else "ok",
                      "Windows sends updates to other PCs on the internet." if carica else "Updates are shared at most with your own network.",
                      "Sharing updates over the internet uses your upload bandwidth, the one video calls and games need.",
                      ["updates.delivery_lan_only"] if carica and s["delivery_policy"] is None else [], pagina="network"))

    pagine = s["pagefile"]
    if isinstance(pagine, str):  # one drive only: a plain text value instead of a list
        pagine = [pagine]
    elenco = [str(p) for p in pagine if str(p).strip()] if isinstance(pagine, (list, tuple)) else None
    automatico = elenco is not None and any(p.startswith("?:") for p in elenco)
    if elenco is None:
        stato, dettaglio = "unknown", "The page file cannot be read."
    elif not elenco:
        stato, dettaglio = "improve", "There is no page file: programs close when memory runs out."
    elif automatico:
        stato, dettaglio = "ok", "Windows manages the page file."
    else:
        stato, dettaglio = "improve", "The page file has a fixed size."
    voci.append(_item("pagefile", "Memory", "Page file managed by Windows", stato, dettaglio,
                      "With no page file, or one too small, programs crash or freeze when memory fills up. Applies after a restart.",
                      ["storage.pagefile_auto"] if stato == "improve" else []))
    return voci


# The area each check is about, the one of its tool (2.28.1): who does not see an area is not told of its checks.
AREA = {"processes": "performance", "services": "services", "startup": "startup", "space": "cleanup", "trim": "storage", "power": "performance", "games": "performance",
        "edge": "startup", "uploads": "updates", "pagefile": "storage"}


def for_areas(dati: dict, see: Callable[[str], bool]) -> dict:
    """An analysis with only the checks and the figures of the areas a user sees."""
    nascosti = {k for k in ("processes", "startup") if not see(AREA[k])}
    return dict(dati, items=[v for v in dati["items"] if see(AREA[v["id"]])], metrics={k: None if k in nascosti else v for k, v in dati["metrics"].items()})


def analyze(processi: Optional[dict], servizi: Optional[dict], recuperabili: Optional[int], stato: Optional[dict] = None) -> dict:
    s = stato if stato is not None else read_state()
    voci = items(s, processi, servizi, recuperabili)
    return {"items": voci, "metrics": {"processes": (processi or {}).get("processes"), "memory_free_gb": s["memory_free_gb"],
                                       "memory_total_gb": s["memory_total_gb"], "disk_free_gb": s["disk_free_gb"], "startup": len(s["startup"])}}
