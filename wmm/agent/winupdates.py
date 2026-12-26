"""The updates of Windows that are installed, and taking one away when it broke something (2.22).

The list comes from Windows (Win32_QuickFixEngineering for everyone, the packages of DISM for an administrator, who is the
only one that can remove them) with the title that Windows Update gave them. The part that installs the other updates
(servicing stack) cannot be removed and is not listed. Without a pause Windows Update installs the same update again."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional

from . import undo
from .tools import powershell_command

PAUSE_KEY = r"SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"
PAUSE_DAYS = (7, 14, 35)
PACKAGE = re.compile(r"Package_for_[A-Za-z0-9_]{2,60}~31bf3856ad364e35~[a-z0-9]{3,8}~[A-Za-z\-]{0,12}~\d{1,6}(?:\.\d{1,6}){1,4}")
ENDS = {0: "", 3010: "restart", 0x800F0825: "This update is permanent: Windows does not let anyone remove it.", 0x800F0805: "This update is no longer installed.",
        0x800F0806: "Another update is being installed: restart the PC and try again."}

SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$fix = @(Get-CimInstance Win32_QuickFixEngineering | ForEach-Object {
  [ordered]@{ kb = "$($_.HotFixID)"; kind = "$($_.Description)"; date = $(if ($_.InstalledOn) { $_.InstalledOn.ToString('s') } else { '' }) } })
$titles = @{}
$q = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$n = $q.GetTotalHistoryCount()
if ($n -gt 0) { $q.QueryHistory(0, [Math]::Min($n, 600)) | ForEach-Object {
  if ($_.Title -match 'KB\s?(\d{6,8})|(\d{7}) KB') { $k = 'KB' + $(if ($Matches[1]) { $Matches[1] } else { $Matches[2] })
    if (-not $titles.ContainsKey($k)) { $titles[$k] = "$($_.Title)" } } } }
$packages = @()
if ($env:WMM_ADMIN -eq '1') {
  $packages = @(Get-WindowsPackage -Online | Where-Object { $_.PackageName -like 'Package_for_*' -and $_.PackageName -notlike '*ServicingStack*' -and "$($_.PackageState)" -like 'Installed' } | ForEach-Object {
    $d = Get-WindowsPackage -Online -PackageName $_.PackageName
    [ordered]@{ name = $_.PackageName; date = $(if ($_.InstallTime) { $_.InstallTime.ToString('s') } else { '' }); url = "$($d.SupportInformation)"; kind = "$($_.ReleaseType)" } }) }
[ordered]@{ fixes = $fix; titles = $titles; packages = $packages } | ConvertTo-Json -Depth 4 -Compress
"""


class UpdatesError(RuntimeError):
    status = 409


def _windows(admin: bool) -> str:
    esito = subprocess.run(powershell_command(SCRIPT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
                           env=dict(os.environ, WMM_ADMIN="1" if admin else "0"), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return esito.stdout


def parse(testo: str) -> List[dict]:
    """One row per update, the last one first: {kb, title, date, kind, package}."""
    riga = next((r for r in reversed(testo.splitlines()) if r.strip().startswith("{")), "")
    try:
        d = json.loads(riga)
    except ValueError:
        raise UpdatesError("Windows did not give the list of its updates.") from None
    titoli = d.get("titles") or {}
    righe = {}
    for f in d.get("fixes") or []:
        kb = str(f.get("kb") or "").upper()
        if re.fullmatch(r"KB\d{6,8}", kb):
            righe[kb] = {"kb": kb, "title": str(titoli.get(kb) or ""), "date": f.get("date") or "", "kind": str(f.get("kind") or ""), "package": ""}
    for p in d.get("packages") or []:
        nome = str(p.get("name") or "")
        m = re.search(r"KB(\d{6,8})", nome) or re.search(r"(\d{6,8})\D*$", str(p.get("url") or ""))
        if not PACKAGE.fullmatch(nome) or "servicingstack" in nome.lower():
            continue
        kb = f"KB{m[1]}" if m else ""
        r = righe.setdefault(kb or nome, {"kb": kb, "title": str(titoli.get(kb) or ""), "date": p.get("date") or "", "kind": str(p.get("kind") or ""), "package": ""})
        r["package"] = nome
        r["date"] = r["date"] or p.get("date") or ""
    return sorted(righe.values(), key=lambda r: (r["date"], r["kb"]), reverse=True)


def installed(admin: bool, leggi: Callable[[bool], str] = _windows) -> List[dict]:
    try:
        return parse(leggi(admin))
    except subprocess.TimeoutExpired:
        raise UpdatesError("Windows takes too long to give the list of its updates: try again when it is not installing any.") from None


def _dism(pacchetto: str) -> subprocess.CompletedProcess:
    return subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "dism.exe"), "/online", "/remove-package", f"/packagename:{pacchetto}", "/quiet", "/norestart"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def remove(pacchetto: str, run: Callable[[str], subprocess.CompletedProcess] = _dism) -> dict:
    """Takes an update away. Several minutes; almost always it ends with a restart."""
    if not isinstance(pacchetto, str) or not PACKAGE.fullmatch(pacchetto) or "servicingstack" in pacchetto.lower():
        raise UpdatesError("Choose an update from the list.")
    try:
        r = run(pacchetto)
    except subprocess.TimeoutExpired:
        raise UpdatesError("Windows did not finish within an hour: restart the PC and look at the list again.") from None
    codice = r.returncode & 0xFFFFFFFF
    if codice not in (0, 3010):
        testo = ENDS.get(codice) or next((x.strip() for x in reversed(((r.stdout or "") + (r.stderr or "")).splitlines()) if x.strip()), "")
        raise UpdatesError(testo or f"Windows refused with code 0x{codice:08X}.")
    return {"restart": codice == 3010}


def _write(nome: str, valore: str) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, PAUSE_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, valore)


def pause(giorni: int, write: Callable[[str, str], None] = _write, adesso: Optional[datetime] = None) -> dict:
    """The same pause as Settings › Windows Update: it ends by itself, and there it can be ended before."""
    if giorni not in PAUSE_DAYS:
        raise UpdatesError("The pause is 7, 14 or 35 days.")
    ora = (adesso or datetime.now(timezone.utc)).replace(microsecond=0)
    inizio, fine = ora.strftime("%Y-%m-%dT%H:%M:%SZ"), (ora + timedelta(days=giorni)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for nome, valore in (("PauseUpdatesStartTime", inizio), ("PauseUpdatesExpiryTime", fine), ("PauseFeatureUpdatesStartTime", inizio), ("PauseFeatureUpdatesEndTime", fine),
                         ("PauseQualityUpdatesStartTime", inizio), ("PauseQualityUpdatesEndTime", fine)):
        undo.before_write(undo.HKLM, PAUSE_KEY, nome)
        write(nome, valore)
    return {"until": fine}
