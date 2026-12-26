"""The one thing to do now (2.19): the first card of the dashboard. `steps` gives the candidates in order of importance;
the page shows the first one the user has not put off. What changes by the minute (a pending restart, the space on C:)
is read from Windows at that moment, not from the last scan, which can be weeks old."""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from typing import Dict, List, Optional

STALE_DAYS = 14
LOW_GB, LOW_PCT = 15, 10
_REBOOT = ((r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending", "Windows"),
           (r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired", "Windows Update"))


def restart_pending() -> bool:
    try:
        import winreg
    except ImportError:
        return False
    for chiave, _ in _REBOOT:
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, chiave, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
            return True
        except OSError:
            continue
    return False


def live() -> dict:
    libero: Optional[float] = None
    totale: Optional[float] = None
    try:
        disco = shutil.disk_usage((os.environ.get("SystemDrive") or "C:") + "\\")
        libero, totale = disco.free / 1024 ** 3, disco.total / 1024 ** 3
    except OSError:
        pass
    return {"restart": restart_pending(), "free_gb": libero, "total_gb": totale}


def _days(iso: Optional[str], adesso: datetime) -> Optional[int]:
    try:
        return (adesso - datetime.fromisoformat(str(iso))).days
    except ValueError:
        return None


def steps(adesso_stato: dict, sicurezza: dict, scansioni: Dict[str, Optional[str]], raccomandazioni: List[dict],
          adesso: Optional[datetime] = None) -> List[dict]:
    """kind: restart (a countdown), page, scan, action (run it) or boost; target: the page or the action."""
    adesso = adesso or datetime.now()
    fuori: List[dict] = []

    def voce(ident: str, tone: str, title: str, text: str, button: str, kind: str, target: str = "") -> None:
        fuori.append({"id": ident, "tone": tone, "title": title, "text": text, "button": button, "kind": kind, "target": target})

    def migliore(aree) -> Optional[dict]:
        return next((r for r in raccomandazioni if r.get("area") in aree and r.get("action_id")), None)

    if adesso_stato.get("restart"):
        voce("restart", "warning", "Restart the PC", "Windows is waiting for a restart to finish installing updates.", "Restart in 5 minutes", "restart")
    libero, totale = adesso_stato.get("free_gb"), adesso_stato.get("total_gb")
    if libero is not None and totale and (libero < LOW_GB or 100 * libero / totale < LOW_PCT):
        voce("space", "error" if libero < LOW_GB / 3 else "warning", "Make room on C:",
             f"Only {libero:.0f} GB of {totale:.0f} GB are free: updates can fail and the PC slows down.", "See what can go", "page", "cleanup")
    if sicurezza.get("defender") is False:
        voce("defender", "error", "Turn the antivirus back on", "Real-time protection is off: nothing checks the files you open.", "Open Security", "page", "security")
    if sicurezza.get("firewall_off"):
        voce("firewall", "error", "Turn the firewall back on", "The Windows firewall is off on at least one kind of network.", "Open Security", "page", "security")
    eta = [g for g in (_days(q, adesso) for q in scansioni.values() if q) if g is not None]
    if any(scansioni.values()) and (not all(scansioni.values()) or (eta and max(eta) >= STALE_DAYS)):
        vecchia = max(eta) if eta else 0
        voce("scan", "info", "Check the PC again", f"The oldest check is {vecchia} days old." if vecchia >= STALE_DAYS else "Some areas were never checked.",
             "Scan now", "scan")
    alta = next((r for r in raccomandazioni if r.get("impact") == "high" and r.get("action_id")), None)
    media = next((r for r in raccomandazioni if r.get("impact") == "medium" and r.get("action_id")), None)
    for r in (alta, media):
        if r:
            voce("rec:" + str(r["action_id"]), "warning" if r["impact"] == "high" else "info", str(r.get("title") or ""), str(r.get("reason") or ""),
                 "Fix it", "action", str(r["action_id"]))
    manuale = next((r for r in raccomandazioni if r.get("impact") == "high" and not r.get("action_id")), None)
    if manuale:
        voce("rec:" + str(manuale.get("area")) + ":" + str(manuale.get("title"))[:60], "warning", str(manuale.get("title") or ""), str(manuale.get("reason") or ""),
             "Open the page", "page", str(manuale.get("area") or "recommendations"))
    return fuori
