"""The central server (2.10). One PC runs the server; every other PC runs an agent that contacts it (so it works also
from branches and laptops outside the office, behind NAT): it sends its summary and inventory, receives the jobs
queued for it, runs them and sends back the results.

Security: HTTPS with the server's self-signed certificate, pinned by its SHA-256 fingerprint; enrollment with a
one-time code (24 hours) that carries the server address and fingerprint and whose secret part never travels: the
enrollment request is signed with it. Each agent then gets its own secret; every request is signed (HMAC-SHA256 with
time and nonce, like the PCs of the network). What an agent accepts is decided on that PC (Settings: reports, safe
fixes, or everything the server sends), never by the server.

Server data: dati\\central.db (agents, jobs, groups, assets, software catalog, update rings). Agent data:
dati\\central_client.json (server, fingerprint, agent id, secret encrypted with DPAPI)."""
from __future__ import annotations

import contextlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional

from . import migrations, notify, securestore
from .fleet import MAX_SKEW, signature

DEFAULT_PORT = 8770
API = "/central/v1"
SIG, TIME, NONCE, AGENT = "X-WMM-Sig", "X-WMM-Time", "X-WMM-Nonce", "X-WMM-Agent"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
JOB_KINDS = ("actions", "winget", "policy", "baseline", "inventory", "relocate")
HOST = re.compile(r"[A-Za-z0-9][\w.\-]{0,252}")
LEVELS = ("reports", "safe", "all")
# Protocol v2 (2.15): the agent says which version it speaks; the server of Linux Maintenance Manager (the successor
# of this server, one centre for Windows and Linux) answers with the version both speak and may send the v2 jobs. Of
# those this PC understands only "settings", and only the keys below, which a company may want the same everywhere.
PROTOCOL = 2
V2_KINDS = ("settings", "remote_desktop")
RDP_PORT = 3389


def rdp_enabled() -> bool:
    """Remote Desktop is turned on in Windows (Settings, System, Remote Desktop). WMM never turns it on by itself."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Terminal Server") as k:
            return int(winreg.QueryValueEx(k, "fDenyTSConnections")[0]) == 0
    except (ImportError, OSError, ValueError):
        return False


def _pipe(a, b, until: float) -> None:
    def one(src, dst) -> None:
        try:
            while time.time() < until:
                src.settimeout(max(1.0, min(30.0, until - time.time())))
                try:
                    data = src.recv(65536)
                except OSError as e:
                    if "timed out" in str(e):
                        continue
                    break
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            for s in (src, dst):
                with contextlib.suppress(OSError):
                    s.shutdown(2)
    t = threading.Thread(target=one, args=(b, a), daemon=True)
    t.start()
    one(a, b)
    t.join(timeout=5)


def connect_remote(host: str, relay_port: int, fingerprint: str, session: str, token: str, minutes: int,
                   local_port: int = RDP_PORT, opener=None) -> threading.Thread:
    """Remote desktop (LMM 0.6+ central server): the RDP of this PC, reached on localhost only, joined to the relay
    of the centre over TLS with the pinned certificate and the one-time token of the session."""
    import socket
    local = socket.create_connection(("127.0.0.1", local_port), timeout=10)
    try:
        if opener is None:
            from . import tlsutil
            remote, _ = tlsutil.pinned_connection(host.strip("[]"), int(relay_port), fingerprint, timeout=20)
        else:
            remote = opener(host, relay_port, fingerprint)
        remote.sendall((json.dumps({"session": session, "token": token}) + "\n").encode("utf-8"))
        risposta = b""
        while not risposta.endswith(b"\n") and len(risposta) < 256:
            pezzo = remote.recv(256)
            if not pezzo:
                break
            risposta += pezzo
        if not json.loads(risposta.decode("utf-8") or "{}").get("ok"):
            remote.close()
            raise CentralError("the central server refused the session (expired or already used)", 403)
    except BaseException:
        local.close()
        raise
    t = threading.Thread(target=_pipe, args=(local, remote, time.time() + minutes * 60), daemon=True,
                         name=f"wmm-remote-{session}")
    t.start()
    return t


CENTRAL_SETTINGS = ("maint_window", "block_high_risk", "require_reason", "confirm_high_with_name", "approval_levels",
                    "auto_rollback", "retention", "org_name", "offline")
OFFLINE_MINUTES = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, hostname TEXT NOT NULL, machine_id TEXT NOT NULL, secret TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
  enrolled TEXT NOT NULL, last_seen TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '', version TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '{}', inventory TEXT NOT NULL DEFAULT '{}', inventory_at TEXT NOT NULL DEFAULT '', ring TEXT NOT NULL DEFAULT '',
  compliance TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
  created TEXT NOT NULL, created_by TEXT NOT NULL DEFAULT '', sent TEXT NOT NULL DEFAULT '', finished TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '{}',
  batch TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS jobs_agent ON jobs (agent_id, status);
CREATE TABLE IF NOT EXISTS enroll (id TEXT PRIMARY KEY, secret TEXT NOT NULL, expires REAL NOT NULL, tags TEXT NOT NULL DEFAULT '[]', used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS groups (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, description TEXT NOT NULL DEFAULT '', ring TEXT NOT NULL DEFAULT '',
  maint TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS assets (agent_id TEXT PRIMARY KEY, asset_tag TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
  purchased TEXT NOT NULL DEFAULT '', warranty_until TEXT NOT NULL DEFAULT '', licenses TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS catalog (id TEXT PRIMARY KEY, winget_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', required INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS rings (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, quality_days INTEGER NOT NULL DEFAULT 0,
  feature_days INTEGER NOT NULL DEFAULT 0, target_version TEXT NOT NULL DEFAULT '', paused_until TEXT NOT NULL DEFAULT '', active_hours TEXT NOT NULL DEFAULT '8-18');
CREATE TABLE IF NOT EXISTS tenants (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, notes TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tenant_access (username TEXT NOT NULL COLLATE NOCASE, tenant TEXT NOT NULL, PRIMARY KEY (username, tenant));
CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, name TEXT NOT NULL, batch TEXT NOT NULL, kind TEXT NOT NULL, deadline TEXT NOT NULL DEFAULT '',
  created TEXT NOT NULL, created_by TEXT NOT NULL DEFAULT '');
"""
# Versioned steps (2.11): never edit or reorder, only append. 2.10 is version 0; 2.11 adds the clients (tenants) of a
# provider that manages the PCs of several companies: every PC and enrollment code belongs to one client, or to none.
MIGRATIONS = [migrations.add_column("agents", "tenant", "TEXT NOT NULL DEFAULT ''"), migrations.add_column("enroll", "tenant", "TEXT NOT NULL DEFAULT ''")]
Scope = Optional[set]  # the clients a console user may see; None = all


class CentralError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ======================================================================= server

class Server:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "central.db"
        self._lock = threading.RLock()
        self._seen: Dict[str, float] = {}
        self.migration = migrations.upgrade(self.path, "central", SCHEMA, MIGRATIONS)

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

    # ---------- enrollment ----------

    def enrollment_code(self, host: str, porta: int, fingerprint: str, tags: Optional[List[str]] = None, tenant: str = "") -> dict:
        """One-time, 24 hours: wmm://host:port/ID-SECRET#FINGERPRINT. Only ID travels; SECRET signs the request."""
        ident = "".join(secrets.choice(ALPHABET) for _ in range(6))
        segreto = "".join(secrets.choice(ALPHABET) for _ in range(20))
        with self._db() as db:
            db.execute("DELETE FROM enroll WHERE expires < ?", (time.time(),))
            if tenant and not db.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant,)).fetchone():
                raise CentralError("Unknown client.", 404)
            db.execute("INSERT INTO enroll (id, secret, expires, tags, tenant) VALUES (?, ?, ?, ?, ?)",
                       (ident, notify.protect(segreto), time.time() + 86400, json.dumps(tags or []), tenant))
        fp = fingerprint.replace(":", "")
        return {"code": f"wmm://{host}:{int(porta)}/{ident}-{segreto}#{fp}", "expires": (datetime.now() + timedelta(days=1)).isoformat(timespec="seconds")}

    def enroll(self, ident: str, istante: str, nonce: str, corpo: bytes, firma: str, ip: str = "") -> dict:
        with self._db() as db:
            r = db.execute("SELECT * FROM enroll WHERE id = ?", (ident,)).fetchone()
        if r is None or r["used"] or r["expires"] < time.time():
            raise CentralError("The enrollment code is not valid or has expired.", 403)
        segreto = notify.unprotect(r["secret"])
        if not self._fresh(istante, nonce) or not hmac.compare_digest(signature(segreto, "POST", API + "/enroll", istante, nonce, corpo), firma or ""):
            raise CentralError("Wrong enrollment code.", 403)
        dati = json.loads(corpo.decode("utf-8"))
        hostname = str(dati.get("hostname", ""))[:64]
        machine = str(dati.get("machine_id", ""))[:80]
        agent_id, agent_secret = "a" + secrets.token_hex(8), secrets.token_hex(32)
        with self._db() as db:
            db.execute("UPDATE enroll SET used = 1 WHERE id = ?", (ident,))
            vecchio = db.execute("SELECT id FROM agents WHERE machine_id = ?", (machine,)).fetchone()
            if vecchio:  # the same PC enrolled again (reinstalled): replace its secret, keep its history
                agent_id = vecchio["id"]
                db.execute("UPDATE agents SET secret = ?, hostname = ?, ip = ? WHERE id = ?", (notify.protect(agent_secret), hostname, ip, agent_id))
            else:
                db.execute("INSERT INTO agents (id, hostname, machine_id, secret, tags, enrolled, ip, tenant) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (agent_id, hostname, machine, notify.protect(agent_secret), r["tags"], now(), ip, r["tenant"]))
        return {"agent_id": agent_id, "secret": agent_secret}

    def _fresh(self, istante: str, nonce: str) -> bool:
        adesso = time.time()
        try:
            if abs(adesso - float(istante)) > MAX_SKEW:
                return False
        except (TypeError, ValueError):
            return False
        if not (8 <= len(nonce or "") <= 64):
            return False
        with self._lock:
            for vecchio in [n for n, t in self._seen.items() if adesso - t > 2 * MAX_SKEW]:
                del self._seen[vecchio]
            if nonce in self._seen:
                return False
            self._seen[nonce] = adesso
        return True

    def authenticate(self, agent_id: str, metodo: str, percorso: str, istante: str, nonce: str, corpo: bytes, firma: str) -> Optional[dict]:
        with self._db() as db:
            r = db.execute("SELECT * FROM agents WHERE id = ?", (agent_id or "",)).fetchone()
        if r is None:
            return None
        segreto = notify.unprotect(r["secret"])
        if not segreto or not hmac.compare_digest(signature(segreto, metodo, percorso, istante, nonce, corpo), firma or ""):
            return None
        if not self._fresh(istante, nonce):
            return None
        return dict(r)

    # ---------- heartbeat ----------

    def heartbeat(self, agent: dict, dati: dict, ip: str = "") -> dict:
        """Stores what the agent sent and hands it the jobs queued for it, with its update ring."""
        risultati: list = dati["results"] if isinstance(dati.get("results"), list) else []
        with self._db() as db:
            campi = {"last_seen": now(), "ip": ip[:64], "version": str(dati.get("version", ""))[:20], "level": str(dati.get("level", ""))[:10]}
            if isinstance(dati.get("summary"), dict):
                campi["summary"] = json.dumps(dati["summary"])[:200_000]
            if isinstance(dati.get("inventory"), dict):
                campi["inventory"] = json.dumps(dati["inventory"])[:2_000_000]
                campi["inventory_at"] = now()
            if isinstance(dati.get("compliance"), dict):
                campi["compliance"] = json.dumps(dati["compliance"])[:200_000]
            db.execute(f"UPDATE agents SET {', '.join(k + ' = ?' for k in campi)} WHERE id = ?", (*campi.values(), agent["id"]))
            for r in risultati[:100]:
                if isinstance(r, dict) and isinstance(r.get("job_id"), int):
                    db.execute("UPDATE jobs SET status = ?, finished = ?, result = ? WHERE id = ? AND agent_id = ?",
                               ("done" if r.get("status") == "done" else "error", now(), json.dumps(r.get("result", {}))[:200_000], r["job_id"], agent["id"]))
            lavori = db.execute("SELECT id, kind, payload FROM jobs WHERE agent_id = ? AND status = 'queued' ORDER BY id LIMIT 20", (agent["id"],)).fetchall()
            for j in lavori:
                db.execute("UPDATE jobs SET status = 'sent', sent = ? WHERE id = ?", (now(), j["id"]))
            anello = None
            riga = db.execute("SELECT ring FROM agents WHERE id = ?", (agent["id"],)).fetchone()
            if riga and riga["ring"]:
                r = db.execute("SELECT * FROM rings WHERE id = ?", (riga["ring"],)).fetchone()
                anello = dict(r) if r else None
        return {"jobs": [{"job_id": j["id"], "kind": j["kind"], "payload": json.loads(j["payload"])} for j in lavori], "ring": anello, "server_time": now()}

    # ---------- management (from the console of the server PC) ----------

    def agents(self, tag: str = "", q: str = "", scope: Scope = None, tenant: str = "") -> List[dict]:
        limite = (datetime.now() - timedelta(minutes=OFFLINE_MINUTES)).isoformat(timespec="seconds")
        with self._db() as db:
            righe = db.execute("SELECT a.*, s.asset_tag, s.owner, s.location, s.warranty_until FROM agents a LEFT JOIN assets s ON s.agent_id = a.id ORDER BY hostname").fetchall()
            in_coda = {r["agent_id"]: r["n"] for r in db.execute("SELECT agent_id, COUNT(*) AS n FROM jobs WHERE status IN ('queued', 'sent') GROUP BY agent_id")}
        nomi = {t["id"]: t["name"] for t in self.tenants()}
        elenco = []
        for r in righe:
            if scope is not None and r["tenant"] not in scope:
                continue
            if tenant and r["tenant"] != tenant:
                continue
            tags = json.loads(r["tags"])
            if tag and tag not in tags:
                continue
            if q and q.lower() not in f"{r['hostname']} {r['ip']} {r['asset_tag'] or ''} {r['owner'] or ''}".lower():
                continue
            s = json.loads(r["summary"] or "{}")
            comp = json.loads(r["compliance"] or "{}")
            elenco.append({"id": r["id"], "hostname": r["hostname"], "tags": tags, "enrolled": r["enrolled"], "last_seen": r["last_seen"], "ip": r["ip"],
                           "version": r["version"], "level": r["level"], "online": bool(r["last_seen"]) and r["last_seen"] >= limite,
                           "overall": s.get("overall"), "open_issues": s.get("open_issues"), "c_free_gb": s.get("c_free_gb"), "ring": r["ring"],
                           "compliance": comp.get("percent"), "queued": in_coda.get(r["id"], 0), "inventory_at": r["inventory_at"],
                           "asset_tag": r["asset_tag"] or "", "owner": r["owner"] or "", "location": r["location"] or "", "warranty_until": r["warranty_until"] or "",
                           "tenant": r["tenant"], "tenant_name": nomi.get(r["tenant"], "")})
        return elenco

    def agent(self, agent_id: str, scope: Scope = None) -> dict:
        with self._db() as db:
            r = db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
            if r is None or (scope is not None and r["tenant"] not in scope):
                raise CentralError("PC not found.", 404)
            a = db.execute("SELECT * FROM assets WHERE agent_id = ?", (agent_id,)).fetchone()
            jobs = db.execute("SELECT * FROM jobs WHERE agent_id = ? ORDER BY id DESC LIMIT 50", (agent_id,)).fetchall()
        d = {k: r[k] for k in r.keys() if k != "secret"}
        for k in ("tags", "summary", "inventory", "compliance"):
            d[k] = json.loads(d[k] or ("[]" if k == "tags" else "{}"))
        d["asset"] = dict(a) if a else {}
        d["jobs"] = [self._job(j) for j in jobs]
        return d

    def remove(self, agent_id: str, scope: Scope = None) -> None:
        self.agent(agent_id, scope)
        with self._db() as db:
            if not db.execute("DELETE FROM agents WHERE id = ?", (agent_id,)).rowcount:
                raise CentralError("PC not found.", 404)
            db.execute("DELETE FROM jobs WHERE agent_id = ?", (agent_id,))
            db.execute("DELETE FROM assets WHERE agent_id = ?", (agent_id,))

    def set_tags(self, agent_id: str, tags, scope: Scope = None) -> List[str]:
        self.agent(agent_id, scope)
        if not isinstance(tags, list) or len(tags) > 20 or any(not isinstance(t, str) or not re.fullmatch(r"[\w .\-]{1,40}", t) for t in tags):
            raise CentralError("Groups: up to 20 names of letters, digits, spaces, dots or dashes.")
        pulite = sorted({t.strip() for t in tags if t.strip()})
        with self._db() as db:
            if not db.execute("UPDATE agents SET tags = ? WHERE id = ?", (json.dumps(pulite), agent_id)).rowcount:
                raise CentralError("PC not found.", 404)
        return pulite

    def set_asset(self, agent_id: str, dati: dict, scope: Scope = None) -> dict:
        campi = {"asset_tag": 40, "owner": 80, "location": 80, "purchased": 10, "warranty_until": 10, "licenses": 1000, "notes": 1000}
        valori = {k: str(dati.get(k, "") or "")[:m] for k, m in campi.items()}
        for k in ("purchased", "warranty_until"):
            if valori[k] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valori[k]):
                raise CentralError("Dates as YYYY-MM-DD.")
        self.agent(agent_id, scope)
        with self._db() as db:
            db.execute("INSERT INTO assets (agent_id, " + ", ".join(campi) + ") VALUES (?" + ", ?" * len(campi) + ") ON CONFLICT(agent_id) DO UPDATE SET " +
                       ", ".join(f"{k} = excluded.{k}" for k in campi), (agent_id, *valori.values()))
        return valori

    def groups(self, scope: Scope = None) -> List[dict]:
        conti: Dict[str, int] = {}
        for a in self.agents(scope=scope):
            for t in a["tags"]:
                conti[t] = conti.get(t, 0) + 1
        with self._db() as db:
            definiti = {r["name"]: dict(r) for r in db.execute("SELECT * FROM groups")}
        nomi = sorted(set(conti) | set(definiti))
        return [dict(definiti.get(n, {"id": "", "name": n, "description": "", "ring": "", "maint": ""}), members=conti.get(n, 0)) for n in nomi]

    def save_group(self, dati: dict) -> dict:
        nome = str(dati.get("name", "")).strip()
        if not re.fullmatch(r"[\w .\-]{1,40}", nome):
            raise CentralError("Group name: letters, digits, spaces, dots or dashes (1-40).")
        anello = str(dati.get("ring", ""))
        if anello and anello not in {r["id"] for r in self.rings()}:
            raise CentralError("Unknown update ring.")
        with self._db() as db:
            db.execute("INSERT INTO groups (id, name, description, ring) VALUES (?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET description = excluded.description, ring = excluded.ring",
                       ("g" + secrets.token_hex(5), nome, str(dati.get("description", ""))[:200], anello))
            if anello:  # the ring of a group applies to its members
                for a in db.execute("SELECT id, tags FROM agents").fetchall():
                    if nome in json.loads(a["tags"]):
                        db.execute("UPDATE agents SET ring = ? WHERE id = ?", (anello, a["id"]))
        return next(g for g in self.groups() if g["name"] == nome)

    def delete_group(self, nome: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM groups WHERE name = ?", (nome,))
            for a in db.execute("SELECT id, tags FROM agents").fetchall():
                tags = json.loads(a["tags"])
                if nome in tags:
                    db.execute("UPDATE agents SET tags = ? WHERE id = ?", (json.dumps([t for t in tags if t != nome]), a["id"]))

    def targets(self, agenti=None, gruppo: str = "", scope: Scope = None, tenant: str = "") -> List[str]:
        if gruppo or tenant:
            return [a["id"] for a in self.agents(tag=gruppo, scope=scope, tenant=tenant)]
        noti = {a["id"] for a in self.agents(scope=scope)}
        return [a for a in (agenti or []) if a in noti]

    def queue(self, destinatari: List[str], kind: str, payload: dict, by: str = "") -> dict:
        if kind not in JOB_KINDS:
            raise CentralError("Unknown job kind.")
        if kind == "relocate":
            porta = payload.get("port")
            if not HOST.fullmatch(str(payload.get("host", ""))) or isinstance(porta, bool) or not isinstance(porta, int) or not 1024 <= porta <= 65535:
                raise CentralError("The new address: a name or IP and a port from 1024 to 65535.")
            payload = {"host": str(payload["host"]), "port": porta}
        if not destinatari:
            raise CentralError("Choose at least one PC or a group.")
        lotto = secrets.token_hex(6)
        with self._db() as db:
            for a in destinatari:
                db.execute("INSERT INTO jobs (agent_id, kind, payload, created, created_by, batch) VALUES (?, ?, ?, ?, ?, ?)",
                           (a, kind, json.dumps(payload), now(), by, lotto))
        return {"batch": lotto, "queued": len(destinatari)}

    @staticmethod
    def _job(j) -> dict:
        d = dict(j)
        d["payload"], d["result"] = json.loads(d["payload"]), json.loads(d["result"] or "{}")
        return d

    def batch(self, lotto: str, scope: Scope = None) -> List[dict]:
        with self._db() as db:
            righe = db.execute("SELECT j.*, a.hostname, a.tenant FROM jobs j JOIN agents a ON a.id = j.agent_id WHERE batch = ? ORDER BY a.hostname", (lotto,)).fetchall()
        return [self._job(j) for j in righe if scope is None or j["tenant"] in scope]

    def recent_jobs(self, limite: int = 100, scope: Scope = None) -> List[dict]:
        with self._db() as db:
            righe = db.execute("SELECT j.*, a.hostname, a.tenant FROM jobs j JOIN agents a ON a.id = j.agent_id ORDER BY j.id DESC LIMIT ?",
                               (limite if scope is None else 5000,)).fetchall()
        return [self._job(j) for j in righe if scope is None or j["tenant"] in scope][:limite]

    def cancel_job(self, job_id: int, scope: Scope = None) -> None:
        with self._db() as db:
            j = db.execute("SELECT a.tenant FROM jobs j JOIN agents a ON a.id = j.agent_id WHERE j.id = ?", (job_id,)).fetchone()
            if j is None or (scope is not None and j["tenant"] not in scope):
                raise CentralError("Job not found.", 404)
            if not db.execute("UPDATE jobs SET status = 'cancelled' WHERE id = ? AND status = 'queued'", (job_id,)).rowcount:
                raise CentralError("Only queued jobs can be cancelled.", 409)

    # ---------- inventory ----------

    def software_search(self, q: str, scope: Scope = None) -> List[dict]:
        testo = (q or "").lower().strip()
        trovati = []
        for a in self.agents(scope=scope):
            inv = self.agent(a["id"])["inventory"]
            for s in inv.get("software", []):
                if not testo or testo in f"{s.get('name', '')} {s.get('publisher', '')}".lower():
                    trovati.append({"agent_id": a["id"], "hostname": a["hostname"], "name": s.get("name"), "version": s.get("version"), "publisher": s.get("publisher")})
        return trovati[:5000]

    def inventory_csv(self, scope: Scope = None) -> str:
        import csv
        import io
        uscita = io.StringIO()
        w = csv.writer(uscita)
        w.writerow(["hostname", "asset_tag", "owner", "location", "warranty_until", "manufacturer", "model", "serial", "cpu", "ram_gb", "os", "build",
                    "disks", "last_seen", "groups", "client"])
        for a in self.agents(scope=scope):
            d = self.agent(a["id"])
            hw = d["inventory"].get("hardware", {})
            w.writerow([a["hostname"], a["asset_tag"], a["owner"], a["location"], a["warranty_until"], hw.get("manufacturer", ""), hw.get("model", ""),
                        hw.get("serial", ""), hw.get("cpu", ""), hw.get("ram_gb", ""), hw.get("os", ""), hw.get("build", ""),
                        "; ".join(f"{x.get('model', '')} {x.get('size_gb', '')} GB" for x in hw.get("disks", [])), a["last_seen"], " ".join(a["tags"]),
                        a["tenant_name"]])
        return uscita.getvalue()

    # ---------- software catalog and update rings ----------

    def catalog(self) -> List[dict]:
        with self._db() as db:
            return [dict(r, required=bool(r["required"])) for r in db.execute("SELECT * FROM catalog ORDER BY name")]

    def save_catalog(self, dati: dict) -> dict:
        from .deploy import valid_id
        wid = str(dati.get("winget_id", "")).strip()
        if not valid_id(wid):
            raise CentralError("The winget ID looks like Publisher.Program (e.g. Mozilla.Firefox).")
        nome = str(dati.get("name") or wid)[:80]
        with self._db() as db:
            db.execute("INSERT INTO catalog (id, winget_id, name, notes, required) VALUES (?, ?, ?, ?, ?) ON CONFLICT(winget_id) DO UPDATE SET name = excluded.name, "
                       "notes = excluded.notes, required = excluded.required", ("c" + secrets.token_hex(5), wid, nome, str(dati.get("notes", ""))[:300],
                                                                                 1 if dati.get("required") else 0))
        return next(c for c in self.catalog() if c["winget_id"] == wid)

    def delete_catalog(self, ident: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM catalog WHERE id = ?", (ident,))

    def rings(self) -> List[dict]:
        with self._db() as db:
            anelli = [dict(r) for r in db.execute("SELECT * FROM rings ORDER BY quality_days, name")]
            conti = {r["ring"]: r["n"] for r in db.execute("SELECT ring, COUNT(*) AS n FROM agents GROUP BY ring")}
        return [dict(r, members=conti.get(r["id"], 0)) for r in anelli]

    def save_ring(self, dati: dict) -> dict:
        from .updatepolicy import clean_ring
        anello = clean_ring(dati)
        ident = dati.get("id") or "r" + secrets.token_hex(5)
        with self._db() as db:
            try:
                db.execute("INSERT INTO rings (id, name, quality_days, feature_days, target_version, paused_until, active_hours) VALUES (?, ?, ?, ?, ?, ?, ?) "
                           "ON CONFLICT(id) DO UPDATE SET name = excluded.name, quality_days = excluded.quality_days, feature_days = excluded.feature_days, "
                           "target_version = excluded.target_version, paused_until = excluded.paused_until, active_hours = excluded.active_hours",
                           (ident, anello["name"], anello["quality_days"], anello["feature_days"], anello["target_version"], anello["paused_until"], anello["active_hours"]))
            except sqlite3.IntegrityError:
                raise CentralError("A ring with this name already exists.", 409) from None
        return next(r for r in self.rings() if r["id"] == ident)

    def delete_ring(self, ident: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM rings WHERE id = ?", (ident,))
            db.execute("UPDATE agents SET ring = '' WHERE ring = ?", (ident,))

    def assign_ring(self, agenti: List[str], ident: str, scope: Scope = None) -> int:
        if ident and ident not in {r["id"] for r in self.rings()}:
            raise CentralError("Unknown update ring.")
        with self._db() as db:
            visibili = None if scope is None else {x["id"] for x in self.agents(scope=scope)}
            return sum(db.execute("UPDATE agents SET ring = ? WHERE id = ?", (ident, a)).rowcount for a in agenti if visibili is None or a in visibili)

    # ---------- campaigns (2.12) ----------

    def create_campaign(self, nome: str, scadenza: str, destinatari: List[str], kind: str, payload: dict, by: str = "") -> dict:
        """A job sent to many PCs with a name and a deadline, followed until every PC has done it."""
        nome = str(nome or "").strip()
        if not 2 <= len(nome) <= 80:
            raise CentralError("Campaign name: 2-80 characters.")
        if scadenza and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(scadenza)):
            raise CentralError("Deadline as YYYY-MM-DD.")
        lotto = self.queue(destinatari, kind, payload, by)
        ident = "p" + secrets.token_hex(5)
        with self._db() as db:
            db.execute("INSERT INTO campaigns (id, name, batch, kind, deadline, created, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (ident, nome, lotto["batch"], kind, scadenza or "", now(), by))
        return next(c for c in self.campaigns() if c["id"] == ident)

    def campaigns(self, scope: Scope = None) -> List[dict]:
        oggi = datetime.now().date().isoformat()
        with self._db() as db:
            righe = db.execute("SELECT * FROM campaigns ORDER BY created DESC LIMIT 100").fetchall()
            stati = db.execute("SELECT j.batch, j.status, a.tenant FROM jobs j JOIN agents a ON a.id = j.agent_id WHERE j.batch IN "
                               "(SELECT batch FROM campaigns)").fetchall()
        fuori = []
        for c in righe:
            mie = [s for s in stati if s["batch"] == c["batch"] and (scope is None or s["tenant"] in scope)]
            if scope is not None and not mie:
                continue
            conta = {k: sum(1 for s in mie if s["status"] == k) for k in ("queued", "sent", "done", "error", "cancelled")}
            totale = len(mie)
            fuori.append(dict(c, total=totale, **conta, percent=round(100 * conta["done"] / totale) if totale else 0,
                              overdue=bool(c["deadline"]) and c["deadline"] < oggi and conta["queued"] + conta["sent"] > 0))
        return fuori

    # ---------- clients (tenants, 2.11) ----------

    def tenants(self) -> List[dict]:
        with self._db() as db:
            righe = db.execute("SELECT * FROM tenants ORDER BY name").fetchall()
            conti = {r["tenant"]: r["n"] for r in db.execute("SELECT tenant, COUNT(*) AS n FROM agents GROUP BY tenant")}
            accessi: Dict[str, List[str]] = {}
            for r in db.execute("SELECT username, tenant FROM tenant_access ORDER BY username"):
                accessi.setdefault(r["tenant"], []).append(r["username"])
        return [dict(r, agents=conti.get(r["id"], 0), users=accessi.get(r["id"], [])) for r in righe]

    def save_tenant(self, dati: dict) -> dict:
        nome = str(dati.get("name", "")).strip()
        if not re.fullmatch(r"[\w .,&'\-]{2,60}", nome):
            raise CentralError("Client name: 2-60 letters, digits, spaces and . , & ' -")
        ident = str(dati.get("id", "") or "")
        with self._db() as db:
            try:
                if ident:
                    if not db.execute("UPDATE tenants SET name = ?, notes = ? WHERE id = ?", (nome, str(dati.get("notes", ""))[:500], ident)).rowcount:
                        raise CentralError("Client not found.", 404)
                else:
                    ident = "k" + secrets.token_hex(5)
                    db.execute("INSERT INTO tenants (id, name, notes, created) VALUES (?, ?, ?, ?)", (ident, nome, str(dati.get("notes", ""))[:500], now()))
            except sqlite3.IntegrityError:
                raise CentralError("A client with this name already exists.", 409) from None
        return next(t for t in self.tenants() if t["id"] == ident)

    def delete_tenant(self, ident: str) -> None:
        with self._db() as db:
            if db.execute("SELECT 1 FROM agents WHERE tenant = ?", (ident,)).fetchone():
                raise CentralError("Move or remove the PCs of this client first.", 409)
            # Not fail-open: dropping the last limit of a user would let them see every client.
            if db.execute("SELECT 1 FROM tenant_access WHERE tenant = ?", (ident,)).fetchone():
                raise CentralError("Remove the people limited to this client first (Who sees which clients).", 409)
            if not db.execute("DELETE FROM tenants WHERE id = ?", (ident,)).rowcount:
                raise CentralError("Client not found.", 404)
            db.execute("DELETE FROM tenant_access WHERE tenant = ?", (ident,))

    def move_to_tenant(self, agenti: List[str], ident: str) -> int:
        with self._db() as db:
            if ident and not db.execute("SELECT 1 FROM tenants WHERE id = ?", (ident,)).fetchone():
                raise CentralError("Unknown client.", 404)
            return sum(db.execute("UPDATE agents SET tenant = ? WHERE id = ?", (ident, a)).rowcount for a in agenti if isinstance(a, str))

    def set_access(self, username: str, tenants: List[str]) -> List[str]:
        """The clients a console user may see. No client = every client (the provider's own staff)."""
        if not isinstance(tenants, list) or not all(isinstance(t, str) for t in tenants):
            raise CentralError("A list of clients.")
        noti = {t["id"] for t in self.tenants()}
        if any(t not in noti for t in tenants):
            raise CentralError("Unknown client.", 404)
        with self._db() as db:
            db.execute("DELETE FROM tenant_access WHERE username = ?", (username,))
            for t in sorted(set(tenants)):
                db.execute("INSERT INTO tenant_access (username, tenant) VALUES (?, ?)", (username, t))
        return sorted(set(tenants))

    def scope_for(self, username: Optional[str]) -> Scope:
        if not username:
            return None
        with self._db() as db:
            righe = db.execute("SELECT tenant FROM tenant_access WHERE username = ?", (username,)).fetchall()
        return {r["tenant"] for r in righe} if righe else None

    def overview(self, scope: Scope = None) -> dict:
        a = self.agents(scope=scope)
        oggi = datetime.now().date().isoformat()
        return {"agents": len(a), "online": sum(x["online"] for x in a), "weak": sum(1 for x in a if (x["overall"] or 100) < 60),
                "warranty_expired": sum(1 for x in a if x["warranty_until"] and x["warranty_until"] < oggi),
                "compliance": round(sum(x["compliance"] for x in a if x["compliance"] is not None) / max(1, sum(1 for x in a if x["compliance"] is not None)), 1)
                if any(x["compliance"] is not None for x in a) else None,
                "queued": sum(x["queued"] for x in a), "groups": len(self.groups()), "tenants": len(self.tenants())}


def server_http(server: Server, porta: int, data_dir: Path, tls: bool = True) -> ThreadingHTTPServer:
    """The HTTPS endpoint the agents contact: enroll and heartbeat, nothing else."""

    class Gestore(BaseHTTPRequestHandler):
        server_version = "WMM-Central"

        def log_message(self, *a):
            pass

        def _answer(self, stato: int, corpo: dict) -> None:
            dati = json.dumps(corpo).encode("utf-8")
            self.send_response(stato)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(dati)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dati)

        def do_POST(self):  # noqa: N802
            try:
                lunghezza = min(int(self.headers.get("Content-Length") or 0), 4_000_000)
            except ValueError:
                lunghezza = 0
            corpo = self.rfile.read(lunghezza)
            h = self.headers
            try:
                if self.path == API + "/enroll":
                    self._answer(200, server.enroll(h.get(AGENT, ""), h.get(TIME, ""), h.get(NONCE, ""), corpo, h.get(SIG, ""), self.client_address[0]))
                    return
                if self.path != API + "/heartbeat":
                    self._answer(404, {"error": "Not found."})
                    return
                agente = server.authenticate(h.get(AGENT, ""), "POST", self.path, h.get(TIME, ""), h.get(NONCE, ""), corpo, h.get(SIG, ""))
                if agente is None:
                    self._answer(403, {"error": "Unknown agent or wrong signature."})
                    return
                self._answer(200, server.heartbeat(agente, json.loads(corpo.decode("utf-8") or "{}"), self.client_address[0]))
            except CentralError as e:
                self._answer(e.status, {"error": str(e)})
            except (ValueError, UnicodeDecodeError):
                self._answer(400, {"error": "Bad request."})

        def do_GET(self):  # noqa: N802
            self._answer(404, {"error": "Not found."})

    http = ThreadingHTTPServer(("0.0.0.0", porta), Gestore)
    http.daemon_threads = True
    if tls:
        from . import tlsutil
        tlsutil.wrap(http, data_dir)
    threading.Thread(target=http.serve_forever, name="wmm-central", daemon=True).start()
    return http


# ======================================================================= agent side

INVENTORY_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$cs = Get-CimInstance Win32_ComputerSystem; $bios = Get-CimInstance Win32_BIOS; $os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$disks = @(Get-PhysicalDisk | ForEach-Object { [ordered]@{ model = "$($_.FriendlyName)"; size_gb = [math]::Round($_.Size / 1GB); media = "$($_.MediaType)"; health = "$($_.HealthStatus)" } })
$nics = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | ForEach-Object {
  [ordered]@{ name = "$($_.Name)"; mac = "$($_.MacAddress)"; ip = @(Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 | ForEach-Object { $_.IPAddress }) } })
[ordered]@{ manufacturer = "$($cs.Manufacturer)"; model = "$($cs.Model)"; serial = "$($bios.SerialNumber)"; bios = "$($bios.SMBIOSBIOSVersion)";
  cpu = "$($cpu.Name)".Trim(); cores = $cpu.NumberOfCores; ram_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB);
  os = "$($os.Caption)"; build = "$($os.BuildNumber)"; installed = $os.InstallDate.ToString('s'); boot = $os.LastBootUpTime.ToString('s');
  domain = "$($cs.Domain)"; user = "$($cs.UserName)"; disks = $disks; nics = $nics } | ConvertTo-Json -Depth 4 -Compress
"""


def collect_inventory(runner=None) -> dict:
    """Hardware (model, serial, BIOS, processor, memory, disks, network) and installed programs of this PC."""
    from .crashes import run_json
    hw = run_json(INVENTORY_SCRIPT, runner, timeout=120)
    try:
        from .inventory import installed_apps
        programmi = [{"name": a.get("name"), "version": a.get("version"), "publisher": a.get("publisher")} for a in installed_apps()][:3000]
    except Exception:  # noqa: BLE001 - the hardware alone is still useful
        programmi = []
    return {"hardware": hw, "software": programmi, "collected": now()}

CODE = re.compile(r"wmm://([\w.\-]+|\[[0-9a-fA-F:]+\]):(\d{2,5})/([A-Z2-9]{6})-([A-Z2-9]{20})#([0-9A-F]{64})")


def _client_path(data_dir: Path) -> Path:
    return Path(data_dir) / "central_client.json"


def client_settings(data_dir: Path) -> dict:
    try:
        d = json.loads(securestore.read_text(_client_path(data_dir)))
    except (OSError, ValueError):
        d = {}
    return {"server": d.get("server", ""), "port": d.get("port"), "fingerprint": d.get("fingerprint", ""), "agent_id": d.get("agent_id", ""),
            "enrolled": bool(d.get("secret")), "interval": int(d.get("interval") or 300), "level": d.get("level") or "safe",
            "last_contact": d.get("last_contact"), "last_error": d.get("last_error", ""), "inventory_at": d.get("inventory_at")}


def _client_write(data_dir: Path, **campi) -> None:
    try:
        d = json.loads(securestore.read_text(_client_path(data_dir)))
    except (OSError, ValueError):
        d = {}
    d.update(campi)
    securestore.write_text(_client_path(data_dir), json.dumps(d, indent=1))


def _fp(testo: str) -> str:
    t = testo.replace(":", "").upper()
    return ":".join(t[i:i + 2] for i in range(0, len(t), 2))


def request(host: str, porta: int, fingerprint: str, percorso: str, corpo: dict, segreto: str, agent_id: str) -> dict:
    """A signed POST over HTTPS to the server, accepted only from the pinned certificate."""
    import http.client
    from . import tlsutil
    dati = json.dumps(corpo).encode("utf-8")
    istante, nonce = str(int(time.time())), secrets.token_hex(12)
    intestazioni = {"Content-Type": "application/json", AGENT: agent_id, TIME: istante, NONCE: nonce,
                    SIG: signature(segreto, "POST", percorso, istante, nonce, dati), "Host": f"{host}:{porta}"}
    sock, _ = tlsutil.pinned_connection(host.strip("[]"), int(porta), fingerprint, timeout=20)
    conn = http.client.HTTPConnection(host.strip("[]"), int(porta), timeout=60)
    conn.sock = sock
    try:
        conn.request("POST", percorso, body=dati, headers=intestazioni)
        r = conn.getresponse()
        risposta = json.loads(r.read(8_000_000).decode("utf-8") or "{}")
        if r.status != 200:
            raise CentralError(risposta.get("error") or f"HTTP {r.status}", r.status)
        return risposta
    finally:
        conn.close()


def enroll(data_dir: Path, codice: str, hostname: str, machine_id: str, req=None) -> dict:
    m = CODE.fullmatch((codice or "").strip())
    if not m:
        raise CentralError("Paste the whole enrollment code (wmm://…) shown by the central server.")
    host, porta, ident, segreto, fp = m.group(1), int(m.group(2)), m.group(3), m.group(4), _fp(m.group(5))
    risposta = (req or request)(host, porta, fp, API + "/enroll", {"hostname": hostname, "machine_id": machine_id}, segreto, ident)
    _client_write(data_dir, server=host, port=porta, fingerprint=fp, agent_id=risposta["agent_id"], secret=notify.protect(risposta["secret"]),
                  last_error="", last_contact=now())
    return client_settings(data_dir)


def leave(data_dir: Path) -> None:
    _client_path(data_dir).unlink(missing_ok=True)


def set_client(data_dir: Path, interval=None, level=None) -> dict:
    campi = {}
    if interval is not None:
        if isinstance(interval, bool) or not isinstance(interval, int) or not 60 <= interval <= 86400:
            raise CentralError("Contact the server every 60 seconds to 24 hours.")
        campi["interval"] = interval
    if level is not None:
        if level not in LEVELS:
            raise CentralError("What the server may run: reports, safe or all.")
        campi["level"] = level
    _client_write(data_dir, **campi)
    return client_settings(data_dir)


def allowed_job(livello: str, lavoro: dict) -> Optional[str]:
    """Why this PC refuses a job, or None. Decided here, whatever the server asks."""
    from . import actions
    tipo, carico = lavoro.get("kind"), lavoro.get("payload") or {}
    if tipo not in JOB_KINDS and tipo not in V2_KINDS:
        return f"this PC does not understand '{tipo}' jobs"
    if tipo in ("inventory", "baseline") and not carico.get("fix"):
        return None
    if tipo == "actions":
        for a in carico.get("actions", []):
            azione = actions.CATALOG.get(a)
            if azione is None or a.startswith("custom."):
                return f"unknown tool {a}"
            if azione.kind == "report":
                continue
            if livello == "reports" or (livello == "safe" and azione.risk != "safe"):
                return f"{azione.title} is not allowed from the central server on this PC"
        return None
    if livello != "all":
        return "software, update policies and fixes from the central server need the level 'everything' on this PC"
    return None


class Client:
    """The agent side, in a background thread of the console or of the background agent."""

    def __init__(self, data_dir: Path, execute: Callable[[dict], dict], summary: Callable[[], dict], hostname: str, machine_id: str, version: str):
        self.data_dir, self.execute, self.summary = Path(data_dir), execute, summary
        self.hostname, self.machine_id, self.version = hostname, machine_id, version
        self._stop = threading.Event()
        self._pending: List[dict] = []
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="wmm-central-client", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            s = client_settings(self.data_dir)
            if s["enrolled"]:
                try:
                    self.contact()
                except Exception as e:  # noqa: BLE001 - the server is down or unreachable: try again later
                    _client_write(self.data_dir, last_error=str(e)[:200])
            self._stop.wait(max(60, s["interval"]))

    def contact(self, req=None) -> dict:
        from . import baselines
        try:
            d = json.loads(securestore.read_text(_client_path(self.data_dir)))
        except (OSError, ValueError):
            raise CentralError("This PC is not enrolled.", 409) from None
        s = client_settings(self.data_dir)
        corpo = {"protocol": PROTOCOL, "os": "windows", "version": self.version, "level": s["level"],
                 "summary": self.summary(), "results": self._pending}
        oggi = datetime.now().date().isoformat()
        if not (s["inventory_at"] or "").startswith(oggi):
            corpo["inventory"] = collect_inventory()
            corpo["compliance"] = baselines.last_summary(self.data_dir)
        risposta = (req or request)(d["server"], d["port"], d["fingerprint"], API + "/heartbeat", corpo, notify.unprotect(d["secret"]), d["agent_id"])
        self._pending = []
        _client_write(self.data_dir, last_contact=now(), last_error="", **({"inventory_at": now()} if "inventory" in corpo else {}))
        if risposta.get("ring") and s["level"] == "all":  # the same rule as a "policy" job
            try:
                from . import updatepolicy
                updatepolicy.apply_ring(updatepolicy.clean_ring(risposta["ring"]), preview=False)
            except Exception:  # noqa: BLE001 - recorded at the next job
                pass
        for lavoro in risposta.get("jobs", []):
            if lavoro.get("kind") == "relocate":  # the server moves: same certificate, new address (2.11)
                self._pending.append({"job_id": lavoro["job_id"], **self._relocate(lavoro.get("payload") or {})})
                continue
            motivo = allowed_job(s["level"], lavoro)
            if motivo:
                self._pending.append({"job_id": lavoro["job_id"], "status": "error", "result": {"error": motivo}})
                continue
            if lavoro.get("kind") == "settings":
                self._pending.append({"job_id": lavoro["job_id"], **self._settings(lavoro.get("payload") or {})})
                continue
            if lavoro.get("kind") == "remote_desktop":
                self._pending.append({"job_id": lavoro["job_id"], **self._remote(d, lavoro.get("payload") or {})})
                continue
            try:
                self._pending.append({"job_id": lavoro["job_id"], "status": "done", "result": self.execute(lavoro)})
            except Exception as e:  # noqa: BLE001 - one failed job does not stop the others
                self._pending.append({"job_id": lavoro["job_id"], "status": "error", "result": {"error": str(e)[:300]}})
        return risposta

    def _remote(self, d: dict, carico: dict, enabled=rdp_enabled, opener=None) -> dict:
        """A remote desktop session asked by the centre (v2): RDP only, and only when Remote Desktop is already on in
        Windows; the person who signs in still needs a Windows account of this PC."""
        if carico.get("protocol") != "rdp":
            return {"status": "error", "result": {"error": "this PC offers remote desktop over RDP only"}}
        if not enabled():
            return {"status": "error", "result": {"error": "Remote Desktop is off on this PC: turn it on in Settings, "
                                                           "System, Remote Desktop (Windows Pro or Server)"}}
        try:
            minuti = int(carico.get("minutes", 60))
            connect_remote(str(d["server"]), int(carico.get("relay_port", 8771)), str(d["fingerprint"]),
                           str(carico.get("session", "")), str(carico.get("token", "")), max(5, min(minuti, 240)),
                           opener=opener)
        except ConnectionRefusedError:
            return {"status": "error", "result": {"error": "nothing answers on 127.0.0.1:3389 (Remote Desktop service)"}}
        except (OSError, CentralError, ValueError) as e:
            return {"status": "error", "result": {"error": str(e)[:200]}}
        return {"status": "done", "result": {"session": carico.get("session"), "connected": True}}

    def _settings(self, carico: dict) -> dict:
        """Settings sent by the centre (v2): only CENTRAL_SETTINGS, each checked as if typed in Settings."""
        from . import appsettings
        grezzi = carico.get("values")
        valori: dict = grezzi if isinstance(grezzi, dict) else {}
        rifiutati = {k: "not a setting the central server may change on this PC" for k in valori if k not in CENTRAL_SETTINGS}
        scelti = {k: v for k, v in valori.items() if k in CENTRAL_SETTINGS}
        for k in list(scelti):
            try:
                appsettings.validate(k, scelti[k])
            except appsettings.SettingsError as e:
                rifiutati[k] = str(e)[:200]
                del scelti[k]
        if scelti:
            appsettings.save(self.data_dir, scelti)
        return {"status": "done" if scelti or not valori else "error",
                "result": {"applied": sorted(scelti), "refused": rifiutati}}

    def _relocate(self, carico: dict) -> dict:
        """Calls the server at a new address from the next contact. The pinned fingerprint does not change, so only a
        server that has the same certificate (restored from the backup) is accepted there."""
        host, porta = str(carico.get("host", "")), carico.get("port")
        if not HOST.fullmatch(host) or isinstance(porta, bool) or not isinstance(porta, int) or not 1024 <= porta <= 65535:
            return {"status": "error", "result": {"error": "invalid new address"}}
        _client_write(self.data_dir, server=host, port=porta, moved_at=now())
        return {"status": "done", "result": {"server": host, "port": porta}}
