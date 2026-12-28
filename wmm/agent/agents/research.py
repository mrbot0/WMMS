"""When an agent is not sure (2.28). It looks in its notes first; if they do not say, and the person allows it, it asks
Microsoft Learn and Super User (public interfaces, no key), and writes down what it found with its source. Without internet
the doubt stays open and is tried again the day after.

Only words cleaned of personal details leave the PC (scrub.py). Only these two sites are opened, and only pages found by
the search itself. What a page says is something read, never an order: nothing here starts anything."""
from __future__ import annotations

import gzip
import html
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .. import appsettings
from ..store import Store
from . import observe, words
from .scrub import scrub

LEARN, STACK = "https://learn.microsoft.com/", "https://api.stackexchange.com/2.3/"
# Learn also talks about servers in the cloud and programming: these are the parts about a PC.
ABOUT_PC = re.compile(r"/(?:windows|troubleshoot/windows-client|troubleshoot/microsoft-365-apps|defender|defender-endpoint|sysinternals|surface|officeupdates|microsoft-365-apps|deployedge|deployoffice|powershell/module/(?:defender|storage|netadapter|dism|scheduledtasks))/", re.I)
SECONDS = 12
MAX_BYTES = 1024 * 1024
EXCERPT = 900
KEEP_DAYS = 180   # answers about Windows grow old
MAX_NOTES = 200   # of one agent
TRIES = 5         # days in a row in which an open doubt is looked up again
FIELDS = "id, agent, person, question, answer, source, url, state, origin, created, expires, used, tries"


class ResearchError(Exception):
    """It could not search: the text says why."""


# ---------- searching ----------

class _SameSites(urllib.request.HTTPRedirectHandler):
    """A page that moved is followed only inside the two sites: nobody else receives a request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith((LEARN, STACK)) else None


def _open(url: str, headers: Dict[str, str]) -> bytes:
    with urllib.request.build_opener(_SameSites).open(urllib.request.Request(url, headers=dict({"User-Agent": "WMM", "Accept-Encoding": "gzip"}, **headers)), timeout=SECONDS) as r:
        if not r.geturl().startswith((LEARN, STACK)):
            raise ValueError("another site")
        dati = r.read(MAX_BYTES)
        return gzip.decompress(dati) if r.headers.get("Content-Encoding") == "gzip" else dati


OPEN: Callable[[str, Dict[str, str]], bytes] = _open  # the tests put their own


def _json(url: str) -> Any:
    return json.loads(OPEN(url, {"Accept": "application/json"}).decode("utf-8"))


def _plain(testo: str) -> str:
    """The words of a page, without its marks."""
    testo = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", testo)
    testo = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</(?:p|li|h\d|pre|div)>|<br\s*/?>", "\n", testo)))
    testo = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", testo)                                  # links of Markdown
    testo = re.sub(r"(?m)^(?:#+|>+|\s*[-*])\s+|^\s*```\w*\s*$|\*\*|`", "", testo)
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", testo)).strip()


def _passage(testo: str, parole: Sequence[str]) -> str:
    """The part of a page that talks about the question."""
    righe = [r.strip() for r in testo.split("\n") if len(r.strip()) > 25]
    if not righe:
        return ""
    voti = [len(set(words.tokens(r)) & set(parole)) for r in righe]
    da = max(range(len(righe)), key=lambda i: (sum(voti[i:i + 4]), -i))
    fuori = ""
    for r in righe[da:]:
        if len(fuori) + len(r) > EXCERPT:
            break
        fuori += r + "\n"
    return (fuori or righe[da][:EXCERPT]).strip()


def _about(testo: str, parole: Sequence[str], codici: Sequence[str]) -> float:
    """How much of the question is in a result."""
    if codici and any(c.lower() in testo.lower() for c in codici):
        return 1.0
    return len(set(words.tokens(testo)) & set(parole)) / (len(set(parole)) or 1)


def _learn(domanda: str, lang: str, parole: Sequence[str], codici: Sequence[str]) -> List[dict]:
    dati = _json(LEARN + "api/search?" + urllib.parse.urlencode({"search": domanda, "locale": "it-it" if lang == "it" else "en-us", "$top": 8}))
    trovati: List[Dict[str, Any]] = []
    for r in dati.get("results") or []:
        url, titolo = str(r.get("url") or ""), _plain(str(r.get("title") or ""))
        testo = _plain(str(r.get("description") or ""))
        if url.startswith(LEARN) and ABOUT_PC.search(url):
            trovati.append({"title": titolo[:160], "url": url.split("?")[0][:400], "source": "Microsoft Learn", "text": testo[:EXCERPT], "about": _about(f"{titolo} {testo}", parole, codici)})
    trovati = sorted((t for t in trovati if t["about"] >= 0.4), key=lambda t: -t["about"])[:2]
    for t in trovati[:1]:  # the page itself says more than the line under its title
        try:
            pagina = OPEN(t["url"], {"Accept": "text/markdown"}).decode("utf-8", "replace")
            if not pagina.lstrip().startswith("<"):
                t["text"] = _passage(_plain(re.sub(r"(?s)\A---.*?\n---\n", "", pagina)), parole) or t["text"]
        except (OSError, ValueError):
            pass
    return trovati


def _super_user(domanda: str, parole: Sequence[str], codici: Sequence[str]) -> List[dict]:
    comune = {"site": "superuser", "filter": "withbody"}
    dati = _json(STACK + "search/advanced?" + urllib.parse.urlencode(dict(comune, order="desc", sort="relevance", q=domanda, accepted="True", pagesize=4)))
    buone = [(q, _about(f"{html.unescape(str(q.get('title') or ''))} {_plain(str(q.get('body') or ''))[:600]}", parole, codici)) for q in dati.get("items") or []]
    # The title says what a question is about: two words in common in its text say little.
    buone = sorted((x for x in buone if x[1] >= 0.5 and isinstance(x[0].get("accepted_answer_id"), int) and _about(html.unescape(str(x[0].get("title") or "")), parole, codici)), key=lambda x: -x[1])[:2]
    if not buone:
        return []
    risposte = _json(STACK + f"answers/{';'.join(str(q['accepted_answer_id']) for q, _ in buone)}?" + urllib.parse.urlencode(comune))
    testi = {r.get("answer_id"): _plain(str(r.get("body") or "")) for r in risposte.get("items") or []}
    return [{"title": html.unescape(str(q.get("title") or ""))[:160], "url": f"https://superuser.com/a/{q['accepted_answer_id']}", "source": "Super User", "text": _passage(testi[q["accepted_answer_id"]], parole), "about": v}
            for q, v in buone if testi.get(q["accepted_answer_id"])]


def allowed(data_dir: Path) -> bool:
    return appsettings.allowed(data_dir, "research")


def search(data_dir: Path, domanda: str, lang: str = "it", english: str = "") -> List[dict]:
    """What the two sites say about a question, the best first; `english` is for Super User, which speaks only English."""
    if not allowed(data_dir):
        raise ResearchError("Searching on the internet is turned off (Settings › Connections).")
    if observe.READINGS["offline"]():
        raise ResearchError("There is no internet.")
    domanda, english = scrub(domanda).strip()[:200], scrub(english).strip()[:200]
    codici = words.codes(domanda)
    parole = words.tokens(domanda)
    if not parole and not codici:
        raise ResearchError("Not enough words to search.")
    trovati, muti = [], 0
    straniera = english or (domanda if lang != "it" else " ".join(codici))
    giri: List[Callable[[], List[dict]]] = [lambda: _learn(domanda, lang, parole, codici)]
    if straniera:
        giri.append(lambda: _super_user(straniera, words.tokens(straniera), codici))
    for giro in giri:
        try:
            trovati += giro()
        except (OSError, ValueError, AttributeError, TypeError):  # no answer, or not what it was
            muti += 1
    if muti == len(giri):
        raise ResearchError("The sites did not answer.")
    return [t for t in sorted(trovati, key=lambda t: -t["about"]) if t["text"]][:3]


# ---------- notes ----------

class Notes:
    """What the agents learned, in wmm.db: a question, its answer, where it comes from, until when it is good. What comes
    from a conversation belongs to who was talking, like the conversation; what an agent noted in its rounds is of everybody."""

    def __init__(self, store: Store, machine_id: str):
        self.store, self.machine_id = store, machine_id

    @staticmethod
    def _now(giorni: float = 0) -> str:
        return (datetime.now() + timedelta(days=giorni)).isoformat(timespec="seconds")

    def write(self, agent: str, question: str, answer: str, source: str = "", url: str = "", origin: str = "search", person: str = "") -> int:
        """Writes a note, or a doubt when there is no answer yet; the same question is written once."""
        question, answer = " ".join(question.split())[:300], answer.strip()[:1500]
        stato = "known" if answer else "open"
        with self.store._db() as db:
            vecchia = db.execute("SELECT id, state FROM agent_notes WHERE machine_id = ? AND agent = ? AND person = ? AND question = ? COLLATE NOCASE", (self.machine_id, agent, person, question)).fetchone()
            if vecchia:
                if answer:
                    db.execute("UPDATE agent_notes SET answer = ?, source = ?, url = ?, state = ?, origin = ?, created = ?, expires = ? WHERE id = ?",
                               (answer, source[:200], url[:400], stato, origin, self._now(), self._now(KEEP_DAYS), vecchia["id"]))
                return int(vecchia["id"])
            ident = int(db.execute("INSERT INTO agent_notes (machine_id, agent, person, question, answer, source, url, state, origin, created, expires) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                   (self.machine_id, agent, person, question, answer, source[:200], url[:400], stato, origin, self._now(), self._now(KEEP_DAYS))).lastrowid or 0)
            db.execute("DELETE FROM agent_notes WHERE machine_id = ? AND (expires < ? OR (agent = ? AND person = ? AND id NOT IN (SELECT id FROM agent_notes WHERE machine_id = ? AND agent = ? AND person = ? ORDER BY id DESC LIMIT ?)))",
                       (self.machine_id, self._now(), agent, person, self.machine_id, agent, person, MAX_NOTES))
            return ident

    def items(self, state: str = "", person: Optional[str] = None) -> List[dict]:
        """`person`: only what they may read, theirs and of everybody."""
        with self.store._db() as db:
            righe = db.execute(f"SELECT {FIELDS} FROM agent_notes WHERE machine_id = ? AND expires >= ? ORDER BY id DESC", (self.machine_id, self._now())).fetchall()
        return [dict(r) for r in righe if (not state or r["state"] == state) and (person is None or r["person"] in ("", person))]

    def remove(self, ident: int) -> bool:
        with self.store._db() as db:
            return db.execute("DELETE FROM agent_notes WHERE machine_id = ? AND id = ?", (self.machine_id, ident)).rowcount == 1

    def about(self, agent: str, testo: str, person: str, limit: int = 3, least: float = 0.6) -> List[dict]:
        """The notes that answer a question of a person: those of the agent first, then those of its colleagues."""
        parole, codici = set(words.tokens(testo)), {c.lower() for c in words.codes(testo)}
        if not parole:
            return []
        voti = []
        for n in self.items("known", person):
            sue = set(words.tokens(n["question"]))
            if codici and not codici & {c.lower() for c in words.codes(n["question"] + " " + n["answer"])}:
                continue  # another error is another problem
            comuni = len(parole & sue) / (max(1, min(len(parole), len(sue) or 1)) if codici else len(parole | sue) or 1)
            if comuni >= (least if codici else least * 0.75):
                voti.append((comuni + (0.5 if n["agent"] == agent else 0), n))
        return [n for _, n in sorted(voti, key=lambda v: -v[0])[:limit]]

    def used(self, ids: Sequence[int]) -> None:
        with self.store._db() as db:
            db.executemany("UPDATE agent_notes SET used = used + 1 WHERE id = ?", [(i,) for i in ids])

    def tried(self, ident: int) -> None:
        """A doubt that nobody answers is given up after some days."""
        with self.store._db() as db:
            db.execute("UPDATE agent_notes SET tries = tries + 1 WHERE id = ?", (ident,))
            db.execute("DELETE FROM agent_notes WHERE id = ? AND state = 'open' AND tries >= ?", (ident, TRIES))


def learn(data_dir: Path, notes: Notes, agent: str, question: str, lang: str, english: str = "", origin: str = "search", person: str = "") -> List[dict]:
    """Looks up a question and writes down what was found. When it cannot search, the doubt stays open and the reason goes up."""
    try:
        trovati = search(data_dir, question, lang, english)
    except ResearchError:
        if allowed(data_dir):
            notes.write(agent, scrub(question), "", origin=origin, person=person)
        raise
    if trovati:
        notes.write(agent, scrub(question), trovati[0]["text"], f"{trovati[0]['source']}: {trovati[0]['title']}", trovati[0]["url"], origin, person)
    return trovati


def retry(data_dir: Path, notes: Notes, lang: str, again: bool = True, limit: int = 5) -> int:
    """The doubts still open: all of them once a day, otherwise those never looked up. Returns how many have an answer now."""
    chiariti = 0
    for n in [n for n in notes.items("open") if again or not n["tries"]][:limit]:
        try:
            chiariti += bool(learn(data_dir, notes, n["agent"], n["question"], lang, origin=n["origin"], person=n["person"]))
        except ResearchError:
            if observe.READINGS["offline"]() or not allowed(data_dir):
                break  # it is not the question that has no answer
        notes.tried(n["id"])
    return chiariti
