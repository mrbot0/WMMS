"""The icon next to the clock (2.24): how the PC is at a glance, and the few things worth a click without opening the page.

Only standard library: a hidden window of our own and Shell_NotifyIcon. It lives in the console the person opened; the
background agent works as SYSTEM and has no desktop. With accounts on the menu only opens the console: whoever sits at
the PC still has to sign in there, and a menu that ran tools would go around the roles.

`status()` and `do(command)` come from wmm/server/routes224.py; this file only draws and listens."""
from __future__ import annotations

import ctypes
import os
import struct
import threading
from ctypes import wintypes
from typing import Any, Callable, Dict, List, Optional, Tuple

WM_DESTROY, WM_CLOSE, WM_TIMER, WM_NULL, WM_CONTEXTMENU, WM_APP = 0x2, 0x10, 0x113, 0x0, 0x7B, 0x8000
WM_ICON, WM_BALLOON = WM_APP + 1, WM_APP + 2
NIN_SELECT, NIN_KEYSELECT, NIN_BALLOONUSERCLICK = 0x400, 0x401, 0x405
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETVERSION = 0, 1, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 0x1, 0x2, 0x4, 0x10, 0x80
NIIF_WARNING, NIIF_INFO, NIIF_RESPECT_QUIET_TIME = 0x2, 0x1, 0x80
MF_STRING, MF_GRAYED, MF_CHECKED, MF_POPUP, MF_SEPARATOR = 0x0, 0x1, 0x8, 0x10, 0x800
TPM_RETURNCMD, TPM_RIGHTBUTTON, TPM_BOTTOMALIGN = 0x100, 0x2, 0x20
MB_YESNO, MB_ICONQUESTION, MB_TOPMOST, MB_SETFOREGROUND, MB_DEFBUTTON2, IDYES = 0x4, 0x20, 0x40000, 0x10000, 0x100, 6
EVERY_MS = 3000

COLORS = {"ok": (0x2E, 0xA0, 0x43), "attention": (0xE0, 0x9B, 0x00), "problem": (0xD1, 0x34, 0x38), "busy": (0x38, 0xBD, 0xF8), "unknown": (0x8A, 0x94, 0xA0)}
BLUE, WHITE = (0x0F, 0x6C, 0xBD), (0xFF, 0xFF, 0xFF)

WORDS: Dict[str, Dict[str, str]] = {
    "en": {"open": "Open the console", "tune": "Quick tune-up", "scan": "Check the whole PC", "slow": "Why is the PC slow now?", "profile": "Profile", "game": "Game", "work": "Work",
           "quiet": "Quiet", "none": "None", "hide": "Hide this icon", "stop": "Stop Windows Maintenance Manager",
           "ask": "Stop Windows Maintenance Manager?\n\nScheduled maintenance goes on. To open the console again use its icon in Start.",
           "score": "Health of the PC: {score} of 100", "todo": "{n} things to improve", "todo1": "1 thing to improve", "nothing": "Nothing to improve", "never": "The PC was never checked",
           "busy": "{title}: {percent}%", "busy0": "{title}…", "left": "{time} left", "min": "about {n} min", "secs": "less than a minute",
           "run": "Maintenance", "scanning": "Checking the PC", "list": "Work in progress", "move": "Moving a folder", "stress": "Stress test",
           "done": "Done", "freed": "{size} freed.", "allok": "Everything went well.", "failed": "{n} of {all} did not work: open the console to see why.", "scanned": "The check is over: {score} of 100.",
           "refused": "It could not start: open the console to see why.", "admin": "The console is open without administrator rights: open it and choose Restart as administrator.",
           "reason": "This PC asks for the reason of each change: start it from the page that has just opened.",
           "already": "Something is already running: wait for the end.", "hidden": "To see the icon again: Settings, Start-up.", "profile_on": "Profile on: {name}", "profile_off": "The profile is over: everything is as before."},
    "it": {"open": "Apri la console", "tune": "Messa a punto rapida", "scan": "Controlla tutto il PC", "slow": "Perché il PC è lento adesso?", "profile": "Profilo", "game": "Gioco", "work": "Lavoro",
           "quiet": "Silenzioso", "none": "Nessuno", "hide": "Nascondi questa icona", "stop": "Chiudi Windows Maintenance Manager",
           "ask": "Chiudere Windows Maintenance Manager?\n\nLe manutenzioni pianificate continuano. Per riaprire la console usa la sua icona in Start.",
           "score": "Salute del PC: {score} su 100", "todo": "{n} cose da migliorare", "todo1": "1 cosa da migliorare", "nothing": "Niente da migliorare", "never": "Il PC non è mai stato controllato",
           "busy": "{title}: {percent}%", "busy0": "{title}…", "left": "{time} alla fine", "min": "circa {n} min", "secs": "meno di un minuto",
           "run": "Manutenzione", "scanning": "Controllo del PC", "list": "Lavoro in corso", "move": "Spostamento di una cartella", "stress": "Prova sotto sforzo",
           "done": "Fatto", "freed": "Liberati {size}.", "allok": "È andato tutto bene.", "failed": "{n} su {all} non sono riusciti: apri la console per sapere perché.", "scanned": "Il controllo è finito: {score} su 100.",
           "refused": "Non è partito: apri la console per sapere perché.", "admin": "La console è aperta senza diritti di amministratore: aprila e scegli Riavvia come amministratore.",
           "reason": "Questo PC chiede il motivo di ogni modifica: avviala dalla pagina che si è appena aperta.",
           "already": "C'è già qualcosa in corso: aspetta la fine.", "hidden": "Per rivedere l'icona: Impostazioni, Avvio.", "profile_on": "Profilo attivo: {name}", "profile_off": "Il profilo è finito: tutto è tornato come prima."},
}

Item = Tuple[str, str, int, list]  # command, text, flags, submenu


def language() -> str:
    try:
        return "it" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x10 else "en"
    except (AttributeError, OSError):
        return "en"


# ---------- what it says ----------

def how_long(secondi: Optional[float], w: Dict[str, str]) -> str:
    if secondi is None:
        return ""
    return w["left"].format(time=w["secs"] if secondi < 60 else w["min"].format(n=max(1, round(secondi / 60))))


def lines(s: dict, w: Dict[str, str]) -> List[str]:
    """What the tooltip and the top of the menu say, the most urgent first."""
    fuori = []
    for p in s.get("progress") or []:
        titolo = w.get({"scan": "scanning"}.get(p["kind"], p["kind"]), w["list"])
        fuori.append(w["busy"].format(title=titolo, percent=round(p["percent"])) if p.get("percent") is not None else w["busy0"].format(title=titolo))
        resta = how_long(p.get("left"), w)
        if resta:
            fuori.append(resta)
        break
    if s.get("score") is None:
        fuori.append(w["never"])
    else:
        fuori.append(w["score"].format(score=s["score"]))
        n = s.get("issues") or 0
        fuori.append(w["nothing"] if not n else w["todo1"] if n == 1 else w["todo"].format(n=n))
    return fuori


def look(s: dict) -> str:
    if s.get("progress"):
        return "busy"
    punti = s.get("score")
    return "unknown" if punti is None else "ok" if punti >= 80 else "attention" if punti >= 60 else "problem"


def menu(s: dict, w: Dict[str, str]) -> List[Item]:
    """The entries: what cannot be done now is not offered. With accounts on the console alone decides who may do what."""
    voci: List[Item] = [("", riga, MF_GRAYED, []) for riga in lines(s, w)] + [("", "", MF_SEPARATOR, []), ("open", w["open"], 0, [])]
    if s.get("accounts"):
        return voci
    fermo = MF_GRAYED if s.get("progress") else 0
    if s.get("can_change"):
        voci.append(("tune", w["tune"], fermo, []))
    voci += [("scan", w["scan"], fermo, []), ("slow", w["slow"], 0, [])]
    if s.get("can_change"):
        attivo = s.get("profile") or ""
        voci.append(("", w["profile"], MF_POPUP, [("profile:" + p, w[p], MF_CHECKED if p == attivo else 0, []) for p in ("game", "work", "quiet")]
                     + [("profile:", w["none"], 0 if attivo else MF_CHECKED, [])]))
    voci += [("", "", MF_SEPARATOR, []), ("hide", w["hide"], 0, [])]
    if s.get("can_stop"):
        voci.append(("stop", w["stop"], 0, []))
    return voci


# ---------- the drawing ----------

def picture(size: int, stato: str = "") -> bytes:
    """The icon as Windows keeps it in a resource (a bitmap with its transparency): the four squares, and a dot with the
    state. Without a state it is the icon of the program (tools/make_icon.py)."""
    colore = COLORS.get(stato, COLORS["unknown"])
    prove = 4  # each pixel is the average of 4 x 4 points: round edges without a library

    def punto(x: float, y: float) -> Optional[Tuple[int, int, int]]:
        d = ((x - 0.76) ** 2 + (y - 0.76) ** 2) ** 0.5
        if stato and d <= 0.235:
            return colore
        if stato and d <= 0.30:
            return None  # a ring of nothing around the dot
        r = 0.2
        ax, ay = min(max(x, r), 1 - r), min(max(y, r), 1 - r)
        if (x - ax) ** 2 + (y - ay) ** 2 > r * r:
            return None
        return WHITE if any(a <= x <= a + 0.22 and b <= y <= b + 0.22 for a in (0.24, 0.54) for b in (0.24, 0.54)) else BLUE

    righe = []
    for j in range(size - 1, -1, -1):  # bitmaps are written from the bottom
        riga = bytearray()
        for i in range(size):
            visti = [c for c in (punto((i + (a + 0.5) / prove) / size, (j + (b + 0.5) / prove) / size) for a in range(prove) for b in range(prove)) if c]
            n = len(visti)
            r, g, b = (sum(c[k] for c in visti) // n for k in range(3)) if n else (0, 0, 0)
            riga += bytes((b, g, r, 255 * n // (prove * prove)))
        righe.append(bytes(riga))
    maschera = b"\x00" * (((size + 31) // 32) * 4 * size)
    return struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0) + b"".join(righe) + maschera


class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _IconData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD), ("guidItem", _Guid), ("hBalloonIcon", wintypes.HICON)]


LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM) if os.name == "nt" else None


class _WindowClass(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC or ctypes.c_void_p), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class Shell:
    """The calls to Windows, in one place so that the tests can replace them. Own copies of the libraries: the argument types
    set here do not change the ones the other modules use."""

    def __init__(self) -> None:
        self.u: Any = ctypes.WinDLL("user32", use_last_error=True)
        self.s: Any = ctypes.WinDLL("shell32", use_last_error=True)
        self.k: Any = ctypes.WinDLL("kernel32", use_last_error=True)
        u, h, dw, up = self.u, wintypes.HWND, wintypes.DWORD, ctypes.c_size_t
        chiamate: List[Tuple[Any, Any, List[Any]]] = [
                (self.k.GetModuleHandleW, wintypes.HMODULE, [wintypes.LPCWSTR]),
                (u.RegisterClassW, wintypes.ATOM, [ctypes.POINTER(_WindowClass)]), (u.UnregisterClassW, wintypes.BOOL, [wintypes.LPCWSTR, wintypes.HINSTANCE]),
                (u.CreateWindowExW, h, [dw, wintypes.LPCWSTR, wintypes.LPCWSTR, dw, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, h, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]),
                (u.DefWindowProcW, LRESULT, [h, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]), (u.DestroyWindow, wintypes.BOOL, [h]),
                (u.PostMessageW, wintypes.BOOL, [h, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]), (u.GetMessageW, ctypes.c_int, [ctypes.POINTER(wintypes.MSG), h, wintypes.UINT, wintypes.UINT]),
                (u.DispatchMessageW, LRESULT, [ctypes.POINTER(wintypes.MSG)]), (u.PostQuitMessage, None, [ctypes.c_int]), (u.RegisterWindowMessageW, wintypes.UINT, [wintypes.LPCWSTR]),
                (u.ChangeWindowMessageFilterEx, wintypes.BOOL, [h, wintypes.UINT, dw, wintypes.LPVOID]), (u.SetTimer, up, [h, up, wintypes.UINT, wintypes.LPVOID]),
                (u.CreateIconFromResourceEx, wintypes.HICON, [ctypes.c_char_p, dw, wintypes.BOOL, dw, ctypes.c_int, ctypes.c_int, wintypes.UINT]), (u.DestroyIcon, wintypes.BOOL, [wintypes.HICON]),
                (u.GetSystemMetrics, ctypes.c_int, [ctypes.c_int]), (u.CreatePopupMenu, wintypes.HMENU, []), (u.DestroyMenu, wintypes.BOOL, [wintypes.HMENU]),
                (u.AppendMenuW, wintypes.BOOL, [wintypes.HMENU, wintypes.UINT, up, wintypes.LPCWSTR]), (u.SetMenuDefaultItem, wintypes.BOOL, [wintypes.HMENU, wintypes.UINT, wintypes.UINT]),
                (u.TrackPopupMenu, ctypes.c_int, [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, h, wintypes.LPVOID]), (u.SetForegroundWindow, wintypes.BOOL, [h]),
                (u.GetCursorPos, wintypes.BOOL, [ctypes.POINTER(wintypes.POINT)]), (u.MessageBoxW, ctypes.c_int, [h, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]),
                (self.s.Shell_NotifyIconW, wintypes.BOOL, [dw, ctypes.POINTER(_IconData)])]
        for funzione, torna, argomenti in chiamate:
            funzione.restype, funzione.argtypes = torna, argomenti

    def notify(self, cosa: int, dati: _IconData) -> bool:
        return bool(self.s.Shell_NotifyIconW(cosa, ctypes.byref(dati)))

    def icon(self, stato: str) -> int:
        lato = max(16, self.u.GetSystemMetrics(49))  # SM_CXSMICON
        bits = picture(lato, stato)
        return self.u.CreateIconFromResourceEx(bits, len(bits), True, 0x00030000, lato, lato, 0) or 0

    def choose(self, hwnd: int, voci: List[Item]) -> str:
        """Shows the menu and waits: the command that was chosen, or nothing."""
        comandi: List[str] = []

        def riempi(elenco: List[Item]) -> int:
            m = self.u.CreatePopupMenu()
            for comando, testo, segni, sotto in elenco:
                if sotto:
                    self.u.AppendMenuW(m, MF_POPUP, riempi(sotto), testo)
                    continue
                if comando:
                    comandi.append(comando)
                self.u.AppendMenuW(m, segni, len(comandi) if comando else 0, None if segni & MF_SEPARATOR else testo.replace("&", "&&"))
                if comando == "open":
                    self.u.SetMenuDefaultItem(m, len(comandi), 0)
            return m
        principale = riempi(voci)
        punto = wintypes.POINT()
        self.u.GetCursorPos(ctypes.byref(punto))
        self.u.SetForegroundWindow(hwnd)  # or the menu stays open after a click elsewhere
        scelto = self.u.TrackPopupMenu(principale, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_BOTTOMALIGN, punto.x, punto.y, 0, hwnd, None)
        self.u.PostMessageW(hwnd, WM_NULL, 0, 0)
        self.u.DestroyMenu(principale)  # the submenus go with it
        return comandi[scelto - 1] if 0 < scelto <= len(comandi) else ""

    def ask(self, testo: str) -> bool:
        return self.u.MessageBoxW(None, testo, "Windows Maintenance Manager", MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND | MB_DEFBUTTON2) == IDYES


class Tray:
    """One thread with its window. `status` is asked every three seconds; `do` runs in a thread of its own, or a long action would freeze the menu."""

    def __init__(self, status: Callable[[], dict], do: Callable[[str], str], lang: Optional[str] = None, shell: Optional[Any] = None):
        self._status, self._do = status, do
        self._shell: Any = shell
        self.words = WORDS[lang if lang in WORDS else language()]
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._hwnd = 0
        self._shown = False
        self._drawn: Tuple[str, str] = ("", "")
        self._icon = 0
        self._balloon: Tuple[str, bool] = ("", False)
        self.error = ""

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def visible(self) -> bool:
        return self.running and self._shown

    def start(self) -> None:
        if self.running or os.name != "nt":
            return
        self._ready.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._loop, name="wmm-tray", daemon=True)
        self._thread.start()
        self._ready.wait(5)

    def stop(self) -> None:
        """The icon goes away at once: an icon of a program that is gone stays there until the mouse passes over it."""
        filo = self._thread
        if filo is None or not filo.is_alive() or self._shell is None or not self._hwnd:
            return
        self._shell.u.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        if filo is not threading.current_thread():
            filo.join(5)

    def say(self, testo: str, warning: bool = False) -> None:
        """A message next to the icon (Windows keeps it back during full-screen programs and Do not disturb)."""
        if testo and self.running and self._shell is not None and self._hwnd:
            self._balloon = (testo, warning)
            self._shell.u.PostMessageW(self._hwnd, WM_BALLOON, 0, 0)

    # ---------- the thread ----------

    def _data(self, segni: int = 0) -> _IconData:
        d = _IconData()
        d.cbSize, d.hWnd, d.uID, d.uFlags = ctypes.sizeof(_IconData), self._hwnd, 1, segni
        return d

    def _safe_status(self) -> dict:
        try:
            return self._status()
        except Exception as errore:  # noqa: BLE001 - a read that fails must not take the icon away
            self.error = str(errore)
            return {}

    def _draw(self) -> None:
        s = self._safe_status()
        disegno, testo = look(s), ("Windows Maintenance Manager\n" + "\n".join(lines(s, self.words)))[:127]
        if self._shown and (disegno, testo) == self._drawn:
            return
        vecchia = 0
        if disegno != self._drawn[0] or not self._icon:
            vecchia, self._icon = self._icon, self._shell.icon(disegno)
        d = self._data(NIF_ICON | NIF_TIP | NIF_SHOWTIP | NIF_MESSAGE)
        d.uCallbackMessage, d.hIcon, d.szTip = WM_ICON, self._icon, testo
        if self._shown:
            self._shown = self._shell.notify(NIM_MODIFY, d)
        if not self._shown:  # the first time, or the taskbar started again; at sign-in it may not be there yet: tried again at the next tick
            self._shown = self._shell.notify(NIM_ADD, d)
            if self._shown:
                v = self._data()
                v.uVersion = 4
                self._shell.notify(NIM_SETVERSION, v)
        self._drawn = (disegno, testo)
        if vecchia:
            self._shell.u.DestroyIcon(vecchia)

    def _menu(self) -> None:
        comando = self._shell.choose(self._hwnd, menu(self._safe_status(), self.words))
        if comando and (comando != "stop" or self._shell.ask(self.words["ask"])):
            self.run(comando)

    def run(self, comando: str) -> None:
        def fai() -> None:
            try:
                testo = self._do(comando)
                male = False
            except Exception as errore:  # noqa: BLE001 - said next to the icon: nobody is looking at a page
                testo, male = str(errore) or self.words["refused"], True
            if comando == "hide":
                self.stop()
            else:
                self.say(testo, male)
        threading.Thread(target=fai, name="wmm-tray-" + comando.split(":")[0], daemon=True).start()

    def _on(self, hwnd, messaggio, w, dato):
        try:
            if messaggio == WM_ICON:
                evento = dato & 0xFFFF
                if evento in (NIN_SELECT, NIN_KEYSELECT, NIN_BALLOONUSERCLICK):
                    self.run("open")
                elif evento == WM_CONTEXTMENU:
                    self._menu()
                return 0
            if messaggio == WM_TIMER:
                self._draw()
                return 0
            if messaggio == WM_BALLOON:
                testo, male = self._balloon
                d = self._data(NIF_INFO)
                d.szInfo, d.szInfoTitle, d.dwInfoFlags = testo[:255], "Windows Maintenance Manager", (NIIF_WARNING if male else NIIF_INFO) | NIIF_RESPECT_QUIET_TIME
                self._shell.notify(NIM_MODIFY, d)
                return 0
            if messaggio == self._taskbar:  # Explorer started again: every icon must be put back by its program
                self._shown = False
                self._draw()
                return 0
            if messaggio == WM_CLOSE:
                self._shell.u.DestroyWindow(hwnd)
                return 0
            if messaggio == WM_DESTROY:
                self._shell.notify(NIM_DELETE, self._data())
                self._shown = False
                self._shell.u.PostQuitMessage(0)
                return 0
        except Exception as errore:  # noqa: BLE001 - an error inside a callback of Windows is lost: kept here
            self.error = str(errore)
        return self._shell.u.DefWindowProcW(hwnd, messaggio, w, dato)

    def _loop(self) -> None:
        nome, modulo, registrata = f"WMMTray{os.getpid()}-{id(self):x}", None, False
        try:
            if self._shell is None:
                self._shell = Shell()
            u = self._shell.u
            modulo = self._shell.k.GetModuleHandleW(None)
            self._callback = WNDPROC(self._on)  # type: ignore[misc]  # kept: Windows calls it as long as the window lives
            classe = _WindowClass(lpfnWndProc=self._callback, hInstance=modulo, lpszClassName=nome)
            registrata = bool(u.RegisterClassW(ctypes.byref(classe)))
            self._taskbar = u.RegisterWindowMessageW("TaskbarCreated")
            # A window like the others but never shown: one "for messages only" would not hear that the taskbar started again.
            self._hwnd = u.CreateWindowExW(0, nome, "Windows Maintenance Manager", 0, 0, 0, 0, 0, None, None, modulo, None) or 0
            if not self._hwnd:
                self.error = "Windows did not give a window for the icon."
                return
            for m in (self._taskbar, WM_ICON):  # as administrator, messages of the taskbar would be thrown away
                u.ChangeWindowMessageFilterEx(self._hwnd, m, 1, None)
            u.SetTimer(self._hwnd, 1, EVERY_MS, None)
            self._draw()
            self._ready.set()
            messaggio = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(messaggio), None, 0, 0) > 0:
                u.DispatchMessageW(ctypes.byref(messaggio))
        except Exception as errore:  # noqa: BLE001 - without an icon the console works all the same
            self.error = str(errore)
        finally:
            self._ready.set()
            self._hwnd = 0
            self._drawn = ("", "")
            if self._shell is not None:
                if self._icon:
                    self._shell.u.DestroyIcon(self._icon)
                    self._icon = 0
                if registrata:
                    self._shell.u.UnregisterClassW(nome, modulo)
