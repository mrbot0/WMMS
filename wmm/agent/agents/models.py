"""The models the agents may think with (2.28). A person picks one, for all or for a single agent, among those that answer
on this PC (Ollama, LM Studio, llama.cpp, Jan, GPT4All...) and the services they have a key for. Two dialects are enough: the
one of OpenAI, spoken by every local server and by most services, and the one of Claude. Without a model the agents work all
the same, with their playbook.

What goes to a model outside this PC is cleaned first (scrub.py), counted, and stops at a daily limit. Keys are kept
encrypted, never shown again and never sent to another address: redirects are not followed."""
from __future__ import annotations

import http.client
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Sequence, Tuple

from .. import appsettings, inventory, notify, securestore
from .roster import TEAM
from .scrub import scrub

FILE = "agent_models.json"
CLAUDE_VERSION = "2026-10-21"
DAILY_LIMIT = 200           # requests a day to services, unless the person changes it
LOCAL_SECONDS, SERVICE_SECONDS, FIND_SECONDS = 240, 120, 1.5
MAX_ANSWER = 2 * 1024 * 1024
MAX_TOKENS, CLAUDE_TOKENS = 3000, 16000  # Claude counts its thinking too
CONTEXT, CONTEXT_SMALL = 16384, 8192     # tokens; the small one with less than 16 GB of memory
CACHE_SECONDS = 600
KEY = re.compile(r"[\x21-\x7e]{8,400}")
NOT_CHAT = re.compile(r"(?i)embed|rerank|whisper|tts|dall-e|image|moderation|transcri|realtime|audio|speech|veo|imagen|sora|clip\b|bge-|guard")
CLOUD = re.compile(r"(?i)[:-]cloud$")  # gpt-oss:120b-cloud: a model of Ollama that runs on its servers
REMOTE_SECONDS = 60
_LOCK = threading.RLock()


class ModelError(Exception):
    """The model did not answer: the text says why, in words for a person; `code` is the answer of the server, if there was one."""
    code = 0


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    url: str
    local: bool = False
    dialect: str = "openai"
    keys: str = ""  # the page where the person makes a key


PROVIDERS: Dict[str, Provider] = {p.id: p for p in (
    Provider("ollama", "Ollama", "http://127.0.0.1:11434/v1", True), Provider("lmstudio", "LM Studio", "http://127.0.0.1:1234/v1", True),
    Provider("llamacpp", "llama.cpp / LocalAI", "http://127.0.0.1:8080/v1", True), Provider("jan", "Jan", "http://127.0.0.1:1337/v1", True),
    Provider("gpt4all", "GPT4All", "http://127.0.0.1:4891/v1", True),
    Provider("claude", "Claude (Anthropic)", "https://api.anthropic.com/v1", dialect="claude", keys="https://platform.claude.com/settings/keys"),
    Provider("openai", "OpenAI", "https://api.openai.com/v1", keys="https://platform.openai.com/api-keys"),
    Provider("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", keys="https://aistudio.google.com/apikey"),
    Provider("mistral", "Mistral", "https://api.mistral.ai/v1", keys="https://console.mistral.ai/api-keys"),
    Provider("groq", "Groq", "https://api.groq.com/openai/v1", keys="https://console.groq.com/keys"),
    Provider("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", keys="https://openrouter.ai/keys"),
    Provider("custom", "Another server", ""),
)}


# ---------- what the person chose ----------

def _read(data_dir: Path) -> dict:
    try:
        d = json.loads(securestore.read_text(Path(data_dir) / FILE))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    chiavi, agenti, usate = d.get("keys"), d.get("agents"), d.get("used")
    limite = d.get("limit")
    return {"keys": {k: v for k, v in chiavi.items() if k in PROVIDERS and isinstance(v, str)} if isinstance(chiavi, dict) else {},
            "url": d["url"] if isinstance(d.get("url"), str) else "", "default": d["default"] if _split(d.get("default")) else "",
            "agents": {a: m for a, m in agenti.items() if a in TEAM and (m == "none" or _split(m))} if isinstance(agenti, dict) else {},
            "limit": limite if isinstance(limite, int) and not isinstance(limite, bool) and 1 <= limite <= 5000 else DAILY_LIMIT,
            "used": usate if isinstance(usate, dict) and isinstance(usate.get("n"), int) else {"day": "", "n": 0}}


def _write(data_dir: Path, d: dict) -> None:
    percorso = Path(data_dir) / FILE
    percorso.parent.mkdir(parents=True, exist_ok=True)
    securestore.write_text(percorso, json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _split(scelta) -> Optional[Tuple[str, str]]:
    """"provider/model" in its two parts; None when it is not a choice."""
    if not isinstance(scelta, str) or len(scelta) > 250 or "/" not in scelta:
        return None
    chi, modello = scelta.split("/", 1)
    return (chi, modello) if chi in PROVIDERS and modello and modello.isprintable() else None


def check_url(url: str) -> str:
    """The address of "another server", cleaned. Without encryption only this PC and the local network are accepted."""
    url = (url or "").strip().rstrip("/")
    parti = urllib.parse.urlsplit(url)
    if len(url) > 300 or parti.scheme not in ("http", "https") or not parti.hostname or parti.username or parti.password or parti.query or parti.fragment:
        raise ModelError("Write an address like http://192.168.1.20:11434/v1 or https://server.example.com/v1.")
    if parti.scheme == "http" and place(url) == "service":
        raise ModelError("Outside your network the address must start with https://.")
    return url if parti.path else url + "/v1"


def place(url: str) -> str:
    """Where a server is: "pc", "lan" or "service"."""
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        indirizzi = {ipaddress.ip_address(str(i[4][0]).split("%")[0]) for i in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)}
    except (OSError, ValueError):
        return "service"
    if indirizzi and all(i.is_loopback for i in indirizzi):
        return "pc"
    return "lan" if indirizzi and all(i.is_private and not i.is_link_local for i in indirizzi) else "service"


def change(data_dir: Path, corpo: dict) -> None:
    """default, agents, limit, url, key: only what is written changes."""
    with _LOCK:
        d = _read(data_dir)
        if "default" in corpo:
            if corpo["default"] != "" and not _split(corpo["default"]):
                raise ModelError("Unknown model.")
            d["default"] = corpo["default"]
        for agente, scelta in (corpo.get("agents") or {}).items():
            if agente not in TEAM or not (scelta in ("", "none") or _split(scelta)):
                raise ModelError("Unknown model.")
            d["agents"].pop(agente, None)
            if scelta:
                d["agents"][agente] = scelta
        if "limit" in corpo:
            if not isinstance(corpo["limit"], int) or isinstance(corpo["limit"], bool) or not 1 <= corpo["limit"] <= 5000:
                raise ModelError("The limit is a number from 1 to 5000.")
            d["limit"] = corpo["limit"]
        if "url" in corpo:
            nuovo = check_url(corpo["url"]) if corpo["url"] else ""
            if nuovo != d["url"]:
                d["keys"].pop("custom", None)  # a key is only for the server it was written for
            d["url"] = nuovo
        if "key" in corpo:
            chi, valore = (corpo["key"] or {}).get("provider"), str((corpo["key"] or {}).get("value") or "").strip()
            if chi not in PROVIDERS or PROVIDERS[chi].local or (valore and not KEY.fullmatch(valore)):
                raise ModelError("The key is not valid: copy it again.")
            d["keys"].pop(chi, None)
            if valore:
                d["keys"][chi] = notify.protect(valore)
        for scelta in [d["default"], *d["agents"].values()]:  # what no longer has an address or a key cannot be chosen
            parti = _split(scelta)
            if parti and not _ready(data_dir, d, parti[0]):
                d["default"] = "" if d["default"] == scelta else d["default"]
                d["agents"] = {a: m for a, m in d["agents"].items() if m != scelta}
        _write(data_dir, d)
        _CACHE.clear()


def _key(data_dir: Path, d: dict, chi: str) -> str:
    propria = notify.unprotect(d["keys"].get(chi, ""))
    if propria or chi != "claude":
        return propria
    from .. import assistant  # the key already written for the assistant
    return notify.unprotect(assistant._read(data_dir).get("api_key", ""))


def _ready(data_dir: Path, d: dict, chi: str) -> bool:
    return PROVIDERS[chi].local or (bool(d["url"]) if chi == "custom" else bool(_key(data_dir, d, chi)))


def _address(d: dict, chi: str) -> str:
    return d["url"] if chi == "custom" else PROVIDERS[chi].url


def _reach(d: dict, chi: str) -> Tuple[str, str]:
    """The address of a server and where it is now. Every request passes here: the name of "another server" can lead somewhere
    else tomorrow, and a key never goes out of the network without encryption."""
    if chi == "custom":
        check_url(d["url"])
        return d["url"], place(d["url"])
    return PROVIDERS[chi].url, "pc" if PROVIDERS[chi].local else "service"


def chosen(data_dir: Path, agent: str = "") -> str:
    """The model of an agent, or the one of all; empty when it works with its playbook only."""
    d = _read(data_dir)
    scelta = d["agents"].get(agent, d["default"])
    return "" if scelta == "none" else scelta


def label(data_dir: Path, scelta: str) -> dict:
    parti = _split(scelta)
    if not parti:
        return {}
    try:
        fuori = elsewhere(*parti)
    except ModelError:  # Ollama is closed now
        fuori = False
    return {"model": parti[1], "provider": PROVIDERS[parti[0]].name, "place": "service" if fuori else place(_address(_read(data_dir), parti[0]))}


# ---------- requests ----------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *argomenti, **opzioni):
        return None


def _open(richiesta: urllib.request.Request, secondi: float, dove: str) -> Any:
    """On this PC and in the local network never through the proxy; a service like every other connection of the console."""
    if dove == "service":
        return urllib.request.build_opener(_NoRedirect).open(richiesta, timeout=secondi)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open(richiesta, timeout=secondi)


OPEN: Callable[[urllib.request.Request, float, str], Any] = _open  # the tests put their own


def _headers(chi: str, chiave: str) -> Dict[str, str]:
    base = {"Accept": "application/json", "User-Agent": "WMM"}
    if PROVIDERS[chi].dialect == "claude":
        return dict(base, **{"x-api-key": chiave, "anthropic-version": CLAUDE_VERSION})
    return dict(base, Authorization=f"Bearer {chiave}") if chiave else base


def _all_of(r: Any, entro: float) -> bytes:
    """What a server answers, up to a size and a moment: one that sends a letter now and then does not keep an agent busy for hours."""
    leggi, pezzi, quanti = getattr(r, "read1", r.read), [], 0
    while quanti < MAX_ANSWER:
        pezzo = leggi(65536)
        if not pezzo:
            break
        pezzi.append(pezzo)
        quanti += len(pezzo)
        if time.monotonic() > entro:
            raise TimeoutError
    return b"".join(pezzi)[:MAX_ANSWER]


_REMOTE: List[Tuple[float, FrozenSet[str]]] = []


def elsewhere(chi: str, modello: str) -> bool:
    """Ollama also lists models that run on its own servers: they answer on this PC, but what is written goes out."""
    if chi not in ("ollama", "custom"):
        return False
    if CLOUD.search(modello):
        return True
    if chi == "custom":
        return False
    if not _REMOTE or time.time() - _REMOTE[0][0] > REMOTE_SECONDS:
        try:
            dati = _ask("ollama", re.sub(r"/v1$", "", PROVIDERS["ollama"].url) + "/api/tags", "", FIND_SECONDS * 4, "pc").get("models")
        except ModelError as e:
            if e.code != 404:
                raise
            dati = []  # another program, which has no such list
        _REMOTE[:] = [(time.time(), frozenset(str(m.get(k)) for m in dati or [] if isinstance(m, dict) and (m.get("remote_host") or m.get("remote_model")) for k in ("name", "model")))]
    return modello in _REMOTE[0][1]


def _ask(chi: str, url: str, chiave: str, secondi: float, dove: str, corpo: Optional[dict] = None) -> dict:
    nome = PROVIDERS[chi].name
    dati = None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    richiesta = urllib.request.Request(url, data=dati, headers=dict(_headers(chi, chiave), **({"Content-Type": "application/json"} if dati else {})))
    try:
        with OPEN(richiesta, secondi, dove) as r:
            letto = json.loads(_all_of(r, time.monotonic() + secondi).decode("utf-8"))
    except urllib.error.HTTPError as e:
        e.close()
        errore = ModelError({401: "The key was refused.", 403: "The key was refused.", 402: "The credit is finished.", 404: "The server no longer has this model.",
                          429: "Too many requests, or the credit is finished."}.get(e.code, f"{nome} answered with an error (HTTP {e.code})."))
        errore.code = e.code
        raise errore from None
    except (OSError, http.client.HTTPException, ValueError):  # no connection, too slow, not JSON
        raise ModelError(f"No answer from {nome}.") from None
    if not isinstance(letto, dict):
        raise ModelError(f"No answer from {nome}.")
    return letto


def _list(chi: str, url: str, chiave: str, secondi: float, dove: str) -> List[dict]:
    """The models of a server that can talk; whatever else answers on that port is not a server of models."""
    dati = _ask(chi, url + "/models" + ("?limit=100" if PROVIDERS[chi].dialect == "claude" else ""), chiave, secondi, dove).get("data")
    if not isinstance(dati, list):
        raise ModelError(f"No answer from {PROVIDERS[chi].name}.")
    fuori: List[dict] = []
    for m in dati:
        ident = m.get("id") if isinstance(m, dict) else None
        if isinstance(ident, str) and 0 < len(ident) <= 200 and ident.isprintable() and not NOT_CHAT.search(ident):
            ident = ident[7:] if ident.startswith("models/") else ident  # Gemini
            fuori.append({"id": f"{chi}/{ident}", "name": str(m.get("display_name") or ident)[:100], "outside": dove != "service" and elsewhere(chi, ident)})
    return sorted(fuori, key=lambda m: m["name"].lower())[:300]


_CACHE: Dict[str, Tuple[float, dict]] = {}


def find(data_dir: Path, again: bool = False) -> List[dict]:
    """Every server with its models, or with the reason why it does not answer. The local ones that are not there are left out."""
    d = _read(data_dir)
    fuori_consentito = appsettings.allowed(data_dir, "agent_models")

    def uno(chi: str) -> Optional[dict]:
        p = PROVIDERS[chi]
        if not _ready(data_dir, d, chi):
            return None
        try:
            url, dove = _reach(d, chi)
        except ModelError as e:
            return {"id": chi, "name": p.name, "place": "service", "models": [], "error": str(e)}
        pronto: Dict[str, Any] = {"id": chi, "name": p.name, "place": dove, "models": [], "error": ""}
        if dove != "pc" and not fuori_consentito:
            return dict(pronto, error="Turned off in Settings › Connections.")
        vecchio = _CACHE.get(chi)
        if vecchio and not again and dove == "service" and time.time() - vecchio[0] < CACHE_SECONDS:
            return vecchio[1]
        try:
            pronto["models"] = _list(chi, url, _key(data_dir, d, chi), FIND_SECONDS if dove == "pc" else 15, dove)
        except ModelError as e:
            return None if p.local else dict(pronto, error=str(e))
        if not fuori_consentito:
            pronto["models"] = [m for m in pronto["models"] if not m["outside"]]
        _CACHE[chi] = (time.time(), pronto)
        return pronto
    with ThreadPoolExecutor(6) as gruppo:
        return [s for s in gruppo.map(uno, PROVIDERS) if s]


def view(data_dir: Path, again: bool = False) -> dict:
    d = _read(data_dir)
    return {"servers": find(data_dir, again), "default": d["default"], "agents": d["agents"], "limit": d["limit"], "used": _used(d), "url": d["url"],
            "allowed": appsettings.allowed(data_dir, "agent_models"),
            "services": [{"id": p.id, "name": p.name, "keys": p.keys, "key": bool(d["keys"].get(p.id)), "ready": _ready(data_dir, d, p.id)} for p in PROVIDERS.values() if not p.local],
            "known": [p.name for p in PROVIDERS.values() if p.local]}


def _used(d: dict) -> int:
    return d["used"]["n"] if d["used"].get("day") == date.today().isoformat() else 0


def _count(data_dir: Path) -> None:
    with _LOCK:
        d = _read(data_dir)
        n = _used(d)
        if n >= d["limit"]:
            raise ModelError("The limit of requests of today was reached.")
        _write(data_dir, dict(d, used={"day": date.today().isoformat(), "n": n + 1}))


def merged(messages: Sequence[dict]) -> List[dict]:
    """Two messages in a row of the same side become one: many small models accept only a question and an answer in turn."""
    fuori: List[dict] = []
    for m in messages:
        if fuori and fuori[-1]["role"] == m["role"]:
            fuori[-1] = {"role": m["role"], "content": fuori[-1]["content"] + "\n\n" + m["content"]}
        else:
            fuori.append({"role": m["role"], "content": m["content"]})
    return fuori


def complete(data_dir: Path, scelta: str, system: str, messages: Sequence[dict]) -> str:
    """One answer of the model, as text."""
    parti = _split(scelta)
    if not parti:
        raise ModelError("No model was chosen.")
    chi, modello = parti
    d = _read(data_dir)
    if not _ready(data_dir, d, chi):
        raise ModelError("The key of this service is missing.")
    url, dove = _reach(d, chi)
    fuori = dove == "service" or elsewhere(chi, modello)
    if (fuori or dove != "pc") and not appsettings.allowed(data_dir, "agent_models"):
        raise ModelError("Models outside this PC are turned off (Settings › Connections).")
    if fuori or not PROVIDERS[chi].local:  # "another server" on this PC can pass everything on to a service
        system = scrub(system)
        messages = [dict(m, content=scrub(m["content"])) for m in messages]
    if fuori:
        _count(data_dir)
    turni, secondi = merged(messages), SERVICE_SECONDS if dove == "service" else LOCAL_SECONDS
    if PROVIDERS[chi].dialect == "claude":
        r = _ask(chi, url + "/messages", _key(data_dir, d, chi), secondi, dove, {"model": modello, "max_tokens": CLAUDE_TOKENS, "system": system, "messages": turni})
        if r.get("stop_reason") == "refusal":
            raise ModelError("The model declined to answer.")
        testo = "\n".join(str(b.get("text") or "") for b in r.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
    else:
        corpo: Dict[str, Any] = {"model": modello, "messages": [{"role": "system", "content": system}, *turni], "stream": False}
        corpo["max_completion_tokens" if chi == "openai" else "max_tokens"] = MAX_TOKENS
        if dove != "service":
            corpo["temperature"] = 0.2  # some services refuse it
        r = _ollama(url, corpo, secondi) if chi == "ollama" else _ask(chi, url + "/chat/completions", _key(data_dir, d, chi), secondi, dove, corpo)
        scelte = r.get("choices")
        messaggio = scelte[0].get("message") if isinstance(scelte, list) and scelte and isinstance(scelte[0], dict) else r.get("message")
        testo = str((messaggio or {}).get("content") or "") if isinstance(messaggio, dict) else ""
    # What a model thinks aloud before the answer is not the answer.
    testo = re.sub(r"(?s)<think(?:ing)?>.*?</think(?:ing)?>", "", testo)
    testo = re.sub(r"(?s)^.*</think(?:ing)?>", "", testo).strip()
    if not testo:
        raise ModelError("The model gave an empty answer.")
    return testo


def _ollama(url: str, corpo: dict, secondi: float) -> dict:
    """In its own dialect Ollama takes the length of the context, which in the one of OpenAI stays 4096 tokens: the instructions of an agent,
    what it read and the answer do not fit, and the beginning is lost without a word."""
    nativo = {k: corpo[k] for k in ("model", "messages", "stream")}
    nativo["options"] = {"num_ctx": context(), "num_predict": corpo["max_tokens"], "temperature": corpo["temperature"]}
    try:
        return _ask("ollama", re.sub(r"/v1$", "", url) + "/api/chat", "", secondi, "pc", nativo)
    except ModelError as e:
        if e.code != 404:
            raise
        return _ask("ollama", url + "/chat/completions", "", secondi, "pc", corpo)  # something else that answers at its address


def context() -> int:
    """Tokens a model of Ollama keeps in mind. Always the same on one PC: at every change Ollama loads the model again."""
    return CONTEXT if inventory.memory_status()["total_gb"] >= 15 else CONTEXT_SMALL


def try_it(data_dir: Path, scelta: str) -> dict:
    """A question with a known answer, to see that a model works and how long it takes."""
    da = time.time()
    testo = complete(data_dir, scelta, "You check a connection. Answer with one JSON object and nothing else.", [{"role": "user", "content": 'Write exactly: {"move": "answer", "text": "ok"}'}])
    from .talk import move
    capito = (move(testo) or {}).get("move") == "answer"
    return {"seconds": round(time.time() - da, 1), "understood": capito}


def forget_lists() -> None:
    """The lists of the servers are asked for again: after a download, and between a test and another."""
    _CACHE.clear()
    _REMOTE.clear()


forget_secrets = forget_lists
