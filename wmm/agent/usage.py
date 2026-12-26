"""How long the PC and its programs are used, and by whom (2.23).

Three readings, because each one tells something else:
- `Meter`, off until somebody turns it on: every 30 seconds, who has the screen unlocked and which program is in front.
  Only the name of the program is kept, never the title of a window or a web address. It stops counting after five
  minutes without mouse and keyboard, unless something fills the screen (a film, a game with a controller).
- `front`: the time in front that Windows itself counts for the programs opened from Start or from the taskbar.
- `days`: when the PC was on and who was signed in, from the event log."""
from __future__ import annotations

import ctypes
import os
import re
import sqlite3
import threading
import time
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import crashes, processes, traffic

STEP, KEEP_DAYS, AWAY = 30, 90, 300
PERIODS = (1, 7, 30)
SCHEMA = """
CREATE TABLE IF NOT EXISTS use (day TEXT, person TEXT, program TEXT, seconds INTEGER, PRIMARY KEY (day, person, program)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


# ---------- who and what, now ----------

class _Session(ctypes.Structure):  # WTS_SESSION_INFOW
    _fields_ = [("id", wintypes.DWORD), ("station", wintypes.LPWSTR), ("state", ctypes.c_int)]


class _Input(ctypes.Structure):  # LASTINPUTINFO
    _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]


def _wts():
    w = ctypes.WinDLL("wtsapi32", use_last_error=True)
    w.WTSEnumerateSessionsW.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    w.WTSQuerySessionInformationW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    return w


def people() -> List[Tuple[int, str]]:
    """(session, person) of who has the desktop in front and not locked: at the PC, or from another one with Remote Desktop."""
    w = _wts()
    lista, quante = ctypes.POINTER(_Session)(), wintypes.DWORD()
    if not w.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(lista), ctypes.byref(quante)):
        return []
    fuori = []
    try:
        for i in range(quante.value):
            if lista[i].state != 0:  # WTSActive
                continue
            p, n = ctypes.c_void_p(), wintypes.DWORD()
            if not w.WTSQuerySessionInformationW(None, lista[i].id, 25, ctypes.byref(p), ctypes.byref(n)):  # WTSSessionInfoEx
                continue
            try:
                dati = ctypes.string_at(p.value or 0, n.value)
            finally:
                w.WTSFreeMemory(p)
            # After the level (8 bytes): session, state, lock (0 = locked), station[33], person[21].
            bloccata = int.from_bytes(dati[16:20], "little") == 0
            persona = dati[20 + 66:20 + 66 + 42].decode("utf-16-le", "replace").split("\0")[0]
            if persona and not bloccata:
                fuori.append((lista[i].id, persona))
    finally:
        w.WTSFreeMemory(lista)
    return fuori


def idle_seconds() -> float:
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    v = _Input(ctypes.sizeof(_Input), 0)
    k.GetTickCount.restype = wintypes.DWORD
    return ((k.GetTickCount() - v.tick) & 0xFFFFFFFF) / 1000 if u.GetLastInputInfo(ctypes.byref(v)) else 0.0


def full_screen() -> bool:
    """A film, a game or a presentation fills the screen."""
    stato = ctypes.c_int()
    return ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(stato)) == 0 and stato.value in (2, 3, 4)


def in_front() -> str:
    """The file of the program whose window is in front."""
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    finestra, pid = u.GetForegroundWindow(), wintypes.DWORD()
    if not finestra:
        return ""
    u.GetWindowThreadProcessId(finestra, ctypes.byref(pid))
    percorso = processes.image_path(pid.value)
    if os.path.basename(percorso).lower() != "applicationframehost.exe":
        return percorso
    dentro: List[str] = []  # the frame of a Store app: the app itself is the owner of a window inside it
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def guarda(figlia, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(figlia, ctypes.byref(p))
        if p.value != pid.value:
            dentro.append(processes.image_path(p.value))
        return not dentro
    u.EnumChildWindows.argtypes = [wintypes.HWND, tipo, wintypes.LPARAM]
    u.EnumChildWindows(finestra, tipo(guarda), 0)
    return next((x for x in dentro if x), "")


def now() -> dict:
    """{session of this console, who is there, the program in front (only in this session), whether somebody is using it}."""
    mia = wintypes.DWORD()
    ctypes.WinDLL("kernel32").ProcessIdToSessionId(os.getpid(), ctypes.byref(mia))
    chi = people()
    qui = any(s == mia.value for s, _ in chi)
    return {"session": mia.value, "people": chi, "program": in_front() if qui else "", "present": qui and (idle_seconds() < AWAY or full_screen())}


_NAMES: Dict[str, str] = {}


def program_name(percorso: str) -> str:
    """The name to show for a program; the path is not kept (it can hold the name of a person)."""
    chiave = percorso.lower()
    if chiave not in _NAMES:
        pacchetto = re.search(r"\\WindowsApps\\([^\\_]+)_[^\\]*_(\w{13})\\", percorso, re.I)
        nome = ""
        if pacchetto:
            famiglia = f"{pacchetto[1]}_{pacchetto[2]}"
            nome = traffic.store_names([famiglia]).get(famiglia, "")
        try:
            nome = nome or traffic.description(percorso)
        except OSError:
            pass
        if len(_NAMES) > 2000:
            _NAMES.clear()
        _NAMES[chiave] = (nome or os.path.splitext(os.path.basename(percorso))[0])[:80]
    return _NAMES[chiave]


class Meter:
    """Counts while it is on. `probe` and `clock` are replaced in the tests."""

    def __init__(self, data_dir: Path, probe: Callable[[], dict] = now, name: Callable[[str], str] = program_name, clock: Callable[[], float] = time.time):
        self.path, self._probe, self._name, self.clock = Path(data_dir) / "usage.db", probe, name, clock
        self._lock = threading.RLock()
        self._waiting: Dict[Tuple[str, str, str], int] = {}
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.error = ""

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.executescript(SCHEMA)
        return db

    def _meta(self, chiave: str) -> str:
        if not self.path.is_file():
            return ""
        db = self._db()
        try:
            riga = db.execute("SELECT v FROM meta WHERE k = ?", (chiave,)).fetchone()
            return riga[0] if riga else ""
        finally:
            db.close()

    def enabled(self) -> bool:
        return bool(self._meta("since"))

    def turn(self, acceso: bool) -> None:
        with self._lock:
            if not acceso:
                self._stop.set()
                self.flush()
            db = self._db()
            try:
                with db:
                    if acceso:
                        db.execute("INSERT OR IGNORE INTO meta VALUES ('since', ?)", (datetime.fromtimestamp(self.clock()).isoformat(timespec="seconds"),))
                    else:
                        db.execute("DELETE FROM meta WHERE k = 'since'")
            finally:
                db.close()
        if acceso:
            self.start()

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive() and not self._stop.is_set():
                return
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), name="wmm-usage", daemon=True)
            self._thread.start()

    def _run(self, ferma: threading.Event) -> None:
        giri = 0
        while not ferma.wait(STEP):
            try:
                self.sample()
                giri += 1
                if giri % 10 == 0:
                    self.flush()
                self.error = ""
            except Exception as e:  # noqa: BLE001 - it goes on at the next turn, and the page shows why
                self.error = str(e)[:200]

    def sample(self) -> None:
        """Adds one step to the people at the PC and to the program in front."""
        s = self._probe()
        giorno = datetime.fromtimestamp(self.clock()).strftime("%Y-%m-%d")
        for sessione, persona in s["people"]:
            mia = sessione == s["session"]
            if mia and not s["present"]:
                continue
            chiavi = [(giorno, persona, "")]
            if mia and s["program"]:
                chiavi.append((giorno, persona, self._name(s["program"])))
            with self._lock:
                for c in chiavi:
                    self._waiting[c] = self._waiting.get(c, 0) + STEP

    def flush(self) -> None:
        with self._lock:
            if not self._waiting:
                return
            db = self._db()
            try:
                with db:
                    db.executemany("INSERT INTO use VALUES (?, ?, ?, ?) ON CONFLICT (day, person, program) DO UPDATE SET seconds = seconds + excluded.seconds", [(*k, v) for k, v in self._waiting.items()])
                    db.execute("DELETE FROM use WHERE day < ?", (self._day(KEEP_DAYS),))
                self._waiting.clear()
            finally:
                db.close()

    def _day(self, fa: int) -> str:
        return (datetime.fromtimestamp(self.clock()) - timedelta(days=fa)).strftime("%Y-%m-%d")

    def view(self, giorni: int) -> dict:
        """The people of the last `giorni` days, who used the PC most first, with their days and programs."""
        da = self._meta("since")
        chi: Dict[str, dict] = {}
        self.flush()
        if self.path.is_file():
            db = self._db()
            try:
                for giorno, persona, programma, secondi in db.execute("SELECT day, person, program, seconds FROM use WHERE day >= ? ORDER BY day", (self._day(giorni - 1),)):
                    p = chi.setdefault(persona, {"name": persona, "seconds": 0, "days": {}, "programs": {}})
                    if programma:
                        p["programs"][programma] = p["programs"].get(programma, 0) + secondi
                    else:
                        p["seconds"] += secondi
                        p["days"][giorno] = secondi
            finally:
                db.close()
        ordine = [self._day(n) for n in range(giorni - 1, -1, -1)]
        return {"since": da, "enabled": bool(da), "error": self.error, "days": ordine, "people": [
            dict(p, days=[p["days"].get(g, 0) for g in ordine], programs=[{"name": n, "seconds": s} for n, s in sorted(p["programs"].items(), key=lambda x: -x[1])[:30]])
            for p in sorted(chi.values(), key=lambda p: -p["seconds"])]}

    def erase(self) -> None:
        with self._lock:
            self._waiting.clear()
            if self.path.is_file():
                db = self._db()
                try:
                    with db:
                        db.execute("DELETE FROM use")
                    db.execute("VACUUM")
                finally:
                    db.close()


# ---------- what Windows already knows ----------

SCRIPT = r"""
$from = (Get-Date).AddDays(-__DAYS__)
$want = @{ 'Microsoft-Windows-Winlogon' = @{7001='in'; 7002='out'}; 'EventLog' = @{6005='on'; 6006='off'}; 'Microsoft-Windows-Kernel-General' = @{12='on'; 13='off'}
  'Microsoft-Windows-Kernel-Power' = @{42='sleep'; 107='wake'; 506='sleep'; 507='wake'} }
$list = @(); $sids = @{}
$events = @(Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$from; Id=7001,7002,6005,6006,12,13,42,107,506,507} -ErrorAction SilentlyContinue |
  Where-Object { $want.ContainsKey($_.ProviderName) -and $want[$_.ProviderName].ContainsKey([int]$_.Id) } | Sort-Object TimeCreated)
$before = ''
foreach ($e in $events) {
  $k = $want[$e.ProviderName][[int]$e.Id]; $sid = ''
  if ($k -eq 'in' -or $k -eq 'out') { $sid = [string]$e.Properties[1].Value; $sids[$sid] = '' }
  if ($k -eq 'on' -and $before -and $before -notin 'on', 'off') {
    # It went off without telling (power cut, blue screen): the last thing written before is when it was still on.
    $t = $e.TimeCreated.ToUniversalTime().ToString('o')
    $last = Get-WinEvent -LogName System -FilterXPath "*[System[TimeCreated[@SystemTime<'$t']]]" -MaxEvents 1 -ErrorAction SilentlyContinue
    if ($last) { $list += ,@($last.TimeCreated.ToString('s'), 'off', '') }
  }
  $list += ,@($e.TimeCreated.ToString('s'), $k, $sid)
  $before = $k
}
foreach ($s in @($sids.Keys)) { try { $sids[$s] = (New-Object Security.Principal.SecurityIdentifier $s).Translate([Security.Principal.NTAccount]).Value.Split('\')[-1] } catch { $sids[$s] = $s } }
$apps = @{}
foreach ($a in @(Get-StartApps -ErrorAction SilentlyContinue)) { $apps[[string]$a.AppID] = [string]$a.Name }
@{ events = @($list); people = $sids; apps = $apps } | ConvertTo-Json -Depth 4 -Compress
"""


def days(eventi: List[list], nomi: Dict[str, str], adesso: datetime, quanti: int) -> List[dict]:
    """[{day, seconds on, [[from, to]] in minutes of the day, {person: seconds signed in}}], today first. Sleep does not count."""
    primo = (adesso - timedelta(days=quanti - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    fuori: Dict[str, dict] = {(primo + timedelta(days=n)).strftime("%Y-%m-%d"): {"seconds": 0, "spans": [], "people": {}} for n in range(quanti)}

    def aggiungi(da: datetime, a: datetime, persona: str = "") -> None:
        da = max(da, primo)
        while da < a:
            fine = min(a, (da + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0))
            g, s = fuori[da.strftime("%Y-%m-%d")], int((fine - da).total_seconds())
            if persona:
                g["people"][persona] = g["people"].get(persona, 0) + s
            else:
                g["seconds"] += s
                inizio = da.hour * 60 + da.minute
                g["spans"].append([inizio, min(1440, inizio + max(1, round(s / 60)))])
            da = fine
    acceso: Optional[datetime] = None
    dentro: Dict[str, datetime] = {}
    sospesi: List[str] = []
    primo_evento = True
    for quando, cosa, sid in eventi:
        t = datetime.fromisoformat(quando)
        if primo_evento and cosa in ("off", "sleep", "out"):  # it was already on when the period began
            acceso = primo
            if sid:
                dentro[sid] = primo
        primo_evento = False
        if cosa in ("on", "wake"):
            acceso = acceso or t
            if cosa == "wake":
                dentro.update({s: t for s in sospesi if s not in dentro})
            sospesi = []
        elif cosa in ("off", "sleep"):
            if acceso:
                aggiungi(acceso, t)
            for s, da in dentro.items():
                aggiungi(da, t, nomi.get(s) or s)
            sospesi = list(dentro) if cosa == "sleep" else []
            acceso, dentro = None, {}
        elif cosa == "in":
            acceso = acceso or t
            dentro.setdefault(sid, t)
        elif cosa == "out" and sid in dentro:
            aggiungi(dentro.pop(sid), t, nomi.get(sid) or sid)
    if acceso or primo_evento:  # still on; without any event at all it was never off
        aggiungi(acceso or primo, adesso)
    for s, da in dentro.items():
        aggiungi(da, adesso, nomi.get(s) or s)
    return [dict(v, day=g) for g, v in sorted(fuori.items(), reverse=True)]


def counters(chiave: Any = None) -> List[Tuple[str, int, int, str]]:
    """[(what was opened, times, milliseconds in front, last day)] of this person, as Windows counts them."""
    import winreg

    from . import apps
    fuori = []
    try:
        with winreg.OpenKey(chiave or winreg.HKEY_CURRENT_USER, apps.USERASSIST_KEY) as k:
            gruppi = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
            for g in gruppi:
                try:
                    with winreg.OpenKey(k, g + r"\Count") as c:
                        for i in range(winreg.QueryInfoKey(c)[1]):
                            nome, dato, _ = winreg.EnumValue(c, i)
                            if isinstance(dato, bytes) and len(dato) >= 68:
                                fuori.append((apps.codecs.decode(nome, "rot13"), int.from_bytes(dato[4:8], "little"), int.from_bytes(dato[12:16], "little"),
                                              apps.filetime_date(int.from_bytes(dato[60:68], "little")) or ""))
                except OSError:
                    continue
    except OSError:
        pass
    return fuori


def front(voci: List[Tuple[str, int, int, str]], nomi: Dict[str, str]) -> List[dict]:
    """One row per program with at least a minute in front, with the name that Start shows."""
    noti = {k.lower(): v for k, v in nomi.items()}
    righe: Dict[str, dict] = {}
    for ident, volte, ms, ultimo in voci:
        if ms < 60_000 or ident.lower().endswith(".lnk") or ident.startswith("UEME_") or re.search(r"^Microsoft\.Windows\.(Explorer|Shell)|MicrosoftWindows\.Client|ShellExperienceHost|LockApp", ident):
            continue
        nome = noti.get(ident.lower()) or re.sub(r"\.exe$", "", ident.split("!")[0].split("\\")[-1].split("_")[0], flags=re.I)
        if nome == ident.split("!")[0].split("_")[0] and "." in nome:  # Chrome.UserData.Profile1, com.squirrel.Discord.Discord
            pezzi = [p for p in nome.split(".") if p.lower() not in ("com", "org", "net", "squirrel", "userdata") and not re.fullmatch(r"(?i)profile ?\d*|default", p)]
            nome = pezzi[-1] if pezzi else nome
        r = righe.setdefault(nome.lower(), {"name": nome[:80], "seconds": 0, "last": ""})
        r["seconds"] += ms // 1000
        r["last"] = max(r["last"], ultimo)
    return sorted(righe.values(), key=lambda r: -r["seconds"])[:30]


def history(quanti: int = 14, runner: Optional[Callable[[], str]] = None, letti: Callable[[], List[Tuple[str, int, int, str]]] = counters, adesso: Optional[datetime] = None) -> dict:
    d = crashes.run_json(SCRIPT.replace("__DAYS__", str(int(quanti))), runner)
    if not d:
        return {"days": [], "programs": front(letti(), {}), "error": "The event log could not be read."}
    eventi = [e for e in d.get("events") or [] if isinstance(e, list) and len(e) == 3]
    return {"days": days(eventi, d.get("people") or {}, adesso or datetime.now(), quanti), "programs": front(letti(), d.get("apps") or {}), "error": ""}

