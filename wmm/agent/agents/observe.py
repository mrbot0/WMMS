"""What is true on this PC now, and the proposals that follow from it. Everything here only reads.

Three kinds of reading: the facts of an area (from its scan, plus a few sizes and settings the scan does not have), the
checks of single fixes (the same that judge them after they ran), and the conditions of this moment (somebody in a call,
Windows Update at work). What cannot be read is None, and None never becomes a proposal nor lets an action start."""
from __future__ import annotations

import ctypes
import os
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .. import consent, inventory, profiles, usage, verify
from .playbook import FACTS, TESTS, Book, Entry

TRIED_HOURS = 72        # a repair done before counts as the first step for this long
UPDATE_MINUTES = 10     # files of Windows Update written since: it is downloading or installing
CHECKS_TOGETHER = 6     # PowerShell processes open at the same time for the checks
NEVER = 100_000         # days, for "it was never done"
INSTALLERS = {"tiworker.exe", "trustedinstaller.exe"}
SERVICING = r"%SystemRoot%\SoftwareDistribution\Download"
UNREADABLE = {"", "Defender unavailable"}
# Settings and files of the person signed in: the background agent, which is SYSTEM, would read and change its own.
PERSONAL = frozenset({"storage.thumbnails", "storage.clear_ie_cache", "storage.browser_cache", "storage.storage_sense", "security.show_extensions",
                      "security.disable_advertising_id", "security.clear_recent_items", "cleanup.chat_music_caches", "cleanup.dev_caches", "cleanup.editor_caches", "cleanup.game_launcher_caches",
                      "cleanup.recycle_bin", "cleanup.teams_cache", "cleanup.user_crash_dumps", "integrity.store_reset", "performance.background_off", "performance.close_unused",
                      "performance.game_dvr_off", "performance.game_mode_on", "performance.transparency_off", "performance.visual_best", "services.restart_text_input", "startup.optimize",
                      "startup.reset_notifications", "updates.winget_source_reset", "updates.winget_upgrade"})
LOGS = (("CBS", "*.log"), ("CBS", "*.cab"), ("DISM", "*.log"), ("MoSetup", "*.log"), ("WindowsUpdate", "*.etl"))  # as tools.clean_windows_logs
SHARED = (r"%SystemRoot%\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache", r"%SystemRoot%\SoftwareDistribution\DeliveryOptimization")
UPGRADES = tuple(rf"%SystemDrive%\{c}" for c in ("$WINDOWS.~BT", "$Windows.~WS", "$GetCurrent", "ESD", "Windows10Upgrade"))  # as SCRIPT_UPGRADE_LEFTOVERS
GPU_INSTALLERS = (r"%SystemDrive%\NVIDIA", r"%SystemDrive%\AMD")
STUCK_PRINT_HOURS = 1
IE_CACHE = (r"%LOCALAPPDATA%\Microsoft\Windows\INetCache\IE", r"%LOCALAPPDATA%\Microsoft\Windows\INetCache\Low\IE")
MB = 1024 ** 2
MEASURE_SECONDS = 8     # for the size of one kind of files: hundreds of thousands of small ones take minutes on a cold disk


class AtLeast(int):
    """A size counted only in part, because the time was over: there is that much, and more."""


@dataclass(frozen=True)
class Proposal:
    action_id: str
    agent: str
    entry: Entry
    why: str                                        # in English, with its figures
    template: str = ""                              # the same with {names}, to be translated; empty when it is the reason of an advice
    values: Dict[str, str] = field(default_factory=dict)


# ---------- facts ----------

def _megabytes(cartelle: Iterable[Tuple[str, Optional[str]]], older_than: Optional[float] = None) -> int:
    from ..tools import _files
    fine, totale = time.monotonic() + MEASURE_SECONDS, 0
    for cartella, modello in cartelle:
        dove = os.path.expandvars(cartella)
        for _, peso in _files(dove, modello, older_than, ()) if os.path.isdir(dove) else ():
            totale += peso
            if time.monotonic() > fine:
                return AtLeast(round(totale / MB))
    return round(totale / MB)


def measure(area: str) -> dict:
    """The readings of an area that its scan does not have."""
    if area == "storage":
        try:
            ibernazione: Optional[float] = round(os.stat(os.path.expandvars(r"%SystemDrive%\hiberfil.sys")).st_size / 1024 ** 3, 1)
        except OSError:
            ibernazione = None
        return {"delivery_mb": _megabytes([(c, None) for c in SHARED]), "ie_cache_mb": _megabytes([(c, None) for c in IE_CACHE]), "hiberfile_gb": ibernazione, "upgrade_gb": round(_megabytes([(c, None) for c in UPGRADES]) / 1024, 1),
                "windows_logs_mb": _megabytes([(rf"%SystemRoot%\Logs\{c}", p) for c, p in LOGS], time.time() - 7 * 86400)}
    if area == "security":
        aiuto = inventory._reg("HKLM", r"SYSTEM\CurrentControlSet\Control\Remote Assistance", "fAllowToGetHelp")
        prima = inventory._reg("HKLM", r"SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp", "UserAuthentication")
        return {"remote_help_on": aiuto == 1, "no_password_first": prima == 0}
    if area == "cleanup":
        from .. import tools
        return {nome: _megabytes([(c, None) for c in cartelle]) for nome, cartelle in (
            ("crash_dumps_mb", tools.USER_CRASH_DUMPS), ("gpu_installers_mb", GPU_INSTALLERS), ("dev_cache_mb", tools.DEV_CACHES), ("chat_cache_mb", tools.CHAT_MUSIC_CACHES),
            ("launcher_cache_mb", tools.GAME_LAUNCHER_CACHES), ("editor_cache_mb", tools.EDITOR_CACHES), ("teams_cache_mb", tools.TEAMS_CACHES))}
    if area == "integrity":
        return {"drive_state": verify.read(verify.DRIVE_STATE)}
    if area == "services":
        return {"old_print_jobs": _old_print_jobs()}
    if area == "performance":
        precarica = inventory._reg("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters", "EnablePrefetcher")
        gioco = inventory._reg("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled")
        nomi = inventory._reg("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "HideFileExt")
        return {"prefetch_off": precarica == 0, "game_mode_off": gioco == 0, "extensions_hidden": nomi != 0}
    return {}


def _old_print_jobs() -> Optional[int]:
    """Documents that have been waiting for a printer too long; None when the queue cannot be read (the print service is stopped)."""
    from .. import printers
    limite = datetime.now().astimezone() - timedelta(hours=STUCK_PRINT_HOURS)
    try:
        date = [datetime.fromisoformat(j["date"]) for p in printers.listing(titles=False) for j in p["jobs"] if j["date"] and not p["paused"]]
    except (printers.PrinterError, OSError, ValueError):
        return None
    return sum(d < limite for d in date)


def facts(area: str, data: dict, extra: dict, admin: bool = True) -> dict:
    """The names a playbook may use, each with its value or None. `data` is the last scan, `extra` what measure() read."""
    leggi = {"storage": _storage, "network": _network, "security": _security, "cleanup": _cleanup, "integrity": _integrity, "services": _services, "performance": _performance}.get(area)
    return leggi(data, extra, admin) if leggi else {}


def _storage(data: dict, extra: dict, admin: bool) -> dict:
    lettera = os.environ.get("SystemDrive", "C:")[:1].upper()
    disco: dict = next((v for v in data.get("volumes") or [] if str(v.get("letter") or "")[:1].upper() == lettera), {})
    libero, totale = disco.get("free_gb"), disco.get("total_gb")
    tipi = [str(d.get("media") or "") for d in data.get("disks") or []]
    ombra = next((s for s in data.get("shadow") or [] if str(s.get("volume") or "")[:1].upper() == lettera), None)
    vecchio = data.get("windows_old_bytes")
    return {"free_percent": round(100 * libero / totale) if totale and libero is not None else None, "disk_gb": round(totale) if totale else None,
            "has_ssd": any("SSD" in t.upper() or "NVME" in t.upper() for t in tipi) if any(tipi) else None,
            "delivery_mb": extra.get("delivery_mb") if admin else None, "windows_logs_mb": extra.get("windows_logs_mb"), "ie_cache_mb": extra.get("ie_cache_mb"),
            "windows_old_gb": None if vecchio is None else round(vecchio / 1024 ** 3, 1), "restore_gb": (ombra or {}).get("used_gb"), "hiberfile_gb": extra.get("hiberfile_gb"),
            "upgrade_gb": extra.get("upgrade_gb") if admin else None}


def _cleanup(data: dict, extra: dict, admin: bool) -> dict:
    return {n: extra.get(n) for n in FACTS["cleanup"]}


def _integrity(data: dict, extra: dict, admin: bool) -> dict:
    guai, ultimo = data.get("stability") or {}, (data.get("checks") or {}).get("integrity.disk_scan") or {}
    # Without administrator rights the check cannot run at all, and ends with an error too.
    fallito, segnato = ultimo.get("status") == "error" if admin and ultimo else None, str(extra.get("drive_state") or "")
    da_riparare = True if fallito or "Fix Needed" in segnato or "Repair Needed" in segnato else False if segnato == "OK" else fallito
    return {"disk_errors": guai.get("disk_errors"), "hardware_errors": guai.get("whea"), "disk_to_repair": da_riparare}


def _services(data: dict, extra: dict, admin: bool) -> dict:
    noti = {s.get("name"): s for s in data.get("all") or []}
    ricerca, stampa = noti.get("WSearch"), noti.get("Spooler")
    return {"search_auto": None if not ricerca else str(ricerca.get("start")).endswith("auto"),
            "spooler_stopped": None if not stampa else str(stampa.get("start")).endswith("auto") and stampa.get("state") == "Stopped", "old_print_jobs": extra.get("old_print_jobs")}


def _performance(data: dict, extra: dict, admin: bool) -> dict:
    piano = (data.get("power") or {}).get("plan")
    return {"prefetch_off": extra.get("prefetch_off"), "power_saver": None if piano in (None, "unknown") else piano == "saver", "game_mode_off": extra.get("game_mode_off"), "extensions_hidden": extra.get("extensions_hidden")}


def _network(data: dict, extra: dict, admin: bool) -> dict:
    schede, prove = data.get("adapters") or [], data.get("targets") or []
    fuori = [t for t in prove if t.get("name") != "Router"]
    risponde = any((t.get("lost") or 0) < (t.get("sent") or 0) for t in fuori)
    nomi = data.get("dns_ok") if "dns_ok" in data and schede else None
    # No answer to the ping but names are found: a network can block the ping, so nobody knows.
    internet = None if not fuori else True if risponde else False if nomi is False else None
    return {"connected": any(s.get("status") == "Up" for s in schede) if schede else None, "internet_ok": internet, "dns_ok": nomi,
            "has_wifi": any("802.11" in str(s.get("media") or "") for s in schede) if schede else None}


def _security(data: dict, extra: dict, admin: bool) -> dict:
    difesa = data.get("defender") or {}
    modo = str(difesa.get("mode") or "Normal").lower()
    acceso = None if difesa.get("antivirus") is None else bool(difesa["antivirus"]) and modo.startswith("normal")
    completa = difesa.get("full_scan_age_days")
    ripristino = data.get("restore_enabled")
    return {"defender_on": acceso, "restore_off": None if ripristino is None or not admin else not ripristino,
            "full_scan_days": (NEVER if completa is None else completa) if "full_scan_age_days" in difesa else None,
            "remote_help_on": extra.get("remote_help_on"),
            "remote_desktop_open": None if data.get("rdp_enabled") is None or extra.get("no_password_first") is None else data["rdp_enabled"] and extra["no_password_first"]}


def figure(nome: str, valore: Any) -> str:
    """A fact as it is written in a reason."""
    if nome.endswith("_mb"):
        return ("> " if isinstance(valore, AtLeast) else "") + (f"{valore / 1024:.1f} GB" if valore >= 1024 else f"{valore} MB")
    if nome.endswith("_gb"):
        return f"{valore} GB"
    return f"{valore}%" if nome.endswith("_percent") else str(valore)


# ---------- checks ----------

def read_checks(ids: Iterable[str], reader: Optional[Callable[[verify.Check], Optional[str]]] = None) -> Dict[str, Optional[bool]]:
    """{fix: whether what it repairs is fine now}; None when the check could not be read."""
    da_leggere = [a for a in dict.fromkeys(ids) if a in verify.CHECKS and verify.CHECKS[a].ok is not None]
    if not da_leggere:
        return {}
    leggi = reader or verify.read
    domande = {verify.CHECKS[a].script: verify.CHECKS[a] for a in da_leggere}  # different fixes can ask the same thing
    with ThreadPoolExecutor(CHECKS_TOGETHER) as gruppo:
        risposte = dict(zip(domande, gruppo.map(leggi, domande.values())))

    def uno(a: str) -> Optional[bool]:
        valore, ok = risposte[verify.CHECKS[a].script], verify.CHECKS[a].ok
        return None if valore is None or valore.strip() in UNREADABLE or ok is None else bool(ok(valore))
    return {a: uno(a) for a in da_leggere}


# ---------- this moment ----------

class _Power(ctypes.Structure):  # SYSTEM_POWER_STATUS
    _fields_ = [("ac", ctypes.c_ubyte), ("battery", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte), ("life", wintypes.DWORD), ("full", wintypes.DWORD)]


def _call() -> bool:
    usi = consent.uses(list(consent.read_registry(["webcam", "microphone"])), [os.path.normcase(p) for p in consent.apps.running_paths()])
    return any(u["now"] for u in usi)


def _battery() -> bool:
    stato = _Power()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(stato))) and stato.ac == 0


def _offline() -> bool:
    return not ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(wintypes.DWORD()), 0)


def _windows_update() -> bool:
    nomi = profiles.running_names()
    if not nomi:
        raise OSError("the programs running now cannot be read")
    if nomi & INSTALLERS:
        return True
    cartella = os.path.expandvars(SERVICING)
    with os.scandir(cartella) as voci:
        ultimo = max([os.stat(cartella).st_mtime] + [v.stat().st_mtime for v in voci])
    return time.time() - ultimo < UPDATE_MINUTES * 60


def _company() -> bool:
    """The PC belongs to a company: a domain, or an account of work that manages it."""
    import winreg
    nome, tipo = wintypes.LPWSTR(), ctypes.c_int()
    if ctypes.windll.netapi32.NetGetJoinInformation(None, ctypes.byref(nome), ctypes.byref(tipo)) == 0:
        ctypes.windll.netapi32.NetApiBufferFree(nome)
        if tipo.value == 3:  # NetSetupDomainName
            return True
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\CloudDomainJoin\JoinInfo") as k:
            return winreg.QueryInfoKey(k)[0] > 0
    except OSError:
        return False


def _remote() -> bool:
    """Somebody is using this PC from another one."""
    w = usage._wts()
    for sessione, _ in usage.people():
        p, n = ctypes.c_void_p(), wintypes.DWORD()
        if w.WTSQuerySessionInformationW(None, sessione, 16, ctypes.byref(p), ctypes.byref(n)):  # WTSClientProtocolType: 2 is Remote Desktop
            try:
                if ctypes.string_at(p.value or 0, n.value)[:1] == b"\x02":
                    return True
            finally:
                w.WTSFreeMemory(p)
    return False


def as_system() -> bool:
    return os.environ.get("USERNAME", "").endswith("$") or os.path.normcase(os.path.expanduser("~")).endswith("systemprofile")


def _in_use() -> bool:
    """SYSTEM does not see mouse and keyboard: a desktop that is open and not locked counts as used."""
    chi = usage.people()
    return bool(chi) if as_system() else bool(chi) and usage.idle_seconds() < usage.AWAY


def _full_screen() -> bool:
    return bool(usage.people()) if as_system() else usage.full_screen()


READINGS: Dict[str, Callable[[], bool]] = {"call": _call, "full_screen": _full_screen, "in_use": _in_use, "battery": _battery, "offline": _offline,
                                           "windows_update": _windows_update, "company": _company, "remote": _remote}


def conditions() -> Dict[str, Optional[bool]]:
    """What is going on now; None when it cannot be known, which holds an action back like a yes."""
    fuori: Dict[str, Optional[bool]] = {}
    for nome, leggi in READINGS.items():
        try:
            fuori[nome] = bool(leggi())
        except Exception:
            fuori[nome] = None
    return fuori


def idle_minutes() -> float:
    """How long nobody has used the PC; for SYSTEM, long when no desktop is open and not locked."""
    if as_system():
        return 0.0 if usage.people() else 60.0 * 24
    return usage.idle_seconds() / 60


# ---------- proposals ----------

def _when(run: dict) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(run.get("finished") or run.get("started") or "")
    except ValueError:
        return None


def ran_since(runs: Dict[str, dict], action_id: str, ore: float, adesso: datetime) -> bool:
    """That fix really ran here in the last hours, and nobody took it back."""
    r = runs.get(action_id)
    quando = _when(r) if r and r.get("status") in ("ok", "warning", "error") and not r.get("undone") else None
    return bool(quando) and adesso - quando < timedelta(hours=ore)  # type: ignore[operator]


def proposals(book: Book, fatti: dict, advice: Dict[str, str], checks: Dict[str, Optional[bool]], runs: Dict[str, dict], adesso: datetime,
              personal: bool = True, rest: Optional[Dict[str, int]] = None) -> List[Proposal]:
    """The entries whose conditions are all true. `advice` is {recommendation: reason}; `runs` the last run of each fix; `rest` how many
    times longer than its playbook says an action waits, because it brought nothing."""
    fuori = []
    for a, voce in book.entries.items():
        if (a in PERSONAL and not personal) or ran_since(runs, a, voce.every_hours * (rest or {}).get(a, 1), adesso):
            continue
        if not all(_true(c, a, fatti, advice, checks, runs, adesso) for c in voce.when):
            continue
        if voce.because:
            valori = {k: figure(k, v) for k, v in fatti.items() if v is not None and "{" + k + "}" in voce.because}
            fuori.append(Proposal(a, book.agent, voce, voce.because.format(**valori), voce.because, valori))
        else:
            fuori.append(Proposal(a, book.agent, voce, advice[voce.advice]))
    return fuori


def _true(c: dict, action_id: str, fatti: dict, advice: Dict[str, str], checks: Dict[str, Optional[bool]], runs: Dict[str, dict], adesso: datetime) -> bool:
    if "advice" in c:
        return c["advice"] in advice
    if "check" in c:
        return checks.get(action_id) is False
    if "tried" in c:
        return any(ran_since(runs, a, TRIED_HOURS, adesso) for a in c["tried"])
    if "failed" in c:
        return any(runs.get(a, {}).get("status") == "error" and ran_since(runs, a, TRIED_HOURS, adesso) for a in c["failed"])
    prova = next(k for k in c if k != "fact")
    valore = fatti.get(c["fact"])
    return valore is not None and TESTS[prova](valore, c[prova])
