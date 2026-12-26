"""The USB drive that starts a PC that no longer starts (2.23).

Windows makes the drive (its own program, RecoveryDrive.exe: it erases the drive, and says so); the console tells whether
the recovery environment is on, finds the drive that is ready, and adds a folder with a menu for the command prompt of the
recovery: check the disk, repair the start, take away an update, save the files. Nothing else on the drive is touched, and
the menu never does anything by itself. The letters change in the recovery, so the menu looks for Windows by itself."""
from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import stat
import subprocess
import winreg
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import driverstore

FOLDER, MIN_BYTES = "WMM-Rescue", 1 << 30
# Network, disk controllers: without them the recovery may not see the disk or the network.
DRIVER_CLASSES = ("{4d36e972-e325-11ce-bfc1-08002be10318}", "{4d36e97b-e325-11ce-bfc1-08002be10318}", "{4d36e96a-e325-11ce-bfc1-08002be10318}")
SPARE = 50 << 20


class RescueError(RuntimeError):
    status = 409


def _system(*parti: str) -> Path:
    return Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", *parti)


def environment(file: Optional[Path] = None) -> Optional[bool]:
    """Whether the recovery environment of this PC is on; None when Windows does not say."""
    try:
        stato = ET.fromstring((file or _system("Recovery", "ReAgent.xml")).read_text(encoding="utf-8-sig")).find("InstallState")
        return stato is not None and stato.get("state") == "1"
    except (OSError, ET.ParseError, ValueError):
        return None


def _removable() -> List[Path]:
    k = ctypes.WinDLL("kernel32")
    maschera = k.GetLogicalDrives()
    return [Path(f"{chr(65 + i)}:\\") for i in range(26) if maschera >> i & 1 and k.GetDriveTypeW(ctypes.c_wchar_p(f"{chr(65 + i)}:\\")) == 2]


def _label(radice: Path) -> str:
    nome = ctypes.create_unicode_buffer(256)
    return nome.value if ctypes.WinDLL("kernel32").GetVolumeInformationW(ctypes.c_wchar_p(str(radice)), nome, 256, None, None, None, None, 0) else ""


def drives(trova: Callable[[], List[Path]] = _removable, etichetta: Callable[[Path], str] = _label) -> List[dict]:
    """The USB drives, and whether a PC starts from them."""
    fuori = []
    for r in trova():
        try:
            spazio = shutil.disk_usage(r)
            avvia = any((r / "EFI" / "Boot" / n).is_file() for n in ("bootx64.efi", "bootaa64.efi")) and (r / "sources" / "boot.wim").is_file()
            installa = any((r / "sources" / n).is_file() for n in ("install.wim", "install.esd", "install.swm"))
            fuori.append({"letter": r.drive[0] if r.drive else str(r), "label": etichetta(r), "bytes": spazio.total, "free": spazio.free, "starts": avvia, "setup": avvia and installa,
                          "tools": (r / FOLDER / "rescue.cmd").is_file()})
        except OSError:
            continue  # a reader without a card
    return fuori


def wizard(apri: Optional[Callable[[str], None]] = None) -> dict:
    """Opens the program of Windows that makes the drive; Windows asks for the consent of an administrator."""
    p = _system("RecoveryDrive.exe")
    if not p.is_file():
        raise RescueError("This edition of Windows has no program to create a recovery drive.")
    (apri or os.startfile)(str(p))
    return {}


# ---------- the menu ----------

WORDS: Dict[str, Dict[str, str]] = {
    "en": {
        "title": "Rescue menu", "found": "Windows found on", "none": "Windows not found: if the disk is encrypted (BitLocker) unlock it with 1.", "choose": "Number and Enter: ",
        "m1": "Unlock an encrypted disk (BitLocker)", "m2": "Check and repair the disk", "m3": "Repair the start of Windows", "m4": "Repair the files of Windows",
        "m5": "Undo an update that did not finish", "m6": "Remove an update", "m7": "Save my files on another disk", "m8": "Load the drivers of this USB drive (when the disk is not seen)",
        "m9": "Command prompt", "m0": "Restart the PC", "letter": "Letter of the disk (for example C): ", "key": "Recovery key, 48 digits: ",
        "package": "Copy here the name of the update, or Enter to go back: ", "to": "Letter of the disk where to save: ", "same": "Choose another disk.", "wait": "It can take several minutes: do not turn off the PC.",
        "need": "Windows was not found.", "back": "Press a key to go back to the menu.", "sure": "Type YES to go on: ", "yes": "YES", "nodrivers": "There are no drivers on this USB drive."},
    "it": {
        "title": "Menu di emergenza", "found": "Windows trovato su", "none": "Windows non trovato: se il disco e' cifrato (BitLocker) sbloccalo con 1.", "choose": "Numero e Invio: ",
        "m1": "Sblocca un disco cifrato (BitLocker)", "m2": "Controlla e ripara il disco", "m3": "Ripara l'avvio di Windows", "m4": "Ripara i file di Windows",
        "m5": "Annulla un aggiornamento rimasto a meta'", "m6": "Rimuovi un aggiornamento", "m7": "Salva i miei file su un altro disco", "m8": "Carica i driver di questa chiavetta (se il disco non si vede)",
        "m9": "Prompt dei comandi", "m0": "Riavvia il PC", "letter": "Lettera del disco (per esempio C): ", "key": "Chiave di ripristino, 48 cifre: ",
        "package": "Copia qui il nome dell'aggiornamento, o Invio per tornare indietro: ", "to": "Lettera del disco dove salvare: ", "same": "Scegli un altro disco.", "wait": "Possono volerci diversi minuti: non spegnere il PC.",
        "need": "Windows non e' stato trovato.", "back": "Premi un tasto per tornare al menu.", "sure": "Scrivi SI per continuare: ", "yes": "SI", "nodrivers": "Su questa chiavetta non ci sono driver."}}

# WMM_TRY=1 shows the commands instead of running them: it is how the tests read the menu on a PC that works.
MENU = r"""@echo off
setlocal EnableExtensions DisableDelayedExpansion
title WMM Rescue
set "RUN="
if defined WMM_TRY set "RUN=echo [test]"
set "HERE=%~dp0"
:find
set "WIN="
for %%L in (C D E F G H I J K L M N O P Q R S T U V W X Y Z) do if not defined WIN if exist "%%L:\Windows\System32\config\SYSTEM" if /i not "%%L:"=="%SystemDrive%" set "WIN=%%L:"
if defined WMM_TRY set "WIN=%SystemDrive%"
:menu
if not defined WMM_TRY cls
echo.
echo   {title}
echo.
if defined WIN echo   {found} %WIN%
if not defined WIN echo   {none}
echo.
echo   1  {m1}
echo   2  {m2}
echo   3  {m3}
echo   4  {m4}
echo   5  {m5}
echo   6  {m6}
echo   7  {m7}
echo   8  {m8}
echo   9  {m9}
echo   0  {m0}
echo.
set "N="
set /p "N={choose}"
if not defined N if defined WMM_TRY exit /b 1
if not defined N goto menu
set "N=%N:"=%"
if "%N%"=="1" goto unlock
if "%N%"=="8" goto drivers
if "%N%"=="9" goto prompt
if "%N%"=="0" goto restart
for %%A in (2 3 4 5 6 7) do if "%N%"=="%%A" if defined WIN goto do%%A
for %%A in (2 3 4 5 6 7) do if "%N%"=="%%A" echo {need}
if not defined WMM_TRY timeout /t 2 >nul
goto menu

:unlock
set "D="
set "KEY="
set /p "D={letter}"
if not defined D goto menu
set "D=%D:"=%"
set /p "KEY={key}"
if not defined KEY goto menu
set "KEY=%KEY:"=%"
%RUN% manage-bde -unlock "%D:~0,1%:" -recoverypassword "%KEY%"
call :wait
goto find

:do2
echo {wait}
%RUN% chkdsk %WIN% /f
call :wait
goto menu

:do3
%RUN% bcdboot %WIN%\Windows
call :wait
goto menu

:do4
echo {wait}
%RUN% sfc /scannow /offbootdir=%WIN%\ /offwindir=%WIN%\Windows
call :wait
goto menu

:do5
echo {wait}
%RUN% dism /image:%WIN%\ /cleanup-image /revertpendingactions
call :wait
goto menu

:do6
%RUN% dism /image:%WIN%\ /get-packages /format:table
set "P="
set /p "P={package}"
if not defined P goto menu
set "P=%P:"=%"
set "OK="
set /p "OK={sure}"
if /i not "%OK%"=="{yes}" goto menu
echo {wait}
%RUN% dism /image:%WIN%\ /remove-package "/packagename:%P%"
call :wait
goto menu

:do7
set "D="
set /p "D={to}"
if not defined D goto menu
set "D=%D:"=%"
set "D=%D:~0,1%:"
if /i "%D%"=="%WIN%" echo {same}
if /i "%D%"=="%WIN%" goto do7
echo {wait}
%RUN% robocopy "%WIN%\Users" "%D%\WMM-Files" /e /xj /r:0 /w:0 /copy:dat /dcopy:t /xd AppData
call :wait
goto menu

:drivers
if not exist "%HERE%drivers\" echo {nodrivers}
if exist "%HERE%drivers\" for /r "%HERE%drivers" %%I in (*.inf) do %RUN% drvload "%%I"
call :wait
goto find

:prompt
if defined WMM_TRY goto menu
cmd /k
goto find

:restart
%RUN% wpeutil reboot
exit /b 0

:wait
echo.
if defined WMM_TRY exit /b 0
echo {back}
pause >nul
exit /b 0
"""

READ_ME = {
    "en": ("READ ME.txt", """How to use this USB drive when the PC no longer starts
({pc}, {date}, Windows {build})

1. Connect the USB drive, turn the PC on and press the key that shows the list of the drives: F12, F11, F9 or Esc,
   it depends on the maker. If Windows still shows its sign-in screen: hold Shift, choose Restart, then "Use a device".
2. Choose the USB drive, the keyboard, then Troubleshoot. Try "Startup Repair" first: it repairs by itself.
3. If it is not enough: Command Prompt, then write the letter of the USB drive and Enter (D: or E: or F:), then
      \\{folder}\\rescue
4. Choose a number. The menu does one thing at a time and asks before removing something.

If the disk is encrypted you need the recovery key (48 digits). It is on https://account.microsoft.com/devices/recoverykey
for who signs in with a Microsoft account. It is not on this drive on purpose: whoever finds the drive must not have it.
"""),
    "it": ("LEGGIMI.txt", """Come usare questa chiavetta quando il PC non si avvia piu'
({pc}, {date}, Windows {build})

1. Collega la chiavetta, accendi il PC e premi il tasto che mostra l'elenco dei dischi: F12, F11, F9 o Esc,
   dipende dalla marca. Se Windows mostra ancora la schermata di accesso: tieni premuto Maiusc, scegli Riavvia,
   poi "Usa un dispositivo".
2. Scegli la chiavetta, la tastiera, poi Risoluzione dei problemi. Prova prima "Ripristino all'avvio": ripara da solo.
3. Se non basta: Prompt dei comandi, scrivi la lettera della chiavetta e Invio (D: oppure E: oppure F:), poi
      \\{folder}\\rescue
4. Scegli un numero. Il menu fa una cosa alla volta e chiede conferma prima di rimuovere qualcosa.

Se il disco e' cifrato serve la chiave di ripristino (48 cifre). E' su https://account.microsoft.com/devices/recoverykey
per chi accede con un account Microsoft. Non e' su questa chiavetta apposta: chi la trova non deve averla.
""")}


def menu(lingua: str) -> bytes:
    """The menu as it goes on the drive: plain letters only, the recovery has no other alphabet to count on."""
    testo = MENU
    for chiave, valore in WORDS[lingua].items():
        testo = testo.replace("{" + chiave + "}", valore)
    return testo.replace("\n", "\r\n").encode("ascii")


def network_and_disk_drivers() -> List[str]:
    """The names (oem12.inf) of the drivers in use for the network cards and the disks, when they did not come with Windows."""
    fuori = set()
    for classe in DRIVER_CLASSES:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + classe) as k:
                nomi = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
                for n in nomi:
                    try:
                        with winreg.OpenKey(k, n) as v:
                            inf, per = str(winreg.QueryValueEx(v, "InfPath")[0]), str(winreg.QueryValueEx(v, "MatchingDeviceId")[0])
                    except OSError:
                        continue
                    if re.fullmatch(r"oem\d+\.inf", inf, re.I) and re.match(r"(pci|usb|acpi)\\", per, re.I):  # not the ones of a VPN
                        fuori.add(inf.lower())
        except OSError:
            continue
    return sorted(fuori)


def _no_link(cartella: Path, nome: str) -> None:
    if os.path.normcase(os.path.realpath(cartella)) != os.path.normcase(os.path.join(os.path.realpath(cartella.parent), cartella.name)):
        raise RescueError(f"The folder {nome} of this USB drive is a link: delete it, then try again.")


def _writable(fai: Callable, percorso: str, _errore: object) -> None:
    try:
        os.chmod(percorso, stat.S_IWRITE)  # the drivers of some makers are read-only files
        fai(percorso)
    except OSError:
        pass  # whatever stays is found by _fresh


def _fresh(cartella: Path, nome: str) -> None:
    """An empty folder of our own. What cannot be deleted could be a link to somewhere else: then nothing is written."""
    if os.path.lexists(cartella):
        _no_link(cartella, nome)
        shutil.rmtree(cartella, onerror=_writable)
        if os.path.lexists(cartella):
            raise RescueError(f"The folder {nome} of this USB drive cannot be emptied: delete it, then try again.")
    cartella.mkdir()


def add_tools(lettera: str, lingua: str = "en", con_driver: bool = True, trova: Callable[[], List[Path]] = _removable, run: driverstore.Run = driverstore._pnputil,
              elenco: Callable[[], List[str]] = network_and_disk_drivers) -> dict:
    """Writes the folder of the menu on a USB drive that starts. A folder of before is replaced file by file; the rest stays."""
    d = next((x for x in drives(trova, lambda r: "") if x["letter"] == lettera), None)
    if d is None:
        raise RescueError("This USB drive is no longer connected.")
    if not d["starts"]:
        raise RescueError("A PC does not start from this USB drive: create the recovery drive first.")
    if d["free"] < SPARE:
        raise RescueError("The USB drive is full.")
    lingua = lingua if lingua in WORDS else "en"
    cartella = next(r for r in trova() if (r.drive[0] if r.drive else str(r)) == lettera) / FOLDER
    cartella.mkdir(exist_ok=True)
    nome, testo = READ_ME[lingua]
    # The drive can come from someone else: a link here would send what an administrator writes to another folder.
    _no_link(cartella, FOLDER)
    for vecchio in ("rescue.cmd", nome):
        (cartella / vecchio).unlink(missing_ok=True)
    (cartella / "rescue.cmd").write_bytes(menu(lingua))
    (cartella / nome).write_bytes(testo.format(pc=re.sub(r"[^\x20-\x7e]", "?", platform.node())[:40], date=datetime.now().strftime("%Y-%m-%d"), build=platform.version(), folder=FOLDER).replace("\n", "\r\n").encode("ascii"))
    messi, male = 0, []
    if con_driver:
        dentro = cartella / "drivers"
        _fresh(dentro, f"{FOLDER}\\drivers")  # written by this console: the ones of today take its place
        for inf in elenco():
            dove = dentro / inf[:-4]
            dove.mkdir()
            try:
                r = run(["/export-driver", inf, str(dove)])
                if r.returncode == 0 and any(dove.rglob("*.inf")):
                    messi += 1
                    continue
            except (OSError, subprocess.SubprocessError):
                pass
            shutil.rmtree(dove, ignore_errors=True)
            male.append(inf)
    return {"drivers": messi, "errors": male, "path": str(cartella)}
