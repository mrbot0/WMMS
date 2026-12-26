"""Finds a file by name in a moment (2.20). With administrator rights the list of all the files of an NTFS disk comes
straight from its file table: a few seconds the first time, then every search takes a few hundredths of a second. The
list stays in memory only, and is dropped after ten minutes without searches. Without administrator rights, or on
other disks, the index of Windows Search answers."""
from __future__ import annotations

import ctypes
import json
import os
import re
import struct
import threading
import time
from array import array
from bisect import bisect_right
from ctypes import wintypes
from datetime import datetime
from typing import Callable, Dict, Iterator, List, Optional, Tuple

IDLE = 600        # seconds without searches, then the memory is given back
STALE = 300       # older than this, the list is read again
SHOW = 200
MASK = (1 << 48) - 1
FOLDER = 0x10
KINDS = {"documents": ("doc", "docx", "xls", "xlsx", "ppt", "pptx", "pdf", "odt", "ods", "txt", "rtf", "csv"),
         "pictures": ("jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "tif", "tiff", "svg", "raw"),
         "videos": ("mp4", "mkv", "avi", "mov", "wmv", "webm", "m4v"), "music": ("mp3", "flac", "wav", "m4a", "ogg", "wma", "aac"),
         "archives": ("zip", "rar", "7z", "tar", "gz", "iso"), "programs": ("exe", "msi", "bat", "cmd", "ps1", "appx", "msix")}
CHUNK = 4_000_000  # characters looked at between two checks of the time


class SearchError(ValueError):
    status = 409


def _usn_records(lettera: str) -> Iterator[Tuple[int, int, int, str]]:
    """(number, number of the folder, attributes, name) of every file of a disk, in the order of the file table."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype, k32.CreateFileW.argtypes = wintypes.HANDLE, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    disco = k32.CreateFileW(f"\\\\.\\{lettera}:", 0x80000000, 3, None, 3, 0, None)
    if disco in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.get_last_error(), "The disk cannot be read: administrator rights are needed.")
    try:
        grande = 1 << 20
        dati, letti, da = ctypes.create_string_buffer(grande), wintypes.DWORD(), 0
        while True:
            richiesta = struct.pack("<Qqq", da, 0, 0x7FFFFFFFFFFFFFFF)  # MFT_ENUM_DATA_V0
            if not k32.DeviceIoControl(disco, 0x000900B3, richiesta, len(richiesta), dati, grande, ctypes.byref(letti), None):
                errore = ctypes.get_last_error()
                if errore == 38:  # ERROR_HANDLE_EOF: that was all
                    return
                raise OSError(errore, "The file table of the disk cannot be read.")
            blocco = dati.raw[:letti.value]
            da = struct.unpack_from("<Q", blocco)[0]
            yield from parse(blocco[8:])
    finally:
        k32.CloseHandle(disco)


def parse(blocco: bytes) -> Iterator[Tuple[int, int, int, str]]:
    """USN_RECORD_V2, one after the other."""
    i, fine = 0, len(blocco)
    while i + 60 <= fine:
        lungo, versione = struct.unpack_from("<IH", blocco, i)
        if lungo < 60:
            return
        if versione == 2:
            numero, padre = struct.unpack_from("<QQ", blocco, i + 8)
            attributi, byte, inizio = struct.unpack_from("<IHH", blocco, i + 52)
            yield numero & MASK, padre & MASK, attributi, blocco[i + inizio:i + inizio + byte].decode("utf-16-le", "replace")
        i += lungo


class Index:
    """The names of a disk in one long text: a search is one pass of the regular expression engine over it."""

    def __init__(self, lettera: str, record: Iterator[Tuple[int, int, int, str]]):
        self.letter, self.made = lettera, time.time()
        self.numbers, self.parents, self.folders, self.starts = array("Q"), array("Q"), bytearray(), array("Q")
        nomi, lungo, ordinato, ultimo = [], 0, True, -1
        for numero, padre, attributi, nome in record:
            nome = nome.replace("\n", " ")
            ordinato, ultimo = ordinato and numero > ultimo, numero
            self.numbers.append(numero)
            self.parents.append(padre)
            self.folders.append(1 if attributi & FOLDER else 0)
            self.starts.append(lungo)
            nomi.append(nome)
            lungo += len(nome) + 1
        self.text = "\n".join(nomi)
        # Records come in order of number; if a disk does not, a dictionary takes the place of the bisection.
        self._where: Optional[Dict[int, int]] = None if ordinato else {n: i for i, n in enumerate(self.numbers)}

    def __len__(self) -> int:
        return len(self.numbers)

    def _position(self, numero: int) -> int:
        if self._where is not None:
            return self._where.get(numero, -1)
        i = bisect_right(self.numbers, numero) - 1
        return i if i >= 0 and self.numbers[i] == numero else -1

    def name(self, i: int) -> str:
        fine = self.starts[i + 1] - 1 if i + 1 < len(self.starts) else len(self.text)
        return self.text[self.starts[i]:fine]

    def path(self, i: int) -> str:
        parti, visti = [], 0
        while i >= 0 and visti < 128:
            parti.append(self.name(i))
            numero = self.parents[i]
            if numero == 5:  # the root of the disk
                break
            i, visti = self._position(numero), visti + 1
        else:
            return ""  # a file whose folder is gone, or the hidden files of NTFS
        return self.letter + ":\\" + "\\".join(reversed(parti))

    def _matches(self, modello: "re.Pattern", fine: float) -> Iterator["re.Match"]:
        """A piece of the text at a time, so the time limit counts also when nothing is found."""
        da, lungo = 0, len(self.text)
        while da < lungo and time.monotonic() <= fine:
            a = self.text.find("\n", da + CHUNK)
            a = lungo if a < 0 else a
            yield from modello.finditer(self.text, da, a)
            da = a + 1

    def find(self, modello: "re.Pattern", tipo: str = "", massimo: int = SHOW, limite: float = 3.0) -> Tuple[List[str], bool]:
        trovati: List[str] = []
        fine, ultimo = time.monotonic() + limite, -1
        estensioni = tuple("." + e for e in KINDS.get(tipo, ()))
        for m in self._matches(modello, fine):
            i = bisect_right(self.starts, m.start()) - 1
            if i == ultimo:
                continue
            ultimo = i
            if tipo == "folders" and not self.folders[i] or estensioni and (self.folders[i] or not self.name(i).lower().endswith(estensioni)):
                if time.monotonic() > fine:
                    return trovati, True
                continue
            percorso = self.path(i)
            if percorso:
                trovati.append(percorso)
            if len(trovati) >= massimo or time.monotonic() > fine:
                return trovati, True
        return trovati, False


def pattern(testo: str) -> "re.Pattern":
    """What was typed, as a pattern on one name: words in any order, * and ? as in Windows."""
    parole = testo.split()
    if not parole or len(testo) > 120 or len(parole) > 6 or len("".join(parole).replace("*", "").replace("?", "")) < 2:
        raise SearchError("Write at least two letters of the name.")
    if len(parole) == 1 and re.search(r"[*?]", testo):
        # Every piece between two * is taken where it comes first and never looked for again (a group inside a lookahead does
        # not go back), so the time grows with the length of a name and not with the number of *.
        pezzi = ["".join(r"[^\n]" if c == "?" else re.escape(c) for c in p) for p in re.split(r"\*+", parole[0])]
        if len(pezzi) == 1:
            return re.compile(rf"^{pezzi[0]}$", re.I | re.M)
        mezzo = "".join(rf"(?=(?P<p{n}>[^\n]*?{p}))(?P=p{n})" for n, p in enumerate(pezzi[1:-1]) if p)
        return re.compile(rf"^{pezzi[0]}{mezzo}[^\n]*{pezzi[-1]}$", re.I | re.M)
    if len(parole) == 1:
        return re.compile(re.escape(parole[0]), re.I)
    return re.compile("^" + "".join(rf"(?=[^\n]*{re.escape(p)})" for p in parole) + r"[^\n]+$", re.I | re.M)


def _windows_search(testo: str, tipo: str) -> List[str]:
    from .restore import _powershell
    parole = [re.sub(r"['%_\[\]*?\"]", "", p) for p in testo.split()]
    condizioni = [f"System.FileName LIKE '%{p}%'" for p in parole if p]
    if not condizioni:
        raise SearchError("Write at least two letters of the name.")
    if tipo in KINDS:
        condizioni.append("(" + " OR ".join(f"System.FileExtension = '.{e}'" for e in KINDS[tipo]) + ")")
    elif tipo == "folders":
        condizioni.append("System.ItemType = 'Directory'")
    sql = f"SELECT TOP {SHOW} System.ItemUrl FROM SystemIndex WHERE SCOPE='file:' AND " + " AND ".join(condizioni)
    script = ("$c = New-Object System.Data.OleDb.OleDbConnection \"Provider=Search.CollatorDSO;Extended Properties='Application=Windows'\"\n$c.Open()\n"
              "$q = New-Object System.Data.OleDb.OleDbCommand $env:WMM_SEARCH, $c\n$r = $q.ExecuteReader()\n$o = @()\nwhile ($r.Read()) { $o += [string]$r.GetValue(0) }\n"
              "$c.Close()\nConvertTo-Json -Compress @($o)")
    r = _powershell(script, 60, {"WMM_SEARCH": sql})
    if r.returncode != 0:
        raise SearchError("Windows Search did not answer: its service may be off. As administrator the console reads the disk directly.")
    testo = r.stdout if isinstance(r.stdout, str) else r.stdout.decode("utf-8", "replace")
    dati = json.loads(testo) if testo.strip() else []
    return [str(x)[5:].replace("/", "\\") for x in ([dati] if isinstance(dati, str) else dati) if str(x).startswith("file:")]


class FileSearch:
    def __init__(self, admin: bool, records: Callable[[str], Iterator[Tuple[int, int, int, str]]] = _usn_records, fallback: Callable[[str, str], List[str]] = _windows_search,
                 disks: Optional[Callable[[], List[str]]] = None):
        self.admin, self._records, self._fallback = admin, records, fallback
        self._disks = disks or self._ntfs
        self._lock = threading.Lock()
        self._index: Dict[str, Index] = {}
        self._used = 0.0

    @staticmethod
    def _ntfs() -> List[str]:
        from .mover import disks
        return [d["letter"] for d in disks() if d["ok"]]

    def _get(self, lettera: str) -> Index:
        indice = self._index.get(lettera)
        if indice is None or time.time() - indice.made > STALE:
            self._index.pop(lettera, None)
            indice = self._index[lettera] = Index(lettera, self._records(lettera))
        return indice

    def tick(self) -> None:
        """Called every minute: an index nobody uses gives its memory back."""
        if self._index and time.time() - self._used > IDLE and self._lock.acquire(blocking=False):
            try:
                self._index.clear()
            finally:
                self._lock.release()

    def search(self, testo: str, tipo: str = "") -> dict:
        if tipo and tipo not in KINDS and tipo != "folders":
            raise SearchError("Unknown kind of file.")
        testo = (testo or "").strip()
        modello = pattern(testo)
        inizio = time.perf_counter()
        percorsi: List[str] = []
        altri, file, motivo = False, 0, ""
        if self.admin:
            if not self._lock.acquire(timeout=90):
                raise SearchError("The list of the files is still being read: try again in a moment.")
            try:
                self._used = time.time()
                for lettera in self._disks():
                    try:
                        indice = self._get(lettera)
                    except OSError as e:
                        motivo = e.strerror or str(e)
                        continue
                    file += len(indice)
                    trovati, tronco = indice.find(modello, tipo, SHOW - len(percorsi))
                    percorsi += trovati
                    altri = altri or tronco
                    if len(percorsi) >= SHOW:
                        break
            finally:
                self._lock.release()
        origine = "disk" if file else "windows"
        if not file:
            percorsi = self._fallback(testo, tipo)
            altri = len(percorsi) >= SHOW
        return {"query": testo, "source": origine, "files": file, "more": altri, "why": motivo, "ms": round(1000 * (time.perf_counter() - inizio)), "results": [_details(p) for p in percorsi]}


def _details(percorso: str) -> dict:
    cartella, _, nome = percorso.rpartition("\\")
    voce: dict = {"path": percorso, "name": nome or percorso, "folder": cartella + ("\\" if cartella.endswith(":") else ""), "size": None, "modified": None, "dir": False}
    try:
        s = os.stat(percorso)
        voce.update(dir=os.path.isdir(percorso), size=None if os.path.isdir(percorso) else s.st_size, modified=datetime.fromtimestamp(s.st_mtime).isoformat(timespec="seconds"))
    except (OSError, ValueError, OverflowError):
        pass
    return voce
