"""2.24: everything in progress in one list, with the time left, and what the icon next to the clock shows and does.
AgentNav is mixed into Agent, HandlerNav into Handler (api.py); permissions.py merges RULES."""
from __future__ import annotations

import threading
import time
import webbrowser
from typing import Any, Callable, Dict, List, Optional

from ..agent import actions, advisor, appsettings, bulk, profiles, tray
from .errors import ApiError
from .routes220 import as_system

QUEUES = {"removals": ("Removing programs", "#/apps?tab=programs"), "installs": ("Installing programs", "#/apps?tab=newpc"), "upkeep": ("", "")}
SCORE_EVERY = 60.0


def _pace(fatti: float, tutti: float, passati: float) -> Optional[int]:
    """Seconds left when the rest goes like what is done; nothing is said before there is something to judge from."""
    return round(passati / fatti * (tutti - fatti)) if fatti > 0 and tutti > fatti else None


class AgentNav:
    """Mixed into Agent. The parts of the other mixins are looked at only if somebody already used them."""
    _tray: Optional[tray.Tray] = None
    _tray_score: Optional[tuple] = None

    def progress(self) -> List[dict]:
        """What is going on now, whoever started it: the same line on every page and in the icon next to the clock."""
        agente: Any = self
        adesso, fuori = time.time(), []
        for j in agente.jobs.list():
            if j["active"]:
                fuori.append({"id": j["id"], "kind": "run", "title": j["current"] or "", "actions": j["titles"], "done": j["done"], "total": j["total"], "percent": j["percent"],
                              "left": j["left"], "estimated": j["estimated"], "started": j["started"], "page": "#/activity"})
        for t in agente.tasks.list():
            if t["active"]:
                molti = t["total"] > 1
                fuori.append({"id": t["id"], "kind": "scan", "title": t["title"], "step": t["current"], "done": t["done"], "total": t["total"],
                              "percent": round(100 * t["done"] / t["total"]) if molti else None, "left": _pace(t["done"], t["total"], adesso - t["started"]) if molti and t["done"] >= 3 else None,
                              "estimated": False, "started": t["started"], "page": "#/activity"})
        parti: Dict[str, Any] = agente.__dict__.get("_speed_parts") or {}
        for nome, (titolo, pagina) in QUEUES.items():
            coda = parti.get(nome)
            if isinstance(coda, bulk.Queue) and coda.active:
                fuori.append(self._queue_line(nome, titolo, pagina, coda.status()["items"]))
        sposta = parti["mover"].status() if "mover" in parti else {}
        if sposta.get("active"):
            fuori.append({"id": "mover", "kind": "move", "title": "Moving a folder", "percent": sposta.get("percent"), "left": sposta.get("left"), "estimated": False,
                          "started": sposta.get("started"), "page": "#/storage?tab=move"})
        prova = parti["stress"].state if "stress" in parti else {}
        if prova.get("active"):
            tutto, passati = prova["minutes"] * 60, adesso - prova["started"]
            fuori.append({"id": "stress", "kind": "stress", "title": "Stress test", "percent": min(99, round(100 * passati / tutto)), "left": max(0, round(tutto - passati)), "estimated": False,
                          "started": prova["started"], "page": "#/performance?tab=tests"})
        return fuori

    @staticmethod
    def _queue_line(nome: str, titolo: str, pagina: str, voci: List[dict]) -> dict:
        fatte = [v for v in voci if v["state"] not in ("waiting", "running")]
        ora = next((v for v in voci if v["state"] == "running"), None)
        tempi = [v["seconds"] for v in fatte if v["state"] != "skipped"]
        return {"id": nome, "kind": "list", "title": titolo or (ora or voci[0])["name"], "step": ora["name"] if ora and titolo else "", "done": len(fatte), "total": len(voci),
                "percent": round(100 * len(fatte) / len(voci)) if len(voci) > 1 else None,
                "left": round(sum(tempi) / len(tempi) * (len(voci) - len(fatte))) if tempi else None, "estimated": False, "started": None, "page": pagina}

    # ---------- the icon next to the clock ----------

    def tray_view(self) -> dict:
        agente: Any = self
        t = self._tray
        return {"enabled": agente.store.settings().get("tray") != "0", "visible": bool(t and t.visible), "possible": not as_system(), "error": t.error if t else ""}

    def tray_sync(self) -> None:
        """The icon follows its setting. Only a console opened by a person has one: `start_tray` says it is so."""
        agente: Any = self
        if self._tray is None:
            return
        if agente.store.settings().get("tray") != "0":
            self._tray.start()
        elif self._tray.running:
            self._tray.stop()

    def start_tray(self, crea: Callable[..., tray.Tray] = tray.Tray) -> None:
        """Called by wmm.py for a console that a person has on the desktop, not by the tests."""
        agente: Any = self
        if not as_system():
            self._tray = crea(self.tray_status, self.tray_do, appsettings.load(agente.data_dir)["console_lang"] or None)
            self.tray_sync()

    def tray_status(self) -> dict:
        agente: Any = self
        adesso = time.monotonic()
        if self._tray_score is None or adesso - self._tray_score[0] > SCORE_EVERY:
            ultime = agente._latest()
            punti = {a: s["score"] for a, s in ultime.items() if s}
            self._tray_score = (adesso, advisor.overall_score(punti) if punti else None, len(agente.recommendations(ultime)))
        conti = agente.accounts.enabled
        return {"score": self._tray_score[1], "issues": self._tray_score[2], "progress": self.progress(), "accounts": conti, "can_change": agente.admin and not agente.preview,
                "can_stop": agente.admin and not agente.preview, "profile": "" if conti else (profiles.load(agente.data_dir)["active"] or {}).get("profile", "")}

    def tray_open(self, pagina: str = "") -> None:
        agente: Any = self
        webbrowser.open(f"http://127.0.0.1:{agente.port}/#k={agente.token}" + (f"&p={pagina}" if pagina else ""))

    def tray_do(self, comando: str) -> str:
        """One entry of the menu; what comes back is said next to the icon. With accounts on only the page opens, whatever the menu asked."""
        agente: Any = self
        w = self._tray.words if self._tray else tray.WORDS["en"]
        if comando == "open" or agente.accounts.enabled:
            self.tray_open()
            return ""
        if comando == "slow":
            self.tray_open("performance?tab=slowdowns")
            return ""
        if comando == "hide":
            agente.store.save_settings({"tray": "0"})
            return w["hidden"]
        if comando == "stop":
            agente.shutdown()  # it takes the icon away at the end
            return ""
        if comando in ("tune", "scan") and self.progress():
            raise ApiError(409, w["already"])
        if comando == "scan":
            self._tray_score = None
            punti = agente.scan_all()["scores"]["overall"]
            self._tray_score = None
            return w["scanned"].format(score=punti)
        if not agente.admin or agente.preview:
            raise ApiError(409, w["admin"])
        if comando == "tune":
            return self._tray_tune(w)
        if comando.startswith("profile:"):
            nome = comando[8:]
            try:
                agente.profile_on(nome) if nome else agente.profile_off()
            except ApiError:
                raise ApiError(409, w["refused"]) from None
            return w["profile_on"].format(name=w[nome]) if nome else w["profile_off"]
        raise ApiError(400, w["refused"])

    def _tray_tune(self, w: Dict[str, str]) -> str:
        agente: Any = self
        passi = next(p["actions"] for p in actions.PLAYBOOKS if p["id"] == "quick")
        sicuri = [a for a in passi if actions.CATALOG[a].risk == "safe"]  # nobody confirms from a menu
        if appsettings.needs_reason(appsettings.load(agente.data_dir), [actions.CATALOG[a] for a in sicuri]):
            self.tray_open("playbooks")  # a menu has no place to write it: the page asks for it
            raise ApiError(409, w["reason"])
        try:
            corsa = agente.start_run(sicuri, False)
        except ApiError:
            raise ApiError(409, w["already" if agente.jobs.busy else "refused"]) from None
        attesa = threading.Event()
        while (stato := agente.jobs.status(corsa))["active"]:
            attesa.wait(1.0)
        male = [r for r in stato["results"] if r["status"] == "error"]
        liberi = sum(r.get("bytes_freed") or 0 for r in stato["results"])
        self._tray_score = None
        if male:
            raise ApiError(500, w["failed"].format(n=len(male), all=len(stato["results"])))
        return " ".join([w["done"] + "."] + ([w["freed"].format(size=size(liberi))] if liberi else [w["allok"]]))


def size(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u in ("B", "KB") else f"{n:.1f} {u}"
        n /= 1024
    return ""


class HandlerNav:
    # Set by Handler in api.py (declared for the type checker).
    agent: Any
    _json: Any

    def tray_get(self, query):
        self._json(200, self.agent.tray_view())


NAV_ROUTES = [("GET", "/tray", HandlerNav.tray_get)]
RULES = {"tray_get": "view.settings"}
