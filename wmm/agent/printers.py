"""The printers of this PC (2.23): what each one is doing, its queue, the one used by default, a test page, removal.

Everything goes through the print spooler of Windows (winspool). The names of the documents are shown on the page and
never written in History. The default printer, and a printer shared by another PC, can be put back with undo; a printer
installed on this PC cannot: Windows would need its driver again."""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
from ctypes import wintypes
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import undo

MAX_JOBS = 200
_S, _D, _P = wintypes.LPWSTR, wintypes.DWORD, ctypes.c_void_p
USE, ADMINISTER = 0x8, 0x4
WINDOWS_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Windows"
# What the printer says, the most serious first: (bit, state, words, what to do).
STATES = ((0x8, "error", "Paper jam", "Open the printer, take out the paper and close it again."),
          (0x400000, "error", "A door is open", "Close every door of the printer."),
          (0x10 | 0x40, "error", "Paper missing or not right", "Put paper in the tray, then press the button on the printer."),
          (0x40000, "error", "Ink or toner finished", "Change the cartridge."),
          (0x80 | 0x1000, "error", "Not reachable", "Check that it is on and connected, by cable or to the same Wi-Fi as this PC. Then turn it off and on."),
          (0x2 | 0x80000 | 0x200000, "error", "The printer reports an error", "Read its display. Then turn it off and on, and print again."),
          (0x100000 | 0x20 | 0x800, "warning", "It needs your attention", "Read the display of the printer: it waits for something, like paper to load by hand."),
          (0x1, "warning", "Paused", "Resume it to print the documents that are waiting."),
          (0x20000, "warning", "Little ink or toner left", "It still prints: buy a new cartridge."),
          (0x400 | 0x4000 | 0x200 | 0x100 | 0x8000 | 0x10000, "busy", "Printing", ""))
WORK_OFFLINE = 0x400
JOB_STATES = ((0x2, "Error"), (0x20 | 0x40 | 0x200 | 0x400, "Stopped: the printer needs attention"), (0x4 | 0x100, "Being cancelled"), (0x1, "Paused"), (0x10, "Printing"), (0x8, "Being prepared"), (0x80, "Printed"))
VIRTUAL = re.compile(r"^(portprompt:|nul:|shrfax:|file:|xpsport:|microsoft\.|onenote|.*_\d+\.\d+.*__\w{13}_)", re.I)


class PrinterError(RuntimeError):
    status = 409


class _Time(ctypes.Structure):  # SYSTEMTIME
    _fields_ = [(n, ctypes.c_uint16) for n in ("year", "month", "weekday", "day", "hour", "minute", "second", "ms")]


def _when(t: _Time) -> str:
    try:
        return datetime(t.year, t.month, t.day, t.hour, t.minute, t.second, tzinfo=timezone.utc).astimezone().isoformat(timespec="seconds")
    except ValueError:
        return ""


class _Printer(ctypes.Structure):  # PRINTER_INFO_2W
    _fields_ = [("server", _S), ("name", _S), ("share", _S), ("port", _S), ("driver", _S), ("comment", _S), ("location", _S), ("devmode", _P), ("separator", _S), ("processor", _S),
                ("datatype", _S), ("parameters", _S), ("security", _P), ("attributes", _D), ("priority", _D), ("default_priority", _D), ("start", _D), ("until", _D), ("status", _D),
                ("jobs", _D), ("ppm", _D)]


class _Job(ctypes.Structure):  # JOB_INFO_2W
    _fields_ = [("id", _D), ("printer", _S), ("machine", _S), ("user", _S), ("document", _S), ("notify", _S), ("datatype", _S), ("processor", _S), ("parameters", _S), ("driver", _S),
                ("devmode", _P), ("text", _S), ("security", _P), ("status", _D), ("priority", _D), ("position", _D), ("start", _D), ("until", _D), ("pages", _D), ("size", _D),
                ("submitted", _Time), ("time", _D), ("printed", _D)]


class _Defaults(ctypes.Structure):
    _fields_ = [("datatype", _S), ("devmode", _P), ("access", _D)]


def _spool():
    w = ctypes.WinDLL("winspool.drv", use_last_error=True)
    w.EnumPrintersW.argtypes = [_D, _S, _D, _P, _D, _P, _P]
    w.EnumJobsW.argtypes = [_P, _D, _D, _D, _P, _D, _P, _P]
    w.OpenPrinterW.argtypes = [_S, _P, _P]
    w.ClosePrinter.argtypes = w.DeletePrinter.argtypes = [_P]
    w.SetPrinterW.argtypes = [_P, _D, _P, _D]
    w.SetJobW.argtypes = [_P, _D, _D, _P, _D]
    w.GetDefaultPrinterW.argtypes = [_S, _P]
    w.SetDefaultPrinterW.argtypes = w.DeletePrinterConnectionW.argtypes = w.AddPrinterConnectionW.argtypes = [_S]
    return w


def _error(cosa: str) -> PrinterError:
    codice = ctypes.get_last_error()
    if codice == 5:
        return PrinterError(f"{cosa}: Windows wants an administrator, or the person who printed.")
    if codice in (1722, 1753):
        return PrinterError("The print service of Windows (Spooler) is stopped: start it from Services.")
    return PrinterError(f"{cosa}: {ctypes.FormatError(codice).strip()}")


class Spooler:
    """The calls to Windows; the tests use another one."""

    def __init__(self):
        self.w = _spool()

    def _many(self, funzione, tipo) -> list:
        """The two calls every list needs: how large it is, then the list. A document that arrives in between asks for a third."""
        serve, quanti, dati = _D(0), _D(0), None
        for _ in range(4):
            if funzione(dati, serve.value if dati else 0, ctypes.byref(serve), ctypes.byref(quanti)):
                voci: Any = ctypes.cast(dati, ctypes.POINTER(tipo)) if dati else []
                # Copies: the texts and the date live inside `dati`.
                return [{n: _when(voci[i].submitted) if n == "submitted" else getattr(voci[i], n) for n, *_ in tipo._fields_ if n not in ("devmode", "security")} for i in range(quanti.value)]
            if ctypes.get_last_error() != 122:  # ERROR_INSUFFICIENT_BUFFER
                raise _error("The printers cannot be read")
            dati = ctypes.create_string_buffer(serve.value + 4096)
            serve = _D(len(dati))
        raise PrinterError("The list of the printers keeps changing: try again.")

    def printers(self) -> List[dict]:
        return self._many(lambda b, n, serve, quanti: self.w.EnumPrintersW(2 | 4, None, 2, b, n, serve, quanti), _Printer)

    def default(self) -> str:
        nome, lungo = ctypes.create_unicode_buffer(1024), _D(1024)
        return nome.value if self.w.GetDefaultPrinterW(nome, ctypes.byref(lungo)) else ""

    def _open(self, nome: str, accesso: int):
        maniglia, come = _P(), _Defaults(None, None, accesso)
        if not self.w.OpenPrinterW(nome, ctypes.byref(maniglia), ctypes.byref(come)):
            raise _error("This printer cannot be opened")
        return maniglia

    def jobs(self, nome: str) -> List[dict]:
        m = self._open(nome, USE)
        try:
            return self._many(lambda b, n, serve, quanti: self.w.EnumJobsW(m, 0, MAX_JOBS, 2, b, n, serve, quanti), _Job)
        finally:
            self.w.ClosePrinter(m)

    def command(self, nome: str, comando: int) -> None:
        """1 pause, 2 resume, 3 empty the queue."""
        m = self._open(nome, USE | ADMINISTER)
        try:
            if not self.w.SetPrinterW(m, 0, None, comando):
                raise _error("The printer did not take the command")
        finally:
            self.w.ClosePrinter(m)

    def job(self, nome: str, numero: int, comando: int) -> None:
        """1 pause, 2 resume, 4 print again, 5 cancel."""
        m = self._open(nome, USE)
        try:
            if not self.w.SetJobW(m, numero, 0, None, comando):
                raise PrinterError("This document is no longer in the queue.") if ctypes.get_last_error() == 87 else _error("The document did not take the command")
        finally:
            self.w.ClosePrinter(m)

    def set_default(self, nome: str) -> None:
        if not self.w.SetDefaultPrinterW(nome):
            raise _error("The default printer was not changed")

    def remove(self, nome: str, rete: bool) -> None:
        if rete:
            if not self.w.DeletePrinterConnectionW(nome):
                raise _error("The printer was not removed")
            return
        m = self._open(nome, 0xF000C)  # PRINTER_ALL_ACCESS
        try:
            if not self.w.DeletePrinter(m):
                raise _error("The printer was not removed")
        finally:
            self.w.ClosePrinter(m)

    def connect(self, nome: str) -> None:
        if not self.w.AddPrinterConnectionW(nome):
            raise _error("The printer was not connected")

    def test_page(self, nome: str) -> None:
        subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "rundll32.exe"), "printui.dll,PrintUIEntry", "/k", "/n", nome], timeout=60, check=False,
                       stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def state(p: dict) -> dict:
    """What to tell about a printer, from its flags and from how many documents wait."""
    if p["attributes"] & WORK_OFFLINE:
        return {"tone": "warning", "text": "Set to work offline", "todo": "In Windows open the queue of this printer, menu Printer, and take away the mark from Use Printer Offline."}
    for bit, tono, testo, rimedio in STATES:
        if p["status"] & bit:
            return {"tone": tono, "text": testo, "todo": rimedio}
    if p["jobs"]:
        return {"tone": "busy", "text": "Documents waiting", "todo": ""}
    return {"tone": "ok", "text": "Ready", "todo": ""}


def job_state(j: dict) -> str:
    return next((testo for bit, testo in JOB_STATES if j["status"] & bit), "Waiting")


def listing(titles: bool = True, spooler: Optional[Any] = None) -> List[dict]:
    """The printers, the real ones first; `titles`: the names of the documents too."""
    s = spooler or Spooler()
    usata, fuori = s.default(), []
    for p in s.printers():
        nome = p["name"] or ""
        documenti = []
        if p["jobs"]:
            try:
                documenti = [{"id": j["id"], "title": (j["document"] or "")[:200] if titles else "", "user": (j["user"] or "")[:80] if titles else "", "state": job_state(j), "error": bool(j["status"] & 0x2),
                              "paused": bool(j["status"] & 0x1), "pages": j["pages"], "printed": j["printed"], "bytes": j["size"], "date": j["submitted"]} for j in s.jobs(nome)]
            except PrinterError:
                pass  # a queue of another PC that does not answer: the printer is shown all the same
        fuori.append({"name": nome, "driver": p["driver"] or "", "port": p["port"] or "", "place": p["location"] or "", "network": bool(p["attributes"] & 0x10) or nome.startswith("\\\\"),
                      "shared": bool(p["attributes"] & 0x8), "virtual": bool(VIRTUAL.match(p["port"] or "")), "default": nome == usata, "paused": bool(p["status"] & 0x1),
                      "waiting": p["jobs"], "state": state(p), "jobs": documenti})
    return sorted(fuori, key=lambda p: (p["virtual"], not p["default"], p["name"].lower()))


def _known(nome: Any, s) -> dict:
    trovata = next((p for p in s.printers() if p["name"] == nome), None) if isinstance(nome, str) else None
    if trovata is None:
        raise PrinterError("This printer is no longer there: read the list again.")
    return trovata


def set_default(nome: Any, spooler: Optional[Any] = None) -> dict:
    s = spooler or Spooler()
    _known(nome, s)
    diario = undo._journal()
    if diario is not None:
        diario.record_other("default_printer", {}, s.default() or None)
    # Windows would change it again at the next print, when it chooses the last one used by itself.
    undo.before_write(undo.HKCU, WINDOWS_KEY, "LegacyDefaultPrinterMode")
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, WINDOWS_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "LegacyDefaultPrinterMode", 0, winreg.REG_DWORD, 1)
    s.set_default(nome)
    return {}


COMMANDS = {"pause": 1, "resume": 2, "purge": 3}
JOB_COMMANDS = {"pause": 1, "resume": 2, "restart": 4, "cancel": 5}


def command(nome: Any, azione: str, spooler: Optional[Any] = None) -> dict:
    s = spooler or Spooler()
    p = _known(nome, s)
    s.command(nome, COMMANDS[azione])
    return {"documents": p["jobs"]} if azione == "purge" else {}


def job(nome: Any, numero: Any, azione: str, spooler: Optional[Any] = None) -> dict:
    s = spooler or Spooler()
    _known(nome, s)
    if not isinstance(numero, int) or isinstance(numero, bool) or not 0 < numero < 1 << 31:
        raise PrinterError("This document is no longer in the queue.")
    s.job(nome, numero, JOB_COMMANDS[azione])
    return {}


def test_page(nome: Any, spooler: Optional[Any] = None) -> dict:
    s = spooler or Spooler()
    p = _known(nome, s)
    if VIRTUAL.match(p["port"] or "") or '"' in nome:
        raise PrinterError("This is not a printer with paper: there is no test page to print.")
    s.test_page(nome)
    return {}


def remove(nome: Any, spooler: Optional[Any] = None) -> dict:
    s = spooler or Spooler()
    p = _known(nome, s)
    rete = bool(p["attributes"] & 0x10)
    diario = undo._journal()
    if diario is not None and rete:
        diario.record_other("printer_connection", {"name": nome}, "connected")
    s.remove(nome, rete)
    return {"network": rete}


def _undo_connection(voce: Dict) -> None:
    try:
        Spooler().connect(str(voce.get("name") or ""))
    except PrinterError as e:
        raise OSError(str(e)) from None


def _undo_default(voce: Dict) -> None:
    if not voce.get("value"):
        return
    try:
        Spooler().set_default(str(voce["value"]))
    except PrinterError as e:
        raise OSError(str(e)) from None


def _read_connection(voce: Dict) -> Optional[str]:
    try:
        return "connected" if any(p["name"] == voce.get("name") for p in Spooler().printers()) else None
    except PrinterError:
        return None


undo.OTHER_READERS["default_printer"] = lambda voce: Spooler().default() or None
undo.OTHER_RESTORERS["default_printer"] = _undo_default
undo.OTHER_READERS["printer_connection"] = _read_connection
undo.OTHER_RESTORERS["printer_connection"] = _undo_connection
