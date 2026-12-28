"""Agent features that live apart from the core API: Applications (scan, uninstall, leftovers, Store apps, browser
caches, updates, rules), System Restore, alerts by email and Telegram, program updates and the PCs of the network.
wmm/server/api.py mixes these classes into Agent and Handler and appends FEATURE_ROUTES to its routes."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time

import hashlib
from concurrent.futures import ThreadPoolExecutor
import sys

import wmm

from ..agent import (accounts, actions, advisor, apps, appsettings, assistant, boost, boot, crashes, custom_tools, diagnose, digest, drift, early_warning, fleet, goodconfig,
                     kev, netscan, notify, phone, process_audit, radio, registry, restore, service_audit, shutdown, suspicious, symptoms, trends, undo, updater, upnp, watch)
import ottimizza_pc as op  # noqa: E402  (after wmm, which puts the suite folder on the path)
from typing import Any, Optional  # noqa: E402
from ..agent.areas import See, everything, hidden, sees
from ..agent.jobs import RunInProgress
from .errors import ApiError


def _chosen(corpo: dict, chiave: str, messaggio: str):
    """The names in the request and the ones the user confirmed one by one: lists of short texts, nothing else."""
    def testi(valore) -> bool:
        return isinstance(valore, list) and len(valore) <= 200 and all(isinstance(n, str) and 0 < len(n) <= 256 for n in valore)
    nomi, confermati = corpo.get(chiave), corpo.get("confirmed") or []
    if not nomi or not testi(nomi) or not testi(confermati):
        raise ApiError(400, messaggio)
    return nomi, confermati


class AgentFeatures:
    # Set by Agent (api.py), which this class is a part of.
    admin: bool
    preview: bool
    data_dir: Any
    accounts: Any
    jobs: Any
    store: Any
    machine_id: Any
    tasks: Any

    # ---------- applications ----------

    def apps(self, refresh: bool = False) -> dict:
        """The last applications scan; the first call (or refresh) scans, which takes a few seconds."""
        with self._apps_lock:
            if refresh or self._apps is None:
                self._apps = apps.scan(self._context())
                self._alert_unsafe(self._apps)
            return self._apps

    def _alert_unsafe(self, dati: dict) -> None:
        """An alert when the set of unsafe programs changes (the same set is not reported again for a day)."""
        rischio = [a for a in dati.get("apps", []) if a.get("status") == "risk"]
        if not rischio or self.preview:
            return
        nomi = sorted(f"{a['name']} {a.get('version', '')}".strip() for a in rischio)
        firma = hashlib.sha1("|".join(nomi).encode("utf-8")).hexdigest()[:12]
        testo = "Unsafe programs on this PC:\n" + "\n".join("- " + n for n in nomi[:20]) + "\n\nOpen Applications in the console to update or remove them."
        notify.safe_event(self.data_dir, "unsafe_apps", testo, gruppo=firma)

    def _alert_disk(self, system: dict) -> None:
        """An alert when the system drive has less than 10% or 10 GB free."""
        if self.preview:
            return
        for volume in system.get("volumes") or []:
            libero, totale = volume.get("free_gb"), volume.get("total_gb")
            if volume.get("letter") == "C" and libero is not None and totale and (libero < 10 or libero / totale < 0.10):
                notify.safe_event(self.data_dir, "disk_low", f"Drive C: has {libero:.1f} GB free of {totale:.0f} GB "
                                  f"({libero / totale:.0%}). Open Cleanup and Storage in the console to free space.", gruppo="C")

    # ---------- network scanner (read-only) ----------

    def network_devices(self) -> dict:
        return netscan.for_data_dir(self.data_dir).last() or {"devices": [], "networks": [], "scanned": None, "missing": []}

    def scan_interfaces(self) -> dict:
        """The interfaces each scanner can use, the active one marked as the default."""
        with ThreadPoolExecutor(max_workers=3) as pool:
            rete, wifi, bt = pool.submit(netscan.local_networks), pool.submit(radio.wifi_interfaces), pool.submit(radio.bluetooth_radios)
            return {"devices": rete.result(), "wifi": wifi.result(), "bluetooth": bt.result()}

    # ---------- service analysis ----------

    def services_audit(self) -> dict:
        """A fresh analysis of the services of this PC (read-only, so it also runs in preview mode)."""
        agente: Any = self  # a mixin of Agent, which has _context and _logged_change
        return service_audit.collect(agente._context())

    def services_audit_apply(self, corpo: dict) -> dict:
        """Applies the chosen findings. Only services the analysis proposes right now can be changed, each to its own
        target, through the service backup; a restore point comes first, as for every manual change."""
        nomi, confermati = _chosen(corpo, "services", "Choose the services to change.")
        agente: Any = self  # a mixin of Agent, which has _context and _logged_change
        analisi = service_audit.collect(agente._context())
        proposti = {f["name"]: f for f in analisi["findings"]}
        estranei = [n for n in nomi if n not in proposti]
        if estranei:
            raise ApiError(400, f"Not proposed by the analysis of this PC (already changed, or not safe to change): {', '.join(estranei[:5])}.")
        scelti = [proposti[n] for n in dict.fromkeys(nomi)]
        mancanti = [f for f in scelti if f["impact"] != "low" and f["name"] not in confermati]
        if mancanti:  # updaters, helpers...: refused before anything happens, whoever sent the request
            raise ApiError(409, str(service_audit.ConfirmationNeeded(mancanti)))

        def cambia():
            undo.before_services(nomi)
            esito = service_audit.apply(op.Contesto(anteprima=False), scelti, nomi, confermati)
            letti = service_audit.verify(scelti)
            return {"status": esito.stato.value, "note": esito.nota, "changed": [v["name"] for v in letti if v["ok"]],
                    "failed": [v["display"] for v in letti if not v["ok"]]}
        descrizione = f"Services: {len(scelti)} changed after the analysis ({', '.join(f['display'] for f in scelti[:4])}{'...' if len(scelti) > 4 else ''})"
        return agente._logged_change("services.audit", descrizione, cambia, punto=True, senza_punto=corpo.get("no_restore_point") is True)

    # ---------- process analysis and Boost ----------

    def processes_audit(self) -> dict:
        """Which running programs can be closed, and what is lost (read-only)."""
        agente: Any = self
        return process_audit.collect(agente.procs.processes()["processes"])

    def processes_audit_end(self, corpo: dict) -> dict:
        """Closes the chosen programs. Only what the analysis proposes right now; high-impact ones only if confirmed."""
        ids, confermati = _chosen(corpo, "programs", "Choose the programs to close.")
        agente: Any = self
        proposti = {f["id"]: f for f in self.processes_audit()["findings"]}
        estranei = [i for i in ids if i not in proposti]
        if estranei:
            raise ApiError(400, f"Not proposed by the analysis any more (closed, or in use now): {', '.join(i.split(':')[-1] for i in estranei[:5])}.")
        scelti = [proposti[i] for i in dict.fromkeys(ids)]
        mancanti = [f for f in scelti if f["impact"] != "low" and f["id"] not in confermati]
        if mancanti:
            raise ApiError(409, str(process_audit.ConfirmationNeeded(mancanti)))
        descrizione = f"Close {len(scelti)} unused programs ({', '.join(f['name'] for f in scelti[:4])}{'...' if len(scelti) > 4 else ''})"
        return agente._logged_change("performance.end_process", descrizione, lambda: process_audit.end(scelti, ids, confermati))

    def boost(self, fresh: bool = False) -> dict:
        """The ten checks of the homepage. The service analysis takes seconds: the answer is kept for half an hour, or
        until something is run or changed on this PC."""
        agente: Any = self
        with agente._boost_lock:
            ultime = agente.store.runs(agente.machine_id, limit=1)
            ultima = ultime[0]["id"] if ultime else None
            pronta = agente._boost_cache
            if not fresh and pronta and pronta["run"] == ultima and time.monotonic() - pronta["at"] < 1800:
                return pronta["data"]

            def prova(leggi):
                try:
                    return leggi()
                except (OSError, ValueError, subprocess.SubprocessError):
                    return None  # that check says it is unknown, the others still answer
            with ThreadPoolExecutor(max_workers=2) as pool:
                servizi, processi = pool.submit(prova, self.services_audit), pool.submit(prova, self.processes_audit)
                pulizia = agente.store.last_scan(agente.machine_id, "cleanup")
                dati = boost.analyze(processi.result(), servizi.result(), ((pulizia or {}).get("data") or {}).get("recoverable_bytes"))
            dati["analysed"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            agente._boost_cache = {"run": ultima, "at": time.monotonic(), "data": dati}
            return dati

    def network_scan(self, alias=None) -> dict:
        """Scans the local network of one adapter (the active one by default); read-only, so it also runs in preview mode."""
        if alias is not None and (not isinstance(alias, str) or len(alias) > 256):
            raise ApiError(400, "Invalid adapter name.")
        if not self._netscan_lock.acquire(blocking=False):
            raise ApiError(409, "A network scan is already running.")
        task_id = self.tasks.start("scan", "Network scan", 2)
        stato = "error"
        try:
            esito = netscan.for_data_dir(self.data_dir).run(progress=lambda testo: self.tasks.step(task_id, testo), alias=alias or None)
            stato = "ok"
            return esito
        except ValueError as errore:  # an adapter that is not there (unplugged since the page loaded)
            raise ApiError(400, str(errore)) from None
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"The network scan failed: {errore}") from None
        finally:
            self.tasks.finish(task_id, stato)
            self._netscan_lock.release()

    # ---------- Wi-Fi and Bluetooth scanners (read-only) ----------

    def radio_last(self, tipo: str) -> dict:
        scanner = radio.for_data_dir(self.data_dir)
        dati = scanner.last_wifi() if tipo == "wifi" else scanner.last_bluetooth()
        return dati or {"networks": [], "devices": [], "scanned": None}

    def radio_scan(self, tipo: str, nome=None) -> dict:
        """Listens for Wi-Fi networks or Bluetooth devices nearby; nothing is joined or paired, so it runs in preview too.
        Wi-Fi uses the chosen adapter (the connected one by default); Windows always searches Bluetooth with its active adapter."""
        if nome is not None and (not isinstance(nome, str) or len(nome) > 256):
            raise ApiError(400, "Invalid adapter name.")
        if not self._netscan_lock.acquire(blocking=False):
            raise ApiError(409, "Another scan is already running.")
        task_id = self.tasks.start("scan", "Wi-Fi scan" if tipo == "wifi" else "Bluetooth scan", 1)
        stato = "error"
        try:
            scanner = radio.for_data_dir(self.data_dir)
            esito = scanner.run_wifi(nome or None) if tipo == "wifi" else scanner.run_bluetooth()
            if tipo == "bluetooth":
                self.radio_followers_alert(esito)
            stato = "warning" if esito.get("error") else "ok"
            return esito
        except ValueError as errore:  # an adapter that is not there (unplugged since the page loaded)
            raise ApiError(400, str(errore)) from None
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"The scan failed: {errore}") from None
        finally:
            self.tasks.finish(task_id, stato)
            self._netscan_lock.release()

    def radio_followers_alert(self, dati: dict) -> None:
        """An alert when a Bluetooth scan from the console finds unknown devices that keep showing up."""
        seguaci = [d for d in dati.get("devices", []) if d.get("follower")]
        if seguaci and not self.preview:
            testo = "Unknown Bluetooth devices keep showing up near this PC:\n" + "\n".join(
                f"- {d['address']} {d.get('name') or d.get('kind')}, {d.get('sightings')} scans in {d.get('span_minutes')} min" for d in seguaci[:10])
            notify.safe_event(self.data_dir, "bt_follower", testo, gruppo=",".join(sorted(d["address"] for d in seguaci))[:200])

    def bluetooth_ignore(self, corpo: dict) -> dict:
        indirizzo = str(corpo.get("address") or "").upper()
        if not re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}", indirizzo):
            raise ApiError(400, "Invalid Bluetooth address.")
        return radio.for_data_dir(self.data_dir).ignore_bluetooth(indirizzo, corpo.get("ignore", True) is not False)

    def wifi_history(self) -> dict:
        return radio.for_data_dir(self.data_dir).wifi_history()

    # ---------- router exposure (UPnP, read-only) ----------

    @property
    def _upnp_path(self):
        return self.data_dir / "upnp.json"

    def upnp_last(self) -> dict:
        try:
            return json.loads(self._upnp_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"scanned": None, "router": None, "mappings": []}

    def upnp_scan(self) -> dict:
        if not self._netscan_lock.acquire(blocking=False):
            raise ApiError(409, "Another scan is already running.")
        task_id = self.tasks.start("scan", "Router ports (UPnP)", 1)
        stato = "error"
        try:
            dati = upnp.read((netscan.for_data_dir(self.data_dir).last() or {}).get("devices"))
            self._upnp_path.parent.mkdir(parents=True, exist_ok=True)
            self._upnp_path.write_text(json.dumps(dati), encoding="utf-8")
            stato = "warning" if dati.get("risky") else "ok"
            return dati
        except OSError as errore:
            raise ApiError(500, f"The router could not be read: {errore}") from None
        finally:
            self.tasks.finish(task_id, stato)
            self._netscan_lock.release()

    # ---------- search by symptom, precise undo ----------

    @staticmethod
    def symptom_search(testo: str) -> dict:
        if len(testo) > 200:
            raise ApiError(400, "The text is too long.")
        if not testo.strip():
            return {"query": "", "matches": [], "symptoms": symptoms.all_symptoms(actions.CATALOG)}
        return {"query": testo, "matches": symptoms.search(testo, actions.CATALOG)}

    def undo_run(self, run_id: int) -> dict:
        self._guard_changes()
        try:
            esito = self.jobs.undo_run(run_id)
        except KeyError:
            raise ApiError(404, "Run not found.") from None
        except ValueError as errore:
            raise ApiError(409, str(errore)) from None
        except RunInProgress as errore:
            raise ApiError(409, str(errore)) from None
        if esito["errors"] and not esito["restored"]:
            raise ApiError(500, "Nothing could be put back: " + "; ".join(esito["errors"][:3]))
        return esito

    # ---------- 2.7: guided diagnosis, custom tools, connection log, suspicious changes, vulnerabilities, trends ----------

    def symptom_diagnose(self, symptom_id: str) -> dict:
        try:
            return diagnose.diagnose(symptom_id)
        except KeyError:
            raise ApiError(404, "Unknown problem.") from None

    def custom_tools_view(self) -> dict:
        return custom_tools.public(self.data_dir)

    def custom_tool_save(self, corpo: dict, tool_id=None) -> dict:
        self._guard_changes()
        try:
            return custom_tools.save(self.data_dir, corpo, tool_id)
        except KeyError:
            raise ApiError(404, "Tool not found.") from None
        except custom_tools.CustomToolError as errore:
            raise ApiError(400, str(errore)) from None

    def custom_tool_delete(self, tool_id: str) -> dict:
        self._guard_changes()
        try:
            custom_tools.delete(self.data_dir, tool_id)
        except KeyError:
            raise ApiError(404, "Tool not found.") from None
        return {"ok": True}

    def connection_view(self) -> dict:
        return watch.connection_history(self.data_dir)

    def connection_sample(self) -> dict:
        campione = watch.record_connection(self.data_dir)
        return dict(watch.connection_history(self.data_dir), sample=campione, state=watch.classify(campione))

    def drift_view(self) -> dict:
        return drift.last(self.data_dir)

    def drift_check(self) -> dict:
        task_id = self.tasks.start("scan", "Suspicious changes", 1)
        stato = "error"
        try:
            esito = drift.check(self.data_dir)
            stato = "warning" if esito["total"] else "ok"
            return dict(drift.last(self.data_dir), result=esito)
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"The check failed: {errore}") from None
        finally:
            self.tasks.finish(task_id, stato)

    def kev_view(self, refresh: bool = False) -> dict:
        try:
            return kev.check(self.data_dir, force=refresh)
        except OSError as errore:
            raise ApiError(502, str(errore)) from None

    def trends_view(self) -> dict:
        return trends.trends(self.data_dir)

    def trends_record(self) -> dict:
        try:
            trends.record(self.data_dir)
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"The disks could not be read: {errore}") from None
        return trends.trends(self.data_dir)

    # ---------- 2.8: blue screens, slow startup, failure signs, good configuration, suspicious programs ----------

    def _slow(self, titolo: str, funzione):
        """A read that takes seconds, shown in the activity panel."""
        task_id = self.tasks.start("scan", titolo, 1)
        stato = "error"
        try:
            esito = funzione()
            stato = "ok"
            return esito
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"The check failed: {errore}") from None
        finally:
            self.tasks.finish(task_id, stato)

    def crashes_view(self) -> dict:
        return self._slow("Blue screens", crashes.analyze)

    def boot_view(self) -> dict:
        return self._slow("Startup times", lambda: boot.analyze(boot.read(), boot.startup_entries()))

    def early_warning_view(self) -> dict:
        return self._slow("Signs of a coming failure", lambda: early_warning.check(self.data_dir))

    def goodconfig_view(self) -> dict:
        return {"days": goodconfig.days(self.data_dir), "last": goodconfig.last(self.data_dir)}

    def goodconfig_plan(self, giorno) -> dict:
        try:
            piano = self._slow("Comparing with the chosen day", lambda: goodconfig.plan(self.data_dir, giorno,
                                                                                         runs=self.store.runs(self.machine_id, limit=2000)))
        except goodconfig.GoodConfigError as errore:
            raise ApiError(404, str(errore)) from None
        self._goodconfig_plan = dict(piano, built=time.time())
        return {k: v for k, v in piano.items() if k != "quarantine"}

    def goodconfig_apply(self, corpo: dict) -> dict:
        self._guard_changes()
        piano = getattr(self, "_goodconfig_plan", None)
        if not piano or piano["day"] != corpo.get("day") or time.time() - piano["built"] > 900:
            raise ApiError(409, "Compare with the chosen day again first: the plan is older than 15 minutes.")
        scelte = corpo.get("ops")
        if not isinstance(scelte, list) or not all(isinstance(s, str) for s in scelte):
            raise ApiError(400, "Tick at least one change.")
        if self.preview:
            scelti = [o for o in piano["ops"] if o["id"] in scelte]
            return {"preview": True, "done": 0, "failed": 0, "results": [{"id": o["id"], "text": o["text"], "ok": True, "error": ""} for o in scelti]}
        try:
            punto = restore.ensure_point(f"Back to the configuration of {piano['day']}")
        except Exception as errore:  # noqa: BLE001 - shown with the result: the opposites are kept anyway
            punto = {"error": str(errore)}
        try:
            esito = goodconfig.apply(self.data_dir, piano, scelte)
        except goodconfig.GoodConfigError as errore:
            raise ApiError(400, str(errore)) from None
        self._goodconfig_plan = None
        run_id = self.store.open_run(self.machine_id, "security.goodconfig", "manual")
        self.store.close_run(run_id, "ok" if not esito["failed"] else "warning",
                             f"Back to {piano['day']}: {esito['done']} changes, {esito['failed']} failed", 0,
                             "\n".join(("OK " if r["ok"] else "FAILED ") + r["text"] + (f" ({r['error']})" if r["error"] else "") for r in esito["results"]))
        return dict(esito, restore_point=punto)

    def goodconfig_revert(self) -> dict:
        self._guard_changes()
        if self.preview:
            return {"preview": True, "done": 0, "failed": 0, "results": []}
        try:
            return goodconfig.revert(self.data_dir)
        except goodconfig.GoodConfigError as errore:
            raise ApiError(409, str(errore)) from None

    def suspicious_view(self) -> dict:
        return {"last": suspicious.last(self.data_dir), "settings": suspicious.settings(self.data_dir)}

    def suspicious_check(self) -> dict:
        return self._slow("Suspicious programs", lambda: suspicious.check(self.data_dir))

    def suspicious_settings(self, corpo: dict) -> dict:
        try:
            return suspicious.save_settings(self.data_dir, corpo.get("virustotal_key", ""))
        except ValueError as errore:
            raise ApiError(400, str(errore)) from None

    # ---------- 2.8: periodic report and assistant ----------

    def digest_view(self, see: See = everything) -> dict:
        """The report as this user may read it; the one that is sent has every area, for the people the administrator chose."""
        return dict(digest.preview(self.data_dir, self.store, self.machine_id, self.hostname, see), partial=bool(hidden(see)))

    def digest_settings(self, corpo: dict) -> dict:
        try:
            return digest.save_settings(self.data_dir, corpo.get("lang"))
        except ValueError as errore:
            raise ApiError(400, str(errore)) from None

    def digest_send(self) -> dict:
        if self.preview:
            raise ApiError(409, "Nothing is sent in preview mode.")
        esito = digest.send(self.data_dir, self.store, self.machine_id, self.hostname)
        if not esito["channels"]:
            raise ApiError(409, "No channel is set: Settings › Notifications.")
        return esito

    @property
    def conversations(self) -> assistant.Conversations:
        if getattr(self, "_conversations", None) is None:
            self._conversations = assistant.Conversations()
        return self._conversations

    def assistant_view(self) -> dict:
        return assistant.settings(self.data_dir)

    def assistant_key(self, corpo: dict) -> dict:
        try:
            return assistant.save_key(self.data_dir, corpo.get("api_key", ""))
        except assistant.AssistantError as errore:
            raise ApiError(400, str(errore)) from None

    def assistant_install(self) -> dict:
        """Installs the official anthropic package for the Python that runs the console (pip, from PyPI)."""
        if assistant.installed():
            return assistant.settings(self.data_dir)

        def installa():
            return subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "anthropic"], capture_output=True,
                                  text=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        finito = self._slow("Installing the assistant component", installa)
        if finito.returncode != 0:
            raise ApiError(500, "pip could not install it: " + (finito.stderr or finito.stdout).strip()[-300:])
        import importlib
        importlib.invalidate_caches()
        return assistant.settings(self.data_dir)

    def _assistant_report(self, action_id: str) -> dict:
        job = self.jobs.run_sync([action_id], "assistant", False)
        risultato = (job.get("results") or [{}])[0]
        return {"log": job.get("log", []), "status": risultato.get("status"), "note": risultato.get("note", "")}

    def _assistant_kit(self, user=None) -> assistant.Toolkit:
        see = sees(user)

        def riassunto():
            return dict(self.pc_summary(see), problems=[{k: r.get(k) for k in ("title", "area", "risk", "action_id")} for r in self.recommendations(self._latest(see))[:20]])
        return assistant.Toolkit(actions.CATALOG, self._assistant_report, riassunto, lambda s: diagnose.diagnose(s),
                                 lambda q: symptoms.search(q, actions.CATALOG, 5))

    def assistant_chat(self, corpo: dict, user=None) -> dict:
        def kit():  # the assistant reads only with the tools the signed-in user may run (2.9)
            k = self._assistant_kit(user)
            if user is not None:
                k.catalog = {i: a for i, a in actions.CATALOG.items() if accounts.can_run(user, a)}
            return k
        try:
            return self.conversations.start(corpo.get("conversation"), corpo.get("message"), lambda: assistant.make_client(self.data_dir), kit)
        except assistant.AssistantError as errore:
            raise ApiError(409, str(errore)) from None

    def assistant_conversation(self, conv_id: str) -> dict:
        try:
            return self.conversations.view(conv_id)
        except KeyError:
            raise ApiError(404, "Conversation not found.") from None

    # ---------- 2.8: the console from a phone ----------

    @property
    def phones(self) -> phone.Phones:
        if getattr(self, "_phones", None) is None:
            self._phones = phone.for_data_dir(self.data_dir)  # one object: it remembers the nonces already seen
        return self._phones

    def phone_view(self) -> dict:
        return dict(self.phones.state(), running=getattr(self, "_phone_server", None) is not None)

    def phone_configure(self, corpo: dict) -> dict:
        self._guard_changes()
        if self.preview and corpo.get("enabled"):
            raise ApiError(409, "The phone console cannot be turned on in preview mode.")
        try:
            self.phones.configure(corpo.get("enabled"), corpo.get("port"))
        except phone.PhoneError as errore:
            raise ApiError(400, str(errore)) from None
        self.start_phone_server()
        return self.phone_view()

    def phone_pair(self) -> dict:
        self._guard_changes()
        try:
            codice = self.phones.new_code()
        except phone.PhoneError as errore:
            raise ApiError(409, str(errore)) from None
        return dict(self.phone_view(), code=codice)

    def phone_remove(self, device_id: str) -> dict:
        self._guard_changes()
        if not self.phones.remove(device_id):
            raise ApiError(404, "Phone not found.")
        return self.phone_view()

    def phone_firewall(self) -> dict:
        self._guard_changes()
        if self.preview:
            return {"preview": True}
        try:
            return fleet.firewall_rule(self.phones.state()["port"], phone.FIREWALL_RULE)
        except OSError as errore:
            raise ApiError(500, f"The firewall rule could not be added: {errore}") from None

    def _phone_start(self, ids, motivo: str = "") -> str:
        noti = [actions.CATALOG[a] for a in ids]
        if any(a.kind != "report" for a in noti) and not (self.admin or self.preview):
            raise RuntimeError("this PC runs without administrator rights: only reports can run")
        if appsettings.needs_reason(appsettings.load(self.data_dir), noti):  # the same rule as the console (2.25)
            if len(motivo) < 3:
                raise phone.ReasonNeeded("Write the reason or ticket number for these changes (Settings › Runs).")
            self.accounts.audit("phone", "run.reason", ", ".join(ids)[:200], motivo)
        return self.jobs.start(list(ids), "phone", False)

    def _phone_page(self, area: str) -> Optional[dict]:
        """An area as it was at the last scan: opening a page on the phone starts nothing here."""
        if area not in actions.AREAS:
            return None
        scansione = self.store.last_scan(self.machine_id, area) or {}
        return phone.clean_page({"area": area, "score": scansione.get("score"), "created": scansione.get("created"),
                                 "recommendations": (scansione.get("data") or {}).get("recommendations"),
                                 "runs": self.store.runs(self.machine_id, area=area, limit=8)})

    def _phone_activity(self) -> dict:
        corsa = next((j for j in self.jobs.list() if j["active"]), None)
        compito = next((t for t in self.tasks.list() if t["active"]), None)
        strumento = actions.CATALOG.get((corsa or {}).get("current") or "")
        return {"job": corsa and {"title": strumento.title if strumento else "", "done": corsa["done"], "total": corsa["total"],
                                  "percent": corsa["percent"], "left": corsa["left"]},
                "task": compito and {"title": compito["title"], "done": compito["done"], "total": compito["total"]},
                "runs": phone.clean_history(self.store.runs(self.machine_id, limit=25), 25)}

    def _phone_scan(self, area: str) -> None:
        if any(t["active"] for t in self.tasks.list()):
            raise RuntimeError("A scan is already running.")
        threading.Thread(target=self.scan, args=(area,), name="wmm-phone-scan", daemon=True).start()

    def start_phone_server(self) -> None:
        vecchio = getattr(self, "_phone_server", None)
        if vecchio is not None:
            vecchio.shutdown()
            vecchio.server_close()
            self._phone_server = None
        stato = self.phones.state()
        if not stato["enabled"] or self.preview:
            return
        try:
            self._phone_server = phone.phone_server(self.phones, stato["port"], self.pc_summary, self.recommendations, self._phone_start,
                                                    self.jobs.status, self._phone_page, self._phone_activity, self._phone_scan)
        except OSError as errore:
            sys.stderr.write(f"The phone console could not start on port {stato['port']}: {errore}\n")

    # ---------- 2.8: the same tools on several PCs ----------

    def fleet_batch(self, corpo: dict) -> dict:
        self._guard_changes()
        ids = corpo.get("actions")
        if isinstance(ids, list) and any(not isinstance(a, str) or not fleet.allowed("safe", actions.CATALOG.get(a)) for a in ids):
            raise ApiError(400, "Only reports and safe fixes run on several PCs at once.")

        def qui(elenco):
            return self.start_run(elenco, False, origin="fleet")
        try:
            lotto = fleet.start_batch(self.fleet, corpo.get("pcs"), ids, qui)
        except fleet.FleetError as errore:
            raise ApiError(400, str(errore)) from None
        if getattr(self, "_batches", None) is None:
            self._batches = {}
        self._batches[lotto["id"]] = lotto
        for vecchio in list(self._batches)[:-20]:
            self._batches.pop(vecchio, None)
        return self.fleet_batch_status(lotto["id"])

    def fleet_batch_status(self, batch_id: str) -> dict:
        lotto = (getattr(self, "_batches", None) or {}).get(batch_id)
        if lotto is None:
            raise ApiError(404, "Batch not found.")
        return fleet.batch_status(self.fleet, lotto, self.jobs.status)

    # ---------- the PCs of the network (read-only summaries) ----------

    @property
    def fleet(self) -> fleet.Fleet:
        return fleet.for_data_dir(self.data_dir)

    def pc_summary(self, see: See = everything) -> dict:
        """What this PC shares: scores, counts and free space; no files, users or settings, nothing that can change it."""
        ultime = self._latest(see)
        punteggi = {a: (s["score"] if s else None) for a, s in ultime.items()}
        presenti = {a: v for a, v in punteggi.items() if v is not None}
        try:
            problemi = len(self.recommendations(ultime))
        except Exception:  # noqa: BLE001 - a summary without the count is still useful
            problemi = None
        sistema = self.store.last_scan(self.machine_id, "system")
        volumi = ((sistema or {}).get("data") or {}).get("volumes") or []
        c = next((v for v in volumi if v.get("letter") == "C"), {})
        insicuri = [a["name"] for a in self._apps.get("apps", []) if a.get("status") == "risk"] if self._apps else None
        scansioni = [s["created"] for s in ultime.values() if s]
        return {
            "hostname": self.hostname, "machine_id": self.machine_id, "version": wmm.VERSION,
            "overall": advisor.overall_score(presenti) if presenti else None, "scores": punteggi, "open_issues": problemi,
            "unsafe_apps": insicuri, "c_free_gb": c.get("free_gb"), "c_total_gb": c.get("total_gb"),
            "last_scan": max(scansioni) if scansioni else None, "uptime_seconds": int(time.time() - self.started),
        }

    def start_fleet_share(self) -> None:
        """(Re)starts the summary server when sharing is on; never in preview mode."""
        vecchio = getattr(self, "_fleet_server", None)
        if vecchio is not None:
            vecchio.shutdown()
            vecchio.server_close()
            self._fleet_server = None
        stato = self.fleet.share()
        if not stato["enabled"] or self.preview:
            return
        try:
            self._fleet_server = fleet.summary_server(self.fleet, stato["port"], self.pc_summary,
                                                      {"start": self._fleet_start, "status": self.jobs.status})
        except OSError as errore:
            sys.stderr.write(f"PC summary sharing could not start on port {stato['port']}: {errore}\n")

    def _fleet_start(self, ids) -> str:
        """A run asked by another console (already checked against what this PC allows): never asks, never risky."""
        if any(actions.CATALOG[a].kind != "report" for a in ids) and not (self.admin or self.preview):
            raise RuntimeError("this PC runs without administrator rights: only reports can run")
        if appsettings.needs_reason(appsettings.load(self.data_dir), [actions.CATALOG[a] for a in ids]):  # the request carries no reason
            raise RuntimeError("this PC wants a reason for every change: start it from its own console")
        return self.jobs.start(list(ids), "fleet", False)

    def fleet_run(self, pc_id: str, corpo: dict) -> dict:
        self._guard_changes()
        try:
            return self.fleet.run_remote(pc_id, corpo.get("actions"))
        except KeyError:
            raise ApiError(404, "PC not found.") from None
        except fleet.FleetError as errore:
            raise ApiError(409, str(errore)) from None

    def fleet_run_status(self, pc_id: str, job_id: str) -> dict:
        try:
            return self.fleet.run_status(pc_id, job_id)
        except KeyError:
            raise ApiError(404, "PC not found.") from None
        except fleet.FleetError as errore:
            raise ApiError(409, str(errore)) from None

    def fleet_view(self, see: See = everything) -> dict:
        condivisione = dict(self.fleet.share(), running=getattr(self, "_fleet_server", None) is not None)
        return {"share": condivisione, "this_pc": self.pc_summary(see), "pcs": self.fleet.gather()}

    def fleet_share(self, corpo: dict) -> dict:
        self._guard_changes()
        if self.preview:
            raise ApiError(409, "Sharing cannot be turned on in preview mode.")
        try:
            stato = self.fleet.set_share(corpo.get("enabled"), corpo.get("port"), corpo.get("remote_runs"))
        except fleet.FleetError as errore:
            raise ApiError(400, str(errore)) from None
        self.start_fleet_share()
        return dict(stato, running=getattr(self, "_fleet_server", None) is not None)

    def fleet_key(self) -> dict:
        self._guard_changes()
        return {"key": self.fleet.new_key(), "note": "Shown only now: copy it into the console of the other PC."}

    def fleet_firewall(self) -> dict:
        porta = self.fleet.share()["port"]
        return self._logged_change("integrity.fleet_firewall", f"Allow the local network to read the PC summary (TCP {porta})",
                                   lambda: fleet.firewall_rule(porta))

    def fleet_add(self, corpo: dict) -> dict:
        self._guard_changes()
        try:
            return self.fleet.add(corpo.get("name"), corpo.get("address"), corpo.get("port"), corpo.get("key"))
        except fleet.FleetError as errore:
            raise ApiError(400, str(errore)) from None

    def fleet_remove(self, pc_id: str) -> dict:
        self._guard_changes()
        if not self.fleet.remove(pc_id):
            raise ApiError(404, "PC not found.")
        return {"ok": True}

    # ---------- program updates (GitHub releases) ----------

    def update_check(self) -> dict:
        if not appsettings.allowed(self.data_dir, "update_check"):
            raise ApiError(409, "Update checks are turned off (Settings › Connections).")
        try:
            return updater.check()
        except updater.UpdateError as errore:
            raise ApiError(502, str(errore)) from None

    def update_install(self) -> dict:
        agente: Any = self
        agente._guard_changes()
        rilascio = self.update_check()
        if not rilascio.get("available"):
            raise ApiError(409, rilascio.get("reason") or f"Version {rilascio.get('current')} is already the latest.")

        def cambia() -> dict:
            try:
                if updater.msi_installed() and rilascio.get("msi_url"):
                    return dict(updater.install_msi(rilascio, self.data_dir), restart=True)
                radice, _ = updater.prepare(rilascio, self.data_dir)
                return self._swap_program(radice, rilascio["version"])
            except (updater.UpdateError, ValueError) as errore:
                raise OSError(str(errore)) from None  # recorded in History as a failed update
        return self._update_change(f"Update Windows Maintenance Manager to {rilascio['version']}", cambia)

    def _update_change(self, descrizione: str, cambia) -> dict:
        """Recorded in History without the key of the next console, which goes only in the answer to who asked."""
        agente: Any = self
        chiave = {}

        def senza_chiave() -> dict:
            esito = dict(cambia())
            chiave["next_key"] = esito.pop("next_key", "")
            return esito
        return dict(agente._logged_change("agent.update", descrizione, senza_chiave), **chiave)

    def _swap_program(self, radice, versione: str) -> dict:
        """The new version is tried first; then this console closes and wmm/swap.py does the rest."""
        agente: Any = self
        rifiuto = updater.refusal()
        if rifiuto:
            raise updater.UpdateError(rifiuto)
        if agente.jobs.busy or shutdown.scheduled_run_active(os.getpid()):
            raise updater.UpdateError("a run is in progress: wait for its end")
        updater.trial(radice, versione)
        esito = updater.launch(radice, versione, agente.data_dir, agente.port, sys.argv[1:])
        agente._schedule_shutdown()
        return esito

    def update_status(self) -> dict:
        """What the last update did, and the version it is possible to go back to."""
        agente: Any = self
        return {"current": wmm.VERSION, "last": updater.last_result(agente.data_dir), "previous": updater.previous(agente.data_dir), "refusal": updater.refusal()}

    def update_back(self) -> dict:
        agente: Any = self
        prima = updater.previous(agente.data_dir)
        if prima is None:
            raise ApiError(409, "There is no previous version to go back to.")

        def cambia() -> dict:
            try:
                radice, versione = updater.go_back(agente.data_dir)
                return self._swap_program(radice, versione)
            except (updater.UpdateError, ValueError) as errore:
                raise OSError(str(errore)) from None
        return self._update_change(f"Go back to Windows Maintenance Manager {prima['version']}", cambia)

    # ---------- alerts by email and Telegram ----------

    @property
    def notifier(self) -> notify.Notifier:
        return notify.for_data_dir(self.data_dir)

    def notification_settings(self) -> dict:
        return self.notifier.settings()

    def save_notification_settings(self, corpo: dict) -> dict:
        self._guard_changes()
        try:
            return self.notifier.save(corpo)
        except (notify.NotifyError, OSError) as errore:
            raise ApiError(400, str(errore)) from None

    def test_notification(self) -> dict:
        self._guard_changes()
        if not self.notifier.channels(self.notifier._read()):
            raise ApiError(409, "Set up Telegram or email first.")
        esiti = self.notifier.send("Test alert", "If you read this, the alerts of Windows Maintenance Manager reach you.")
        return {"results": esiti, "ok": all(v == "ok" for v in esiti.values())}

    def _installed(self, app_id: str) -> dict:
        # Read again from the registry: the command that runs is the one Windows has now, never one sent by the page.
        voce = next((a for a in apps.read_installed() if a["id"] == app_id), None)
        if voce is None:
            raise ApiError(404, "Program not found: it may be already removed. Scan again.")
        return voce

    @staticmethod
    def _not_this_console(voce: dict) -> None:
        """This program is not one of the many: its removal closes the console, and only administrators may ask for it (2.29)."""
        cartella = os.path.normcase(str(voce.get("folder") or "")).rstrip("\\")
        if voce["name"].startswith(wmm.APP_NAME) or cartella == os.path.normcase(str(wmm.ROOT)).rstrip("\\"):
            raise ApiError(409, "This console is removed only from Settings › This agent › Uninstall.")

    def app_uninstall(self, app_id: str, senza_punto: bool = False) -> dict:
        voce = self._installed(app_id)
        self._not_this_console(voce)
        if not voce["uninstall"]:
            raise ApiError(409, f"{voce['name']} has no uninstaller: use Remove entry if the program is already gone.")
        esito = self._logged_change("apps.uninstall", f"Start the uninstaller of {voce['name']} {voce['version']}".strip(),
                                    lambda: apps.run_uninstaller(voce), punto=True, senza_punto=senza_punto)
        if not esito.get("preview"):
            self._uninstalls[app_id] = {"app": voce, "pid": esito.get("pid"), "started": time.time()}
        return esito

    def uninstall_status(self, app_id: str) -> dict:
        """Is the uninstaller still running, is the program gone, and what did it leave behind?"""
        voce = self._uninstalls.get(app_id)
        if voce is None:
            raise ApiError(404, "No uninstall of this program was started by this console.")
        in_corso = apps.is_running(voce["pid"])
        installati = apps.read_installed()
        rimosso = not any(a["id"] == app_id for a in installati)
        stato = {"running": in_corso, "removed": rimosso, "name": voce["app"]["name"], "seconds": int(time.time() - voce["started"])}
        if rimosso and not in_corso:
            if "leftovers" not in voce:
                voce["leftovers"] = apps.leftovers(voce["app"], installati)
                with self._apps_lock:
                    self._apps = None  # the next visit scans again
            stato["leftovers"] = voce["leftovers"]
        return stato

    def clean_leftovers(self, app_id: str, ids) -> dict:
        voce = self._uninstalls.get(app_id)
        if voce is None or "leftovers" not in voce:
            raise ApiError(409, "Leftovers are offered only after the program is gone.")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ApiError(400, "'ids' must be a list.")
        scelti = [l for l in voce["leftovers"] if l["id"] in ids]
        if not scelti:
            raise ApiError(400, "Select at least one leftover.")

        def cambia() -> dict:
            fatti, errori = [], []
            for voce_ in scelti:
                try:
                    if voce_["kind"] == "folder":
                        apps.recycle(voce_["path"])
                    else:
                        self.registry.delete_key(voce_["path"])
                    fatti.append(voce_["path"])
                except (OSError, ValueError, registry.RegistryError) as errore:
                    errori.append(f"{voce_['path']}: {errore}")
            voce["leftovers"] = [l for l in voce["leftovers"] if l["path"] not in fatti]
            return {"removed": fatti, "errors": errori}
        return self._logged_change("apps.leftovers", f"Remove {len(scelti)} leftover(s) of {voce['app']['name']}", cambia)

    def app_remove_entry(self, app_id: str) -> dict:
        voce = self._installed(app_id)
        if not voce["broken"]:
            raise ApiError(409, "Only entries whose uninstaller is gone can be removed this way: use Uninstall.")
        return self._logged_change("apps.remove_entry", f"Remove the leftover entry of {voce['name']}",
                                   lambda: self.registry.delete_key(voce["key"]))

    def app_open_folder(self, app_id: str) -> dict:
        voce = self._installed(app_id)
        if not voce["folder"] or not os.path.isdir(voce["folder"]):
            raise ApiError(404, "The install folder of this program is not known or no longer exists.")
        subprocess.Popen(["explorer.exe", voce["folder"]])
        return {"ok": True, "folder": voce["folder"]}

    def app_size(self, app_id: str) -> dict:
        voce = self._installed(app_id)
        return {"id": app_id, "size_mb": apps.folder_size(voce["folder"])}

    def store_remove(self, app_id: str, senza_punto: bool = False) -> dict:
        elenco = self.apps()["store"]
        voce = next((s for s in elenco if s["id"] == app_id), None)
        if voce is None:
            raise ApiError(404, "Store app not found. Scan again.")
        return self._logged_change("apps.store_remove", f"Remove the Store app {voce['name']}", lambda: apps.remove_store_app(voce["package"]),
                                   punto=True, senza_punto=senza_punto)

    def browser_clean(self, browser_id: str) -> dict:
        if browser_id not in {b[0] for b in apps.BROWSER_PROFILES}:
            raise ApiError(404, "Unknown browser.")
        nome = next(b[1] for b in apps.BROWSER_PROFILES if b[0] == browser_id)
        esito = self._logged_change("apps.browser_cache", f"Clear the {nome} cache", lambda: apps.clean_browser(browser_id))
        with self._apps_lock:
            if self._apps is not None:
                self._apps["browsers"] = apps.browser_caches()
        return esito

    def app_rules(self) -> dict:
        return dict(apps.RULES_INFO, url=apps.RULES_URL)

    def update_app_rules(self) -> dict:
        """Downloads the rules from the project repository (only data: patterns and dates, never code)."""
        try:
            esito = apps.update_rules()
        except (OSError, ValueError) as errore:
            raise ApiError(502, f"The rules could not be updated: {errore}") from None
        if esito.get("updated"):
            with self._apps_lock:
                self._apps = None  # the verdicts change: scan again on the next visit
        return esito

    def app_updates(self) -> dict:
        try:
            return {"updates": apps.winget_updates()}
        except subprocess.TimeoutExpired:
            raise ApiError(504, "winget did not answer within two minutes.") from None
        except OSError as errore:
            raise ApiError(409, str(errore)) from None

    def app_update(self, package_id) -> dict:
        if not isinstance(package_id, str) or not re.fullmatch(r"[\w.\-+]{2,128}", package_id):
            raise ApiError(400, "Invalid winget package id.")
        return self._logged_change("apps.update", f"Update {package_id} with winget", lambda: apps.winget_upgrade(package_id))

    # ---------- System Restore: list and way back ----------

    def restore_points(self) -> dict:
        if not self.admin:
            return {"points": [], "note": "Only a console running as administrator can read the restore points."}
        try:
            return {"points": restore.points()}
        except (OSError, subprocess.SubprocessError) as errore:
            raise ApiError(500, f"Could not read the restore points: {errore}") from None

    def open_system_restore(self) -> dict:
        def apri() -> dict:
            restore.open_wizard()
            return {"opened": "rstrui.exe"}
        return self._logged_change("integrity.system_restore", "Open System Restore", apri)


from .routes_features import FEATURE_ROUTES, HandlerFeatures  # noqa: E402,F401 - kept importable from here
