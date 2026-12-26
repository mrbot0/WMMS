"""Who used the camera, the microphone and the location, and when; what each app may do (2.22).

Windows keeps this in two places. The registry (ConsentStore) has the permissions and, for each program, one use: on recent
versions it stops being updated. The full list of the last 30 days is in the database of the Capability Access Manager, which
only an administrator can open: it is copied and the copy is read, because Windows is writing in the original.

Only the capabilities listed here are read: others hold the names of web sites. A Store app is blocked with the policy that
Microsoft documents for it (AppPrivacy), so it can be undone; desktop programs have one switch for all of them, in Settings."""
from __future__ import annotations

import os
import re
import secrets
import shutil
import sqlite3
import winreg
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Set, Tuple

from . import acl, apps, traffic, undo

STORE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
HISTORY_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\CapabilityUsageHistory"
POLICY = r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy"
DAYS = 30
MAX_COPY = 400 << 20  # the database is a few MB; a fault of Windows 11 makes its log grow by gigabytes
MAX_ROWS = 20000
USES = {"webcam": "Camera", "microphone": "Microphone", "location": "Location"}
# capability -> (name, name of the policy, page of Settings)
PERMISSIONS: Dict[str, Tuple[str, str, str]] = {
    "webcam": ("Webcam", "LetAppsAccessCamera", "privacy-webcam"),
    "microphone": ("Microphone", "LetAppsAccessMicrophone", "privacy-microphone"),
    "location": ("Location", "LetAppsAccessLocation", "privacy-location"),
    "graphicsCaptureProgrammatic": ("Screenshots", "LetAppsAccessGraphicsCaptureProgrammatic", "privacy-graphicscaptureprogrammatic"),
    "broadFileSystemAccess": ("All your files", "", "privacy-broadfilesystemaccess"),
    "documentsLibrary": ("Documents", "", "privacy-documents"),
    "picturesLibrary": ("Pictures", "", "privacy-pictures"),
    "videosLibrary": ("Videos", "", "privacy-videos"),
    "contacts": ("Contacts", "LetAppsAccessContacts", "privacy-contacts"),
    "appointments": ("Calendar", "LetAppsAccessCalendar", "privacy-calendar"),
    "email": ("Email", "LetAppsAccessEmail", "privacy-email"),
    "chat": ("Messages", "LetAppsAccessMessaging", "privacy-messaging"),
    "phoneCall": ("Phone calls", "LetAppsAccessPhone", "privacy-phonecalls"),
    "phoneCallHistory": ("Call history", "LetAppsAccessCallHistory", "privacy-callhistory"),
    "userNotificationListener": ("Notifications", "LetAppsAccessNotifications", "privacy-notifications"),
    "userAccountInformation": ("Name and picture", "LetAppsAccessAccountInfo", "privacy-accountinfo"),
    "appDiagnostics": ("Other open apps", "LetAppsGetDiagnosticInfo", "privacy-appdiagnostics"),
}
STATES = {"allow": "allow", "deny": "deny", "prompt": "ask"}
FAMILY = re.compile(r"[A-Za-z0-9.\-]{3,50}_[a-z0-9]{13}")


class ConsentError(ValueError):
    status = 409


def moment(valore) -> Optional[str]:
    """A FILETIME as local time; None for 0 and for what cannot be a date."""
    try:
        secondi = int(valore) / 1e7 - 11644473600
        return datetime.fromtimestamp(secondi).isoformat(timespec="seconds") if secondi > 0 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


# ---------- the registry ----------

def _keys(radice: int, chiave: str) -> List[str]:
    try:
        with winreg.OpenKey(radice, chiave) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return []


def _values(radice: int, chiave: str) -> dict:
    try:
        with winreg.OpenKey(radice, chiave) as k:
            return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}
    except OSError:
        return {}


def _people() -> List[Tuple[int, str]]:
    """The people signed in whose settings can be read (all of them for an administrator), and the PC itself."""
    utenti = [(winreg.HKEY_USERS, f"{sid}\\{STORE}") for sid in _keys(winreg.HKEY_USERS, "") if re.fullmatch(r"S-1-(?:5-21|12-1)(?:-\d+)+", sid)]
    return [u for u in utenti if _keys(*u)] + [(winreg.HKEY_LOCAL_MACHINE, STORE)]


def read_registry(capacita: List[str]) -> Iterator[dict]:
    """One row for each program and capability: {capability, app, desktop, state, start, stop}."""
    for radice, chiave in _people():
        for c in capacita:
            base = f"{chiave}\\{c}"
            for nome in _keys(radice, base):
                if nome == "NonPackaged":
                    for p in _keys(radice, base + "\\NonPackaged"):
                        v = _values(radice, f"{base}\\NonPackaged\\{p}")
                        yield {"capability": c, "app": p.replace("#", "\\"), "desktop": True, "state": "", "start": v.get("LastUsedTimeStart"), "stop": v.get("LastUsedTimeStop")}
                elif FAMILY.fullmatch(nome):
                    v = _values(radice, f"{base}\\{nome}")
                    yield {"capability": c, "app": nome, "desktop": False, "state": STATES.get(str(v.get("Value") or "").lower(), ""), "start": v.get("LastUsedTimeStart"), "stop": v.get("LastUsedTimeStop")}


# ---------- the database of the last 30 days ----------

def database() -> Optional[Path]:
    """Where Windows says its database is: a folder of this PC, or None before Windows 11 22H2."""
    cartella = str(_values(winreg.HKEY_LOCAL_MACHINE, HISTORY_KEY).get("DatabaseRoot") or "")
    return Path(cartella) / "CapabilityAccessManager.db" if re.match(r"[A-Za-z]:\\", cartella) else None


def parse_database(percorso: Path) -> List[dict]:
    """The uses in a copy of the database: the columns are numbers that point to small tables of texts."""
    fuori: List[dict] = []
    db = sqlite3.connect(percorso)
    try:
        tabelle = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for tabella, app, testi in (("NonPackagedUsageHistory", "BinaryFullPath", "BinaryFullPaths"), ("PackagedUsageHistory", "PackageFamilyName", "PackageFamilyNames")):
            if not {tabella, testi, "Capabilities"} <= tabelle:
                continue
            segni = ",".join("?" * len(USES))
            for c, nome, inizio, fine, negato in db.execute(
                    f"SELECT c.StringValue, a.StringValue, h.LastUsedTimeStart, h.LastUsedTimeStop, h.AccessBlocked FROM {tabella} h JOIN Capabilities c ON c.ID = h.Capability "
                    f"JOIN {testi} a ON a.ID = h.{app} WHERE c.StringValue IN ({segni}) ORDER BY h.LastUsedTimeStart DESC LIMIT {MAX_ROWS}", list(USES)):
                fuori.append({"capability": c, "app": str(nome or ""), "desktop": tabella.startswith("Non"), "state": "", "start": inizio, "stop": fine, "blocked": bool(negato)})
    finally:
        db.close()
    return fuori


def read_database(dati: Path, percorso: Optional[Path] = None) -> dict:
    """{rows, state}: "read", "admin" (only an administrator can), "none" (this Windows has none), "huge" (its log grew too much), "error"."""
    origine = percorso or database()
    if origine is None:
        return {"rows": [], "state": "none", "bytes": 0}
    try:
        pesi = [os.path.getsize(p) for p in (origine, Path(f"{origine}-wal")) if os.path.exists(p)]
        if not pesi:
            os.listdir(origine.parent)  # denied and missing look the same to os.path.exists
            return {"rows": [], "state": "none", "bytes": 0}
        peso = sum(pesi)
        if peso > MAX_COPY:
            return {"rows": [], "state": "huge", "bytes": peso}
        prova = Path(dati) / ("consent-" + secrets.token_hex(8))
        acl.new_folder(prova)  # closed from the first moment, or nothing is copied: only administrators may read the original
        try:
            for coda in ("", "-wal"):
                if os.path.exists(f"{origine}{coda}"):
                    shutil.copyfile(f"{origine}{coda}", prova / f"copy.db{coda}")
            return {"rows": parse_database(prova / "copy.db"), "state": "read", "bytes": peso}
        finally:
            shutil.rmtree(prova, ignore_errors=True)
    except PermissionError:
        return {"rows": [], "state": "admin", "bytes": 0}
    except FileNotFoundError:
        return {"rows": [], "state": "none", "bytes": 0}
    except (OSError, sqlite3.Error):
        return {"rows": [], "state": "error", "bytes": 0}


# ---------- names, and what is in use now ----------

def _name(app: str, nomi: Dict[str, str]) -> str:
    if app not in nomi:
        try:
            nomi[app] = traffic.description(app) if os.path.isfile(app) else ""
        except OSError:
            nomi[app] = ""
    return nomi[app] or os.path.splitext(os.path.basename(app))[0]


def _family(app: str) -> str:
    """app-1.2.3 and app-1.2.4 are one program."""
    return re.sub(r"\\[^\\]*\d+(?:\.\d+)+[^\\]*(?=\\)", r"\\*", app.lower())


def _running(app: str, desktop: bool, aperti: List[str]) -> bool:
    if desktop:
        return os.path.normcase(app) in aperti
    famiglia, firma = app.lower().rsplit("_", 1)
    return any(f"\\windowsapps\\{famiglia}_" in p and p.split("\\windowsapps\\", 1)[1].split("\\")[0].endswith("__" + firma) for p in aperti)


def uses(righe: List[dict], aperti: List[str], adesso: Optional[datetime] = None) -> List[dict]:
    """One row for each program and capability, the last use first: how many times, how long, whether it goes on now."""
    limite = ((adesso or datetime.now()) - timedelta(days=DAYS)).isoformat(timespec="seconds")
    nomi: Dict[str, str] = {}
    gruppi: Dict[Tuple[str, str], dict] = {}
    visti = set()
    for r in righe:
        if r["capability"] not in USES or not r["app"]:
            continue
        inizio, fine = moment(r["start"]), moment(r["stop"])
        if not inizio and not r.get("blocked"):
            continue
        chiave = (r["capability"], _family(r["app"]))
        g = gruppi.setdefault(chiave, {"capability": r["capability"], "app": r["app"], "desktop": r["desktop"], "last": "", "until": None, "times": 0, "seconds": 0, "now": False, "refused": 0, "recent": []})
        if r.get("blocked"):
            g["refused"] += 1
            continue
        segno = (*chiave, inizio)
        if segno in visti:
            continue  # the last use is in the registry and in the database
        visti.add(segno)
        in_uso = not fine and _running(r["app"], r["desktop"], aperti)
        if (inizio or "") >= g["last"]:
            g.update(app=r["app"], last=inizio, until=fine)
        g["now"] = g["now"] or in_uso
        if (inizio or "") >= limite:
            durata = max(0, int((datetime.fromisoformat(fine) - datetime.fromisoformat(str(inizio))).total_seconds())) if fine else 0
            g["times"] += 1
            g["seconds"] += durata
            g["recent"].append({"start": inizio, "seconds": durata if fine else None})
    negozio = traffic.store_names(g["app"] for g in gruppi.values() if not g["desktop"])
    for g in gruppi.values():
        g["name"] = _name(g["app"], nomi) if g["desktop"] else negozio[g["app"]]
        g["system"] = g["desktop"] and g["app"].lower().startswith(os.environ.get("SystemRoot", r"C:\Windows").lower() + "\\")
        g["recent"] = sorted(g["recent"], key=lambda x: x["start"], reverse=True)[:20]
    return sorted(gruppi.values(), key=lambda g: (g["now"], g["last"]), reverse=True)


def view(dati: Path, paths: Optional[Callable[[], List[str]]] = None, registro: Callable[[List[str]], Iterator[dict]] = read_registry,
         archivio: Callable[[Path], dict] = read_database) -> dict:
    d = archivio(dati)
    righe = uses(list(registro(list(USES))) + d["rows"], [os.path.normcase(p) for p in (paths or apps.running_paths)()])
    return {"rows": righe, "source": d["state"], "bytes": d["bytes"], "days": DAYS, "last": max((r["last"] for r in righe), default="")}


# ---------- permissions ----------

def _policy(valori: dict, criterio: str, famiglia: str) -> str:
    """What the policy says of an app: "blocked", "forced", or "" when the person decides."""
    if not criterio:
        return ""

    def dentro(nome: str) -> bool:
        lista = valori.get(f"{criterio}_{nome}")
        return isinstance(lista, list) and famiglia.lower() in (str(x).lower() for x in lista)
    if dentro("ForceDenyTheseApps"):
        return "blocked"
    if dentro("ForceAllowTheseApps"):
        return "forced"
    return "" if dentro("UserInControlOfTheseApps") else {1: "forced", 2: "blocked"}.get(valori.get(criterio) or 0, "")


def permissions(registro: Callable[[List[str]], Iterator[dict]] = read_registry, criteri: Optional[dict] = None) -> dict:
    """One row for each Store app with what it may do; and for each capability the desktop programs that used it."""
    valori = _values(winreg.HKEY_LOCAL_MACHINE, POLICY) if criteri is None else criteri
    app: Dict[str, dict] = {}
    desktop: Dict[str, Set[str]] = {}
    for r in registro(list(PERMISSIONS)):
        if r["desktop"]:
            desktop.setdefault(r["capability"], set()).add(_family(r["app"]))
            continue
        riga = app.setdefault(r["app"], {"id": r["app"], "name": "", "can": {}})
        stato = _policy(valori, PERMISSIONS[r["capability"]][1], r["app"]) or r["state"]
        if stato and riga["can"].get(r["capability"]) != "allow":
            riga["can"][r["capability"]] = stato
    righe = [a for a in app.values() if a["can"]]
    nomi = traffic.store_names(a["id"] for a in righe)
    for a in righe:
        a["name"] = nomi[a["id"]]
        a["allowed"] = sum(1 for s in a["can"].values() if s in ("allow", "forced"))
    return {"apps": sorted(righe, key=lambda a: (-a["allowed"], a["name"].lower())), "desktop": {c: len(p) for c, p in desktop.items()},
            "permissions": [{"id": c, "name": n, "policy": bool(p)} for c, (n, p, _) in PERMISSIONS.items()]}


def page(capacita: str) -> str:
    """The page of Settings where a permission is decided."""
    if capacita not in PERMISSIONS:
        raise ConsentError("Unknown permission.")
    return "ms-settings:" + PERMISSIONS[capacita][2]


def _write(nome: str, valore, tipo: int) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, POLICY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, nome, 0, tipo, valore)


def _delete(nome: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, nome)
    except FileNotFoundError:
        pass


def block(famiglia: str, capacita: str, acceso: bool, criteri: Optional[dict] = None, write: Callable[[str, object, int], None] = _write, delete: Callable[[str], None] = _delete) -> dict:
    """Blocks a permission of a Store app for everyone on this PC, or gives the choice back to the person."""
    if not isinstance(famiglia, str) or not FAMILY.fullmatch(famiglia):
        raise ConsentError("Only a Store app can be blocked one by one: desktop programs have one switch for all, in Settings.")
    if capacita not in PERMISSIONS or not PERMISSIONS[capacita][1]:
        raise ConsentError("Windows has no block for this permission: change it in Settings.")
    criterio = PERMISSIONS[capacita][1]
    valori = _values(winreg.HKEY_LOCAL_MACHINE, POLICY) if criteri is None else criteri
    if valori.get(criterio) in (1, 2):
        raise ConsentError("The administrator of this PC already decides this permission for every app.")
    nome = criterio + "_ForceDenyTheseApps"
    grezza = valori.get(nome)
    lista = [str(x) for x in grezza if str(x)] if isinstance(grezza, list) else []
    nuova = [x for x in lista if x.lower() != famiglia.lower()] + ([famiglia] if acceso else [])
    undo.before_write(undo.HKLM, POLICY, nome)
    if nuova:
        write(nome, nuova, winreg.REG_MULTI_SZ)
        if criterio not in valori:
            undo.before_write(undo.HKLM, POLICY, criterio)
            write(criterio, 0, winreg.REG_DWORD)  # the person decides for all the others
    else:
        delete(nome)
        if valori.get(criterio) == 0 and not any(valori.get(f"{criterio}_{x}") for x in ("ForceAllowTheseApps", "UserInControlOfTheseApps")):
            undo.before_write(undo.HKLM, POLICY, criterio)
            delete(criterio)  # or Settings keeps saying that the organization decides
    return {"app": famiglia, "permission": capacita, "blocked": acceso}
