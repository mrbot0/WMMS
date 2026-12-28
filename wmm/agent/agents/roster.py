"""The team (2.28): twenty agents, each with a name, a scope and the areas of the PC it reads. Every fix and every report of
the catalog belongs to exactly one of them (its playbook in wmm/data/playbooks/<id>.json); `words` are the words of a
person, in Italian and English, that lead to this agent."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, Tuple


@dataclass(frozen=True)
class Member:
    id: str
    name: str                # the same in every language
    scope: str
    areas: Tuple[str, ...]   # the scans it reads
    icon: str                # of UI.icon
    mission: str
    words: str

    @property
    def vocabulary(self) -> FrozenSet[str]:
        return frozenset(self.words.split())


ROSTER: Tuple[Member, ...] = (
    Member("space", "Vesta", "Space on the disk", ("storage", "cleanup", "performance"), "storage",
           "Keeps C: from filling up: files that Windows no longer needs, restore points, the old Windows, hibernation.",
           "spazio disco pieno c: gigabyte liberare occupa ibernazione windows.old grande cartelle space full disk free gigabytes hibernation folders large"),
    Member("cleanup", "Lindo", "Cleaning", ("cleanup", "storage"), "cleanup",
           "Throws away temporary files and caches: browsers, chats, games, previews, old reports.",
           "pulizia pulire temporanei cache cestino spazzatura browser anteprime miniature clean temporary junk recycle bin thumbnails"),
    Member("disks", "Argo", "Health of the disks", ("storage", "integrity"), "disk",
           "Watches the disks: health, errors, TRIM and optimization, so that a failure does not come as a surprise.",
           "ssd disco dischi hdd smart trim chkdsk deframmentare settori rumore errori salute health defrag sectors noise partition partizione"),
    Member("backup", "Noè", "Copies and way back", ("security", "integrity"), "archive",
           "Makes sure there is always a way back: restore points, copies of your files, the recovery environment.",
           "backup copia copie ripristino punto recuperare salvare restore point recovery copy save"),
    Member("repair", "Vulcano", "Repair of Windows", ("integrity",), "wrench",
           "Repairs Windows: system files, its image, the Installer, the Store, certificates and clock.",
           "riparare riparazione sfc dism file di sistema danneggiati wmi store installer orologio ora certificati corrotto repair system files damaged corrupt clock"),
    Member("crashes", "Sherlock", "Crashes and errors", ("integrity",), "search",
           "Looks for the cause of blue screens, sudden restarts and programs that close by themselves.",
           "schermata blu bsod blocco blocca crash riavvio improvviso errori eventi si chiude congela blue screen restart freeze freezes errors event log"),
    Member("services", "Atlante", "Services", ("services",), "services",
           "Knows every service of Windows: which are useless here, which stopped, which must not be touched.",
           "servizio servizi service services indicizzazione ricerca superfetch sysmain indexing search xbox"),
    Member("speed", "Fulmine", "Speed", ("performance", "storage"), "gauge",
           "Makes the PC ready to answer: memory, programs that weigh, effects, page file.",
           "lento lentezza veloce velocità memoria ram processi cpu processore rallenta animazioni usando consuma slow fast speed memory processes sluggish effects"),
    Member("power", "Volta", "Energy and battery", ("performance",), "bolt",
           "Looks after power plans, battery, sleep and heat.",
           "batteria energia sospensione alimentazione scalda caldo ventola ventole temperatura consumo sveglia risveglia battery power sleep heat hot fan temperature wake"),
    Member("games", "Ludo", "Games and graphics", ("performance",), "gamepad",
           "Prepares the PC for games: Game Mode, graphics card, screen, mouse.",
           "gioco giochi giocare fps scatta scattano grafica gpu scheda video schermo sfarfalla monitor mouse game games stutter graphics flicker latency nvidia amd"),
    Member("internet", "Marconi", "Internet", ("network",), "globe",
           "Brings the internet back and keeps it fast: connection, DNS, proxy, speed.",
           "internet connessione dns sito siti proxy ping download navigazione rete non funziona offline connection website sites browsing slow internet"),
    Member("lan", "Radar", "Wi‑Fi and home network", ("network",), "wifi",
           "Looks after the Wi‑Fi, the cards, the other PCs and devices of the house, the shared folders.",
           "wifi wi-fi wireless router rete locale lan dispositivi condivisa condivise nas segnale ethernet cavo intruso shared folder devices signal cable intruder"),
    Member("startup", "Alba", "Start of Windows", ("startup", "performance"), "sunrise",
           "Shortens the time between the power button and the desktop.",
           "avvio accensione accendere partono parte automatico boot startup start sign-in accesso lento minuti onedrive"),
    Member("desktop", "Iris", "Desktop and Start", ("performance", "startup"), "monitor",
           "Puts right what you see and touch: Start, taskbar, folders, icons, notifications, menus.",
           "start menu barra applicazioni taskbar explorer esplora cartelle icone notifiche widget copilot tasto destro scrivere digitare desktop icons folders notifications typing context"),
    Member("apps", "Ada", "Programs", ("updates", "startup"), "apps",
           "Keeps programs, Office and Store apps up to date and working.",
           "programma programmi app applicazioni office word excel outlook teams winget store aggiornare versione disinstallare software programs uninstall version"),
    Member("antivirus", "Scudo", "Antivirus", ("security",), "shield",
           "Keeps viruses out: Microsoft Defender, scans, unknown programs, ransomware.",
           "virus antivirus defender malware scansione minaccia ransomware sospetto infetto smartscreen firme threat infected scan suspicious"),
    Member("access", "Cerbero", "Doors of the PC", ("security",), "security",
           "Guards the doors: firewall, Remote Desktop, shares, accounts and passwords.",
           "firewall desktop remoto rdp password account amministratore utenti accesso porta porte condivisioni bitlocker uac remote desktop administrators users ports smb hacker"),
    Member("privacy", "Ombra", "Privacy", ("security",), "eye",
           "Decides with you what the PC tells others: diagnostic data, advertising, histories, suggestions.",
           "privacy telemetria dati microsoft pubblicità traccia tracciamento cronologia recenti appunti clipboard bing suggerimenti telemetry advertising tracking history tips"),
    Member("updates", "Cronos", "Updates of Windows", ("updates", "integrity"), "updates",
           "Keeps Windows up to date without surprises: pending updates, pauses, downloads that get stuck.",
           "windows update aggiornamento aggiornamenti kb patch riavvio pausa bloccato installa installano versione supporto updates restart stuck install pause support"),
    Member("devices", "Dedalo", "Drivers and devices", ("updates", "services"), "cpu",
           "Makes what is connected work: drivers, printers, sound, Bluetooth, camera, USB.",
           "driver dispositivo stampante stampa audio suono bluetooth cuffie webcam fotocamera telecamera usb microfono impronta printer print sound headphones camera microphone fingerprint device bios"),
)
TEAM: Dict[str, Member] = {m.id: m for m in ROSTER}
# 2.27 had three agents, one for each area: what a person allowed them is allowed to those who took over.
HEIRS: Dict[str, Tuple[str, ...]] = {"storage": ("space", "cleanup", "disks"), "network": ("internet", "lan"), "security": ("backup", "antivirus", "access", "privacy")}
