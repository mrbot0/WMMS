"""2.22, privacy, programs and updates: who used camera and microphone, what the apps may do, stolen passwords, quarantine;
several programs removed or installed together, moving to a new PC; one update of Windows removed, copy of the drivers.
AgentCare is mixed into Agent, HandlerCare into Handler (api.py); permissions.py merges RULES.

What takes minutes runs in a list (bulk.Queue) that the page asks about, with one row in History for the whole list."""
from __future__ import annotations

import base64
import json
import platform
import re
import subprocess
from datetime import datetime
from typing import Any, Callable, List, Optional

from .. import APP_NAME
from ..agent import accounts, apps, appsettings, bulk, centralmove, consent, driverstore, pcmove, processes, pwned, quarantine, restore, suspicious, traffic, winupdates
from .errors import ApiError

ERRORS = (consent.ConsentError, pwned.PwnedError, quarantine.QuarantineError, bulk.BulkError, pcmove.MoveError, centralmove.MoveError, winupdates.UpdatesError, driverstore.DriversError)
RESTART = "Restart the PC to finish."


class AgentCare:
    """Mixed into Agent; the parts are made the first time they are used (AgentSpeed._part)."""
    _part: Any

    @property
    def removals(self) -> bulk.Queue:
        return self._part("removals", lambda: bulk.Queue(bulk.remover()))

    @property
    def installs(self) -> bulk.Queue:
        return self._part("installs", lambda: bulk.Queue(bulk.installer()))

    @property
    def upkeep(self) -> bulk.Queue:
        """Updates of Windows and drivers: one job at a time, Windows would refuse the second."""
        return self._part("upkeep", lambda: bulk.Queue(lambda voce, coda: voce["do"]()))

    def _listed(self, azione: str, descrizione: str, coda: bulk.Queue, voci: List[dict], finito: Optional[Callable[[dict], None]] = None,
                punto: bool = False, senza_punto: bool = False) -> dict:
        """The rules of a manual change (administrator, never in preview, restore point) for a list that goes on in the background."""
        agente: Any = self
        agente._guard_changes()
        if coda.active:
            raise ApiError(409, "A list is already running: wait for it, or stop it.")
        corsa = agente.store.open_run(agente.machine_id, azione, "manual")
        if agente.preview:
            agente.store.close_run(corsa, "preview", f"{descrizione} (preview: nothing changed)", 0, "")
            return {"preview": True}
        protezione = None
        if punto and not senza_punto and agente.store.settings().get("restore_before_changes") != "0":
            try:
                protezione = restore.ensure_point(descrizione)
            except (restore.RestoreError, OSError, subprocess.SubprocessError) as errore:
                agente.store.close_run(corsa, "error", f"{descrizione}: not done, no restore point ({errore})", 0, "")
                raise ApiError(412, f"No restore point, nothing was changed. {errore}") from None

        def chiudi(stato: dict) -> None:
            righe = stato["items"]
            male = [v for v in righe if v["state"] != "done"]
            nota = descrizione + (f" · {len(righe) - len(male)} of {len(righe)} done" if len(righe) > 1 else "") + "".join(f" · {v['name']}: {v['text']}" for v in male[:3])
            try:
                if finito:
                    finito(stato)
            finally:
                agente.store.close_run(corsa, "ok" if not male else "error" if len(male) == len(righe) else "warning", nota[:500], 0, json.dumps(righe, ensure_ascii=False))
        try:
            esito = coda.start(voci, on_done=chiudi)
        except bulk.BulkError as errore:
            agente.store.close_run(corsa, "error", f"{descrizione}: {errore}", 0, "")
            raise ApiError(409, str(errore)) from None
        return dict(esito, **({"restore_point": protezione["seq"]} if protezione else {}))

    # ---------- programs ----------

    def remove_programs(self, ids: Any, senza_punto: bool) -> dict:
        agente: Any = self
        if not isinstance(ids, list) or not ids or len(ids) > bulk.MAX_ITEMS or not all(isinstance(i, str) for i in ids):
            raise ApiError(400, f"Choose from 1 to {bulk.MAX_ITEMS} programs.")
        voci = []
        for i in dict.fromkeys(ids):
            a = agente._installed(i)
            if not a["uninstall"] or a["broken"]:
                raise ApiError(409, f"{a['name']} has no uninstaller: use Remove entry if the program is already gone.")
            if a["name"] == APP_NAME:  # it would close the console that works through the list
                raise ApiError(409, "This console is not removed with a list: use Settings › This agent › Uninstall.")
            voci.append({"id": a["id"], "name": a["name"], "app": a})
        agente._uninstalls.pop("list", None)

        def avanzi(stato: dict) -> None:
            tolti = {v["id"] for v in stato["items"] if v["state"] == "done"}
            installati = apps.read_installed()
            trovati = {a["id"]: dict(a, program=v["name"]) for v in voci if v["id"] in tolti for a in apps.leftovers(v["app"], installati)}
            agente._uninstalls["list"] = {"app": {"name": f"{len(tolti)} program(s)"}, "pid": None, "started": 0.0, "leftovers": list(trovati.values())}
            with agente._apps_lock:
                agente._apps = None  # the next visit scans again
        nomi = ", ".join(v["name"] for v in voci)
        return self._listed("apps.uninstall", f"Uninstall {len(voci)} program(s): {nomi}"[:300], self.removals, voci, avanzi, punto=True, senza_punto=senza_punto)

    def removals_view(self) -> dict:
        agente: Any = self
        stato = self.removals.status()
        return dict(stato, leftovers=[] if stato["active"] else agente._uninstalls.get("list", {}).get("leftovers", []))

    def forget_removals(self) -> None:
        agente: Any = self
        agente._uninstalls.pop("list", None)

    def install_programs(self, ids: Any) -> dict:
        voci = bulk.choose(ids)
        agente: Any = self

        def fatto(_: dict) -> None:
            with agente._apps_lock:
                agente._apps = None
        return self._listed("apps.install", f"Install {len(voci)} program(s): {', '.join(v['name'] for v in voci)}"[:300], self.installs, voci, fatto)

    # ---------- updates and drivers ----------

    def upkeep_start(self, azione: str, descrizione: str, fai: Callable[[], str], punto: bool = False, senza_punto: bool = False) -> dict:
        return self._listed(azione, descrizione, self.upkeep, [{"id": azione, "name": descrizione, "do": lambda: ("done", fai())}], punto=punto, senza_punto=senza_punto)


class HandlerCare:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    user: Optional[dict]
    _body: Any
    _json: Any
    _send: Any
    _confirmed: Any
    _check_change: Any

    def _care(self, funzione, *a, **k):
        try:
            return funzione(*a, **k)
        except ERRORS as errore:
            raise ApiError(getattr(errore, "status", 409), str(errore)) from None
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(502, (getattr(errore, "strerror", None) or str(errore))[:300]) from None

    def _care_change(self, action_id: str, descrizione: str, cambia) -> dict:
        def protetto() -> dict:
            try:
                return cambia()
            except ERRORS as errore:
                raise processes.ControlError(str(errore)) from None
        return self.agent._logged_change(action_id, descrizione, protetto)

    def _audit(self, evento: str, cosa: str) -> None:
        self.agent.accounts.audit((self.user or {}).get("username", "local"), evento, cosa[:200], "")

    # ---------- privacy ----------

    def privacy_uses(self, query):
        self._json(200, dict(self._care(consent.view, self.agent.data_dir), admin=self.agent.admin))

    def privacy_permissions(self, query):
        self._json(200, dict(self._care(consent.permissions), admin=self.agent.admin))

    def privacy_block(self, query):
        corpo = self._body()
        app, permesso, blocca = str(corpo.get("app") or ""), str(corpo.get("permission") or ""), corpo.get("on") is True
        if blocca:
            self._confirmed(corpo, "security.app_permission", "moderate")
        else:
            self._check_change("security.app_permission", "security", "moderate", corpo)
        nome, app_nome = consent.PERMISSIONS.get(permesso, ("",))[0], traffic.store_names([app])[app][:80]
        self._json(200, self._care_change("security.app_permission", f"{nome} {'blocked' if blocca else 'no longer blocked'} for {app_nome}", lambda: consent.block(app, permesso, blocca)))

    def privacy_settings(self, query):
        """Opens the page of Settings on the PC."""
        pagina = self._care(consent.page, str(self._body().get("permission") or ""))
        self._care(subprocess.Popen, ["explorer.exe", pagina])
        self._json(200, {"ok": True})

    def privacy_password(self, query):
        if not appsettings.allowed(self.agent.data_dir, "pwned"):
            raise ApiError(409, "This check needs the internet, and the connections of the console are off (Settings › Privacy).")
        inizio = self._body().get("start")
        if not isinstance(inizio, str) or not re.fullmatch(r"[0-9A-F]{5}", inizio):
            raise ApiError(400, "Only the first five characters of the fingerprint are accepted.")
        self._json(200, {"found": self._care(pwned.ending, inizio)})

    # ---------- quarantine ----------

    def quarantine_get(self, query):
        self._json(200, {"files": quarantine.entries(self.agent.data_dir)})

    def quarantine_put(self, query):
        corpo = self._body()
        self._confirmed(corpo, "security.quarantine", "moderate")
        percorso = str(corpo.get("path") or "")
        riga = next((r for r in (suspicious.last(self.agent.data_dir) or {}).get("rows", []) if r.get("path") == percorso), None)
        if riga is None:
            raise ApiError(404, "Choose a program from the list of the last check.")
        self._care(quarantine.check, percorso)
        self._json(200, self._care_change("security.quarantine", f"{riga['name']} put in quarantine",
                                          lambda: quarantine.isolate(self.agent.data_dir, percorso, riga.get("sha256", ""), "; ".join(riga.get("reasons") or []))))

    def _quarantined(self, corpo: dict) -> dict:
        voce = next((v for v in quarantine.entries(self.agent.data_dir) if v["id"] == corpo.get("id")), None)
        if voce is None:
            raise ApiError(404, "This program is no longer in the quarantine.")
        return voce

    def quarantine_restore(self, query):
        corpo = self._body()
        self._confirmed(corpo, "security.quarantine", "moderate")
        voce = self._quarantined(corpo)
        self._json(200, self._care_change("security.quarantine", f"{voce['name']} taken out of the quarantine", lambda: quarantine.restore(self.agent.data_dir, voce["id"])))

    def quarantine_delete(self, query):
        corpo = self._body()
        self._confirmed(corpo, "security.quarantine", "moderate")
        voce = self._quarantined(corpo)
        self._json(200, self._care_change("security.quarantine_delete", f"{voce['name']} deleted from the quarantine", lambda: quarantine.erase(self.agent.data_dir, voce["id"])))

    # ---------- programs ----------

    def bulk_get(self, query):
        self._json(200, self.agent.removals_view())

    def bulk_start(self, query):
        corpo = self._body()
        self._confirmed(corpo, "apps.uninstall", "moderate")
        self._json(202, self.agent.remove_programs(corpo.get("ids"), corpo.get("no_restore_point") is True))

    def bulk_skip(self, query):
        self._json(200, self.agent.removals.skip())

    def bulk_stop(self, query):
        """While it runs: no more after this one. When it is over: the list and what was left behind are forgotten."""
        if not self.agent.removals.active:
            self.agent.forget_removals()
        self._json(200, self.agent.removals.stop())

    def bulk_leftovers(self, query):
        self._json(200, self.agent.clean_leftovers("list", self._body().get("ids")))

    def packs_get(self, query):
        self._json(200, {"packs": bulk.packs(), "state": self.agent.installs.status()})

    def packs_start(self, query):
        corpo = self._body()
        self._confirmed(corpo, "apps.install", "moderate")
        self._json(202, self._care(self.agent.install_programs, corpo.get("ids")))

    def packs_stop(self, query):
        self._json(200, self.agent.installs.stop())

    # ---------- the new PC ----------

    def _file(self) -> tuple:
        corpo = self._body()
        try:
            blob = base64.b64decode(str(corpo.get("file") or ""), validate=True)
        except ValueError:
            raise ApiError(400, "Choose the file made on the other PC.") from None
        return corpo, self._care(pcmove.unseal, blob, str(corpo.get("password") or ""))

    def _console_allowed(self) -> None:
        """The settings of this console go out and come in only for who may back them up and restore them (Settings)."""
        if self.user is not None and not accounts.has(self.user, "data.backup"):
            raise ApiError(403, "Your role does not allow taking or bringing the settings of this console.")

    def pcmove_export(self, query):
        corpo = self._body()
        if isinstance(corpo.get("parts"), list) and "console" in corpo["parts"]:
            self._console_allowed()
        password = str(corpo.get("password") or "")
        self._care(centralmove.seal, password, b"")  # a password that is too short is refused before the minute of work
        agente = self.agent
        dati, mancano = self._care(pcmove.collect, corpo.get("parts"), lambda: pcmove.console_export(agente.data_dir, agente.store))
        self._audit("apps.pc_move_export", ", ".join(str(p) for p in corpo["parts"]))
        nome = f"{re.sub(r'[^A-Za-z0-9_-]', '', platform.node()) or 'PC'}-{datetime.now().strftime('%Y%m%d')}.wmmpc"
        self._json(200, {"name": nome, "file": base64.b64encode(self._care(pcmove.seal, dati, password)).decode("ascii"), "summary": pcmove.summary(dati), "missing": mancano})

    def pcmove_inspect(self, query):
        self._json(200, pcmove.summary(self._file()[1]))

    def pcmove_apply(self, query):
        corpo, dati = self._file()
        self._confirmed(corpo, "apps.pc_move", "moderate")
        scelti = self._care(pcmove.choose, dati, corpo.get("choices"))
        if scelti["programs"] and self.agent.installs.active:
            raise ApiError(409, "A list is already running: wait for it, or stop it.")
        console = scelti.pop("console", None)
        if console:
            self._console_allowed()

        def cambia() -> dict:
            esito = pcmove.apply(scelti)
            if console:
                try:
                    r = appsettings.import_config(self.agent.data_dir, console, self.agent.store, None, (self.user or {}).get("username", "local"), self.user)
                    esito = {"done": esito["done"] + 1, "errors": esito["errors"] + [f"Settings of this console, not brought: {x}" for x in r["skipped"]]}
                except (OSError, ValueError, TypeError) as errore:
                    esito["errors"].append(f"Settings of this console: {errore}"[:300])
            return esito
        altro = bool(console) or any(v for k, v in scelti.items() if k != "programs")
        esito = self._care_change("apps.pc_move", f"Settings of {dati['pc'] or 'another PC'} brought to this PC", cambia) if altro else {"done": 0, "errors": []}
        if scelti["programs"]:
            esito = dict(esito, installs=self._care(self.agent.install_programs, scelti["programs"]))
        self._json(200, esito)

    # ---------- updates of Windows and drivers ----------

    def upkeep_get(self, query):
        self._json(200, self.agent.upkeep.status())

    def winupdates_get(self, query):
        self._json(200, {"updates": self._care(winupdates.installed, self.agent.admin), "admin": self.agent.admin, "pauses": list(winupdates.PAUSE_DAYS)})

    def winupdates_remove(self, query):
        corpo = self._body()
        self._confirmed(corpo, "updates.remove", "high")
        pacchetto, kb = str(corpo.get("package") or ""), str(corpo.get("kb") or "")
        if not winupdates.PACKAGE.fullmatch(pacchetto) or not re.fullmatch(r"(KB\d{6,8})?", kb):
            raise ApiError(400, "Choose an update from the list.")
        self._json(202, self.agent.upkeep_start("updates.remove", f"Remove the update {kb or pacchetto.split('~')[0]}", lambda: RESTART if winupdates.remove(pacchetto)["restart"] else "",
                                                punto=True, senza_punto=corpo.get("no_restore_point") is True))

    def winupdates_pause(self, query):
        corpo = self._body()
        self._confirmed(corpo, "updates.pause", "moderate")
        giorni = corpo.get("days")
        if giorni not in winupdates.PAUSE_DAYS:
            raise ApiError(400, "The pause is 7, 14 or 35 days.")
        self._json(200, self._care_change("updates.pause", f"Updates of Windows paused for {giorni} days", lambda: winupdates.pause(giorni)))

    def drivers_get(self, query):
        self._json(200, {"backups": self._care(driverstore.backups, self.agent.data_dir), "places": self._care(driverstore.places, self.agent.data_dir), "admin": self.agent.admin})

    def drivers_export(self, query):
        corpo = self._body()
        self._confirmed(corpo, "updates.driver_backup", "safe")
        posto = str(corpo.get("place") or "here")

        def fai() -> str:
            r = driverstore.export(self.agent.data_dir, posto)
            return f"{r['drivers']} drivers copied to {r['path']}"
        self._json(202, self.agent.upkeep_start("updates.driver_backup", "Copy of the drivers", fai))

    def drivers_restore(self, query):
        corpo = self._body()
        self._confirmed(corpo, "updates.driver_restore", "high")
        ident, scelti = str(corpo.get("id") or ""), corpo.get("drivers")
        if scelti is not None and not (isinstance(scelti, list) and scelti and all(isinstance(x, str) for x in scelti)):
            raise ApiError(400, "Choose at least one driver of this copy.")

        def fai() -> str:
            r = driverstore.restore(self.agent.data_dir, ident, scelti)
            return " ".join([f"{r['done']} drivers put back.", *r["errors"][:3], *([RESTART] if r["restart"] else [])])
        self._json(202, self.agent.upkeep_start("updates.driver_restore", "Drivers put back from a copy", fai, punto=True, senza_punto=corpo.get("no_restore_point") is True))

    def drivers_delete(self, query):
        corpo = self._body()
        self._confirmed(corpo, "updates.driver_delete", "moderate")
        ident = str(corpo.get("id") or "")
        self._json(200, self._care_change("updates.driver_delete", "Copy of the drivers deleted", lambda: driverstore.erase(self.agent.data_dir, ident)))


CARE_ROUTES = [
    ("GET", "/privacy/uses", HandlerCare.privacy_uses),
    ("GET", "/privacy/permissions", HandlerCare.privacy_permissions),
    ("POST", "/privacy/block", HandlerCare.privacy_block),
    ("POST", "/privacy/settings", HandlerCare.privacy_settings),
    ("POST", "/privacy/password", HandlerCare.privacy_password),
    ("GET", "/security/quarantine", HandlerCare.quarantine_get),
    ("POST", "/security/quarantine", HandlerCare.quarantine_put),
    ("POST", "/security/quarantine/restore", HandlerCare.quarantine_restore),
    ("POST", "/security/quarantine/delete", HandlerCare.quarantine_delete),
    ("GET", "/apps/bulk", HandlerCare.bulk_get),
    ("POST", "/apps/bulk", HandlerCare.bulk_start),
    ("POST", "/apps/bulk/skip", HandlerCare.bulk_skip),
    ("POST", "/apps/bulk/stop", HandlerCare.bulk_stop),
    ("POST", "/apps/bulk/leftovers", HandlerCare.bulk_leftovers),
    ("GET", "/apps/packs", HandlerCare.packs_get),
    ("POST", "/apps/packs", HandlerCare.packs_start),
    ("POST", "/apps/packs/stop", HandlerCare.packs_stop),
    ("POST", "/pc-move/export", HandlerCare.pcmove_export),
    ("POST", "/pc-move/inspect", HandlerCare.pcmove_inspect),
    ("POST", "/pc-move/apply", HandlerCare.pcmove_apply),
    ("GET", "/updates/job", HandlerCare.upkeep_get),
    ("GET", "/updates/installed", HandlerCare.winupdates_get),
    ("POST", "/updates/remove", HandlerCare.winupdates_remove),
    ("POST", "/updates/pause", HandlerCare.winupdates_pause),
    ("GET", "/drivers/backups", HandlerCare.drivers_get),
    ("POST", "/drivers/backups", HandlerCare.drivers_export),
    ("POST", "/drivers/restore", HandlerCare.drivers_restore),
    ("POST", "/drivers/delete", HandlerCare.drivers_delete),
]

_S, _A, _U = "view.security", ("view.apps", "apps.manage"), "view.updates"
_MOVE = ("view.apps", "apps.manage", "settings.edit", "run.network.moderate")  # the file holds the passwords of the Wi-Fi; the settings of the console also need data.backup
RULES = {
    "privacy_uses": _S, "privacy_permissions": _S, "privacy_block": (_S, "run.security.moderate"), "privacy_settings": (_S, "run.security.safe"), "privacy_password": _S,
    "quarantine_get": _S, "quarantine_put": (_S, "run.security.moderate"), "quarantine_restore": (_S, "run.security.moderate"), "quarantine_delete": (_S, "run.security.moderate"),
    "bulk_get": "view.apps", "bulk_start": _A, "bulk_skip": _A, "bulk_stop": _A, "bulk_leftovers": _A, "packs_get": "view.apps", "packs_start": _A, "packs_stop": _A,
    "pcmove_export": _MOVE, "pcmove_inspect": _MOVE, "pcmove_apply": _MOVE,
    "upkeep_get": _U, "winupdates_get": _U, "winupdates_remove": (_U, "run.updates.high"), "winupdates_pause": (_U, "run.updates.moderate"),
    "drivers_get": _U, "drivers_export": (_U, "run.updates.safe"), "drivers_restore": (_U, "run.updates.high"), "drivers_delete": (_U, "run.updates.moderate"),
}
