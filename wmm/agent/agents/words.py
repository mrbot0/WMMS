"""What a person means, without a model (2.28): which agent knows about it, which checks and fixes the words point to, and
whether it is a question, a task for later or something to remember. In Italian and English, forgiving accents and endings."""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Tuple

from .. import actions, symptoms
from . import playbook
from .roster import ROSTER, TEAM

WEB = Path(__file__).resolve().parents[2] / "web" / "js"
LINE = re.compile(r'^("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*"),?$', re.M)
DRIVE = re.compile(r"\b(?:hard|solid.state|flash) drives?\b", re.I)
# "How much space is left?" wants a figure, now; "what can I turn off?" wants an opinion too.
FIGURE = re.compile(r"(?i)^\W*(?:quant[oaie]|quale|quali|chi|che versione|how (?:much|many|big|fast|old|hot)|which|who|what(?:'s| is| are)?)\b(?!.*\b(?:posso|puoi|devo|conviene|serv\w+|migliorare|can|should|useless|inutil\w+)\b)")
SYSTEM_FILES = re.compile(r"\bfiles? di sistema\b|\bsystem files?\b", re.I)  # together they say something, one by one nothing
CODE = re.compile(r"(?i)\b(?:0x[0-9a-f]{4,8}|kb\d{6,8}|(?:event|evento)(?: id)? \d{2,5}|[A-Z]+(?:_[A-Z]+){2,})\b")
# Words that every sentence about a PC has: they say nothing about who should answer.
EMPTY = frozenset(symptoms._tokens("""windows pc computer file files sistema system cosa come perche quando quale quali quanto quanta quanti quante rimasto rimane resta chi puoi puo potresti vorrei voglio devo fare fai fammi fatto dimmi mostrami vedere vedi
    controlla controllare controllo verifica verificare guarda guardare aiuto aiutami problema problemi funziona funzionano sempre ancora adesso ora oggi ieri dopo prima tutto tutti tutte ogni questo questa quello
    c'e ci sono sta stanno ha hanno essere stato va vanno bene male anche solo sul sulla nel nella dal dalla mai qualche qualcosa uso usa
    what how why when which who much many left can could would want need make do does did show see check verify look help problem problems work working always now today after before all every this that there are be been was has have some
    something please me you your from at by get got still""")) | {"i'm", "non"}
DO = re.compile(r"(?i)\b(?:pulisci|svuota|elimina|cancella|togli|rimuovi|libera|ripara|aggiusta|sistema(?:mi|lo|la)|risolvi|correggi|ripristina|riavvia|attiva|accendi|abilita|disattiva|spegni|disabilita|imposta|ottimizza|"
                r"velocizza|aggiorna|installa|crea|fai (?:una?|il|la|lo)|esegui|lancia|avvia|clean|empty|delete|remove|free|repair|fix|restore|restart|turn (?:on|off)|enable|disable|set|optimi[sz]e|speed up|update|create|run|reset|resetta|azzera)\b")
NOT = re.compile(r"(?i)\b(?:non|not|cannot|\w+n['’]t)\b")
REMEMBER = re.compile(r"(?i)^\s*(?:ricorda(?:ti)?|segna(?:ti)?|annota(?:ti)?|tieni a mente|prendi nota|remember|note|keep in mind)\b[\s,:]*(?:che|di|that|down)?[\s,:]*(?P<cosa>.{4,})$", re.S)
HELP = re.compile(r"(?i)\b(?:cosa sai fare|che (?:cosa )?(?:sai|puoi) fare|chi sei|come (?:mi )?puoi aiutar\w+|di cosa ti occupi|what can you do|who are you|how can you help|what do you (?:do|know))\b|^\s*(?:aiuto|help|\?)\s*[?!.]*\s*$")
HELLO = re.compile(r"(?i)^\s*(?:ciao|salve|buongiorno|buonasera|ehi|hey|hello|hi|grazie(?: mille)?|thanks|thank you|ok(?:ay)?|perfetto|perfect)[\s\w]{0,12}[!.]*\s*$")
STATUS = re.compile(r"(?i)\b(?:come (?:sta|stanno|va|vanno|siamo messi)|tutto (?:bene|a posto|ok)|stato|situazione|riassunto|how (?:is|are)|status|everything (?:ok|fine|all right)|summary|"
                    r"(?:guarda|controlla|verifica|check|look at) (?:tutto|il tuo|la tua|everything|your))\b")
IN = re.compile(r"(?i)\b(?:tra|fra|in) (?P<n>\d{1,3}|un'?|una|an?|one) ?(?P<cosa>or[ae]|giorn[oi]|settiman[ae]|mes[ei]|hours?|days?|weeks?|months?)\b")
EVERY = ((re.compile(r"(?i)\b(?:ogni giorno|tutti i giorni|ogni (?:mattina|sera|notte)|quotidianamente|every ?day|daily|each day|every (?:morning|evening|night))\b"), "day"),
         (re.compile(r"(?i)\b(?:ogni settimana|settimanalmente|una volta (?:a|alla) settimana|ogni (?:luned|marted|mercoled|gioved|venerd|sabato|domenica)\w*[ìi']?|every week|weekly|once a week|every (?:mon|tues|wednes|thurs|fri|satur|sun)day)"), "week"),
         (re.compile(r"(?i)\b(?:ogni mese|mensilmente|una volta al mese|every month|monthly|once a month)\b"), "month"),
         (re.compile(r"(?i)\b(?:domani|tomorrow)\b"), "once"))
HOURS = {"or": 1, "ho": 1, "gi": 24, "da": 24, "se": 168, "we": 168, "me": 720, "mo": 720}


# How people ask for a check, when it is not how the check is called.
ALSO = {
    "storage.volume_report": "spazio libero disponibile disco pieno free space available disk full", "storage.top_folders": "occupa occupato riempie pesano filling",
    "storage.disk_health": "disco ssd salute rotto rompendo guasto hard drive health failing dying broken", "storage.shadow_report": "backup copia copie ultimo saved copy last",
    "integrity.sfc_verify": "file sistema danneggiati corrotti system files damaged corrupt", "security.activation": "licenza attivato attivazione license activated genuine",
    "integrity.unexpected_shutdowns": "riavviato spento da solo restarted shut down by itself", "integrity.app_crashes_report": "programma chiude blocca crash program closes crashes",
    "performance.top_processes": "consumando rallenta pesante lento slows heavy slow", "performance.memory_report": "memoria ram usando piena memory full",
    "performance.thermal_report": "temperatura caldo scalda ventola temperature hot fan", "performance.battery_report": "batteria dura autonomia usurata battery lasts worn",
    "performance.gpu_report": "scheda video grafica graphics card", "network.speed_test": "velocità connessione internet veloce lento megabit speed connection slow fast",
    "network.ipconfig_report": "dns indirizzo ip gateway address", "network.connectivity_report": "siti pagine aprono collegato sites pages open connected online",
    "network.arp_report": "collegato dispositivi rete casa connected devices home network", "network.wifi_report": "wifi wi fi segnale forte signal strong",
    "startup.run_keys_report": "programmi partono partenza avvio programs start boot", "startup.boot_time_report": "avviarsi avvio accendersi tempo secondi boot time long takes",
    "startup.installed_apps_report": "programmi installati installato programs installed", "updates.winget_list": "programmi aggiornare apps updates outdated",
    "security.suspicious_programs": "programmi pericolosi sconosciuti strani virus dangerous unknown strange programs", "security.defender_status": "antivirus acceso ultima scansione last scan",
    "security.firewall_profiles": "firewall acceso", "security.bitlocker_status": "disco cifrato crittografato encrypted encryption", "security.local_admins_report": "amministratore amministratori administrator admins",
    "security.rdp_report": "desktop remoto aperto remote desktop open", "network.open_ports": "porte aperte open ports", "updates.history_report": "ultimo aggiornamento installato last update installed",
    "updates.windows_version_report": "versione version", "updates.failures_report": "fallito falliti errore failed error", "updates.problem_devices": "stampante audio webcam dispositivo funziona vede printer sound device",
}


class Later(NamedTuple):
    every: str   # once, day, week, month
    hours: int   # until the first time
    what: str    # the request without the words about when


def _stem(t: str) -> str:
    return t[:5] if len(t) > 5 else t


def tokens(testo: str) -> List[str]:
    """The words that mean something, cut to their stem. A hard drive is a disk, and not something with a driver."""
    return [_stem(t) for t in symptoms._tokens(SYSTEM_FILES.sub("sfc", DRIVE.sub("disk", testo))) if t not in EMPTY and (len(t) > 1)]


def codes(testo: str) -> List[str]:
    """Error codes, updates and names of Windows errors: what is worth looking up as it is written."""
    return list(dict.fromkeys(m.group(0) for m in CODE.finditer(testo)))


@lru_cache(maxsize=1)
def italian() -> Dict[str, str]:
    """The Italian of the tools, from the same file the console uses."""
    try:
        return {json.loads(a): json.loads(b) for a, b in LINE.findall((WEB / "i18n_tools.js").read_text(encoding="utf-8").replace("\r\n", "\n"))}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _index() -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    """{action: {stem: weight}} and how rare each stem is."""
    it, peso = italian(), {}
    for a in actions.CATALOG.values():
        if a.id.startswith("custom."):
            continue
        voci: Dict[str, float] = {}
        for testo, p in ((a.description, 0.5), (it.get(a.description, ""), 0.5), (a.title, 1.0), (it.get(a.title, ""), 1.0)):
            voci.update({t: max(p, voci.get(t, 0)) for t in tokens(testo)})
        voci.update({t: 1.2 for t in tokens(ALSO.get(a.id, ""))})
        peso[a.id] = voci
    quante: Dict[str, int] = {}
    for voci in peso.values():
        for t in voci:
            quante[t] = quante.get(t, 0) + 1
    return peso, {t: math.log(1 + len(peso) / n) for t, n in quante.items()}


def matching(testo: str, ids: Optional[FrozenSet[str]] = None, limit: int = 5) -> List[Tuple[str, float]]:
    """The checks and the fixes the words point to, best first, with a mark from 0 to 1 (how much of the sentence they cover)."""
    parole = list(dict.fromkeys(tokens(testo)))
    if not parole:
        return []
    peso, raro = _index()
    totale = sum(raro.get(t, 3.0) for t in parole)
    voti = []
    for ident, voci in peso.items():
        if ids is not None and ident not in ids:
            continue
        presi = sum(voci[t] * raro[t] for t in parole if t in voci)
        if presi:
            titolo = [t for t, p in voci.items() if p == 1.0]
            coperto = sum(raro[t] for t in titolo if t in parole) / (sum(raro[t] for t in titolo) or 1)
            voti.append((ident, round(0.75 * presi / totale + 0.25 * coperto, 3)))
    return sorted((v for v in voti if v[1] >= 0.25), key=lambda v: (-v[1], v[0]))[:limit]


def order(testo: str) -> bool:
    """Something to do ("empty the bin"), and not something that does not work ("an update does not install")."""
    return bool(DO.search(testo)) and not NOT.search(testo) and not codes(testo)


def overall(testo: str) -> bool:
    """How everything is, and nothing in particular: "how is the PC?"."""
    return bool(STATUS.search(testo)) and not named(testo) and not tokens(STATUS.sub(" ", testo))


def symptom(testo: str) -> Optional[symptoms.Symptom]:
    trovati = symptoms.match(testo, 1)
    return trovati[0][0] if trovati and trovati[0][1] >= 3 else None


@lru_cache(maxsize=1)
def _known() -> Dict[str, FrozenSet[str]]:
    return {m.id: frozenset(tokens(m.words)) | frozenset(_stem(t) for t in m.vocabulary if len(t) > 1) for m in ROSTER}


def named(testo: str) -> str:
    """The agent called by name: "Vesta, how much space is left?"."""
    detto = f" {symptoms.normalize(testo)} "
    return next((m.id for m in ROSTER if f" {symptoms.normalize(m.name)} " in detto), "")


def route(testo: str) -> List[Tuple[str, float]]:
    """Who can answer, best first; empty when nothing in the words says it."""
    chiamato = named(testo)
    if chiamato:
        return [(chiamato, 99.0)]
    voti = {a: 0.0 for a in TEAM}
    parole = set(tokens(testo))
    for a, sue in _known().items():
        voti[a] += sum(2.0 / (1 + 0.5 * (sum(t in altre for altre in _known().values()) - 1)) for t in parole if t in sue)
    s = symptom(testo)
    if s is not None:
        passi = [playbook.owner(x) for x in s.steps]
        for n, a in enumerate(passi):
            if a:
                voti[a] += 2.5 / len(passi) + (0.5 if n == 0 else 0)
    trovate: Dict[str, float] = {}
    for ident, voto in matching(testo, limit=6):  # of each agent the best one: many tools with the same word are not a better answer
        trovate.setdefault(playbook.owner(ident), voto)
    for a, voto in trovate.items():
        if a:
            voti[a] += (3 if voto >= 0.8 else 1.5) * voto  # a check that answers nearly the whole question says who knows, more than a single word does
    return sorted(((a, round(v, 2)) for a, v in voti.items() if v >= 1), key=lambda x: -x[1])[:3]


def later(testo: str) -> Optional[Later]:
    """"Check the disk every week", "tomorrow clean the caches": what, and when."""
    for modello, ogni in EVERY:
        m = modello.search(testo)
        if m:
            return _later(ogni, 24, testo, m)
    m = IN.search(testo)
    if m:
        numero = int(m.group("n")) if m.group("n").isdigit() else 1
        return _later("once", min(8760, max(1, numero * HOURS[m.group("cosa")[:2].lower()])), testo, m)
    return None


def _later(ogni: str, ore: int, testo: str, m: "re.Match[str]") -> Optional[Later]:
    cosa = re.sub(r"\s{2,}", " ", (testo[:m.start()] + " " + testo[m.end():])).strip(" ,.;:!")
    return Later(ogni, ore, cosa) if len(cosa) >= 4 else None
