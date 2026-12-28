/* Italian interface. The console is written in English; this layer translates what is on screen (text, title,
   placeholder, aria-label) from a dictionary of exact phrases plus a few rules for dynamic text ("5 days ago",
   "Programs (90)"). Data never changes: paths, commands, logs, program names and anything in .cell-mono stay as they are.
   The language is the one chosen at the first start (Settings › App), which the agent writes in the page; Settings ›
   Appearance › Language picks another one for this browser. Nothing chosen: the language of the browser. */
(function () {
  "use strict";
  var pref = null;
  try { pref = JSON.parse(localStorage.getItem("wmm.lang") || "null"); } catch (e) { pref = null; }
  var pc = document.documentElement.getAttribute("data-lang");
  var lang = pref === "en" || pref === "it" ? pref : pc === "en" || pc === "it" ? pc : /^it\b/i.test(navigator.language || "") ? "it" : "en";

  var IT = {
    // ---------- menu, categories, pages ----------
    "Overview": "Panoramica", "Optimize": "Ottimizza", "Health": "Salute", "System": "Sistema", "Operations": "Operazioni",
    "Help & settings": "Aiuto e impostazioni", "Dashboard": "Dashboard", "Recommendations": "Consigli", "Performance": "Prestazioni",
    "Cleanup": "Pulizia", "Storage": "Archiviazione", "Startup & Apps": "Avvio e app", "Applications": "Applicazioni", "Services": "Servizi",
    "System Integrity": "Integrità del sistema", "Security": "Sicurezza", "Updates & Drivers": "Aggiornamenti e driver", "Network": "Rete",
    "Hardware": "Hardware", "Event Viewer": "Visualizzatore eventi", "Task Manager": "Gestione attività", "Registry": "Registro",
    "Toolbox": "Strumenti", "Activity": "Attività", "Playbooks": "Sequenze", "Schedules": "Pianificazioni", "Scripts": "Script",
    "History": "Cronologia", "Reports": "Report", "Support": "Supporto", "Settings": "Impostazioni",
    "The state of this PC at a glance and the improvements worth doing first.": "Lo stato di questo PC a colpo d'occhio e i miglioramenti da fare per primi.",
    "Make the PC faster and free space: performance, cleanup, disks, startup and services.": "Rendi il PC più veloce e libera spazio: prestazioni, pulizia, dischi, avvio e servizi.",
    "Keep Windows sound and safe: system files, security, updates, drivers and network.": "Mantieni Windows integro e sicuro: file di sistema, sicurezza, aggiornamenti, driver e rete.",
    "Look inside the PC: hardware and temperatures, event logs, running processes and services, and the registry.": "Guarda dentro il PC: hardware e temperature, registri eventi, processi e servizi in esecuzione, registro.",
    "Run, combine, schedule and document the maintenance work.": "Esegui, combina, pianifica e documenta la manutenzione.",
    "User guide, troubleshooting, appearance, installation and start-up options.": "Guida, risoluzione dei problemi, aspetto, installazione e opzioni di avvio.",
    "Overall health, live system, key figures and this visit.": "Salute generale, sistema in tempo reale, numeri chiave e questa visita.",
    "Every improvement found by the scans, sorted by impact, with one-click fixes.": "Ogni miglioramento trovato dalle scansioni, ordinato per impatto, con correzioni in un clic.",
    "Memory, CPU, power plans, visual effects and 80+ speed tools.": "Memoria, CPU, piani di risparmio energia, effetti visivi e oltre 80 strumenti di velocità.",
    "Temporary files, caches, crash dumps and obsolete Windows components.": "File temporanei, cache, dump degli arresti e componenti di Windows obsoleti.",
    "Where the space goes, disk health, SMART and 30+ disk tools.": "Dove va lo spazio, salute dei dischi, SMART e oltre 30 strumenti per i dischi.",
    "Programs that start with Windows and the installed applications.": "Programmi che partono con Windows e applicazioni installate.",
    "Unsafe and unused programs, uninstall, Store apps, app updates and browser caches.": "Programmi insicuri e inutilizzati, disinstallazione, app dello Store, aggiornamenti e cache dei browser.",
    "Unnecessary services, with a backup of every change.": "Servizi non necessari, con un backup di ogni modifica.",
    "DISM, SFC, disk checks, crashes, reliability and the event log.": "DISM, SFC, controllo dei dischi, arresti anomali, affidabilità e registro eventi.",
    "Defender, firewall, BitLocker, TPM, Secure Boot and hardening.": "Defender, firewall, BitLocker, TPM, Secure Boot e protezione avanzata.",
    "Pending updates, drivers, devices with problems and app updates.": "Aggiornamenti in sospeso, driver, dispositivi con problemi e aggiornamenti delle app.",
    "Adapters, latency, DNS, Wi-Fi and network repairs.": "Schede di rete, latenza, DNS, Wi-Fi e riparazioni di rete.",
    "Every component with its hardware IDs, driver search, live temperatures and fans.": "Ogni componente con i suoi ID hardware, ricerca driver, temperature e ventole in tempo reale.",
    "Critical, hardware, application and service events, filterable and live.": "Eventi critici, hardware, delle applicazioni e dei servizi, filtrabili e in tempo reale.",
    "Every process and service with live usage; end, prioritize or start them.": "Ogni processo e servizio con l'uso in tempo reale: terminali, cambia priorità o avviali.",
    "Browse, search and edit the registry, with a backup before every change.": "Sfoglia, cerca e modifica il registro, con un backup prima di ogni modifica.",
    "Every tool by area: fixes and read-only reports.": "Ogni strumento per area: correzioni e report di sola lettura.",
    "Runs and scans in progress, with their live log.": "Esecuzioni e scansioni in corso, con il loro registro in tempo reale.",
    "Ready-made sequences: quick tune-up, full maintenance, repair, hardening.": "Sequenze pronte: messa a punto rapida, manutenzione completa, riparazione, protezione.",
    "Maintenance that runs on its own through Windows Task Scheduler.": "Manutenzione che parte da sola tramite l'Utilità di pianificazione di Windows.",
    "Your .bat scripts run now or at a set time, ready-made scripts and the shutdown timer.": "I tuoi script .bat, subito o a un'ora stabilita, script pronti e timer di spegnimento.",
    "Every run with its result, freed space and log.": "Ogni esecuzione con risultato, spazio liberato e registro.",
    "Branded reports for the customer, as PDF, HTML, CSV or JSON.": "Report personalizzati per il cliente, in PDF, HTML, CSV o JSON.",
    "User guide, FAQ, troubleshooting and diagnostics for support.": "Guida, domande frequenti, risoluzione dei problemi e diagnostica per l'assistenza.",
    "Report branding, appearance, guides, start-up and installation.": "Intestazione dei report, aspetto, guide, avvio e installazione.",

    // ---------- top bar, status bar, common buttons ----------
    "Scan all": "Scansiona tutto", "Scan all areas": "Scansiona tutte le aree", "Search or run a command": "Cerca o esegui un comando",
    "Agent connected": "Agente connesso", "Agent not reachable": "Agente non raggiungibile", "Preview mode": "Modalità anteprima", "Administrator": "Amministratore",
    "Read-only": "Sola lettura", "Auto-refresh": "Aggiornamento automatico", "commands": "comandi", "shortcuts": "scorciatoie",
    "Cancel": "Annulla", "Close": "Chiudi", "Save": "Salva", "Copy": "Copia", "Edit": "Modifica", "Delete": "Elimina", "Rename": "Rinomina", "Create": "Crea",
    "Run": "Esegui", "Run now": "Esegui ora", "Run selected": "Esegui selezionati", "Apply selected": "Applica selezionati", "Refresh": "Aggiorna", "Back": "Indietro",
    "Next": "Avanti", "Previous": "Precedente", "Show": "Mostra", "Hide": "Nascondi", "Search": "Cerca", "Search…": "Cerca…", "Reset": "Ripristina", "Clear": "Svuota",
    "Export": "Esporta", "Import": "Importa", "Restore": "Ripristina", "Restart": "Riavvia", "Shut down": "Spegni", "Start": "Avvia", "Stop": "Ferma", "Check": "Controlla",
    "Measure": "Misura", "Confirm": "Conferma", "Got it": "Ho capito", "Not now": "Non ora", "Full guide": "Guida completa", "Read again": "Rileggi", "Test": "Prova",
    "Schedule": "Pianifica", "Update": "Aggiorna", "Uninstall": "Disinstalla", "Uninstall…": "Disinstalla…", "Remove": "Rimuovi", "Remove entry": "Rimuovi voce",
    "Remove selected": "Rimuovi selezionati", "Keep everything": "Tieni tutto", "Open location": "Apri percorso", "Copy path": "Copia percorso",
    "Request access": "Richiedi accesso", "Restart as administrator": "Riavvia come amministratore", "Retry": "Riprova", "Updating…": "Aggiornamento…",
    "Updated": "Aggiornato", "Simulated": "Simulato", "Scan again": "Scansiona di nuovo", "Update preview": "Aggiorna anteprima",
    "Download HTML": "Scarica HTML", "Print / Save as PDF": "Stampa / Salva come PDF", "Copy as text": "Copia come testo", "Email draft": "Bozza email",
    "Copy summary": "Copia riepilogo", "Copy for support": "Copia per l'assistenza", "Copy checklist": "Copia elenco", "Again": "Di nuovo", "Undo…": "Annulla…",
    "View": "Mostra", "Copy log": "Copia registro", "Loading…": "Caricamento…", "Previous / next tab of the page": "Scheda precedente / successiva della pagina",
    "Rows": "Righe", "Nothing to show.": "Niente da mostrare.", "No match.": "Nessun risultato.", "Select visible": "Seleziona visibili",
    "Save as playbook": "Salva come sequenza", "Reset filters": "Azzera filtri", "Safest first": "Più sicuri prima", "Favorites": "Preferiti",

    // ---------- statuses, risk, levels ----------
    "Success": "Riuscito", "Warning": "Avviso", "Warnings": "Avvisi", "Error": "Errore", "Errors": "Errori", "Skipped": "Saltato", "Preview": "Anteprima",
    "Running": "In esecuzione", "Stopped": "Fermo", "Paused": "In pausa", "Ready": "Pronto", "Disabled": "Disattivato", "Enabled": "Attivo", "On": "Attivo", "Off": "Spento",
    "Safe": "Sicuro", "Moderate": "Moderato", "High risk": "Rischio alto", "High": "Alto", "Medium": "Medio", "Low": "Basso", "High impact": "Impatto alto",
    "Medium impact": "Impatto medio", "Low impact": "Impatto basso", "Critical": "Critico", "Information": "Informazione", "Verbose": "Dettaglio", "Healthy": "Integro",
    "Needs attention": "Da controllare", "Needs maintenance": "Richiede manutenzione", "Unknown": "Sconosciuto", "None": "Nessuno", "Never": "Mai", "never": "mai",
    "Manual": "Manuale", "Automatic": "Automatico", "Scheduled": "Pianificato", "Passed": "Superato", "In progress": "In corso", "Completed today": "Completate oggi",
    "Failed today": "Non riuscite oggi", "Unsafe": "Insicuro", "Review": "Da rivedere", "To review": "Da rivedere", "In use": "In uso", "Not used": "Non usato",
    "Today": "Oggi", "Yesterday": "Ieri", "just now": "adesso", "Protected": "Protetto", "Not protected": "Non protetto", "Encrypted": "Cifrato",

    // ---------- table headers and filters ----------
    "Date": "Data", "Action": "Azione", "Origin": "Origine", "Result": "Risultato", "Note": "Nota", "Freed": "Liberato", "Log": "Registro",
    "Name": "Nome", "Program": "Programma", "Publisher": "Editore", "Version": "Versione", "Installed": "Installato", "Size": "Dimensione", "Last used": "Ultimo uso",
    "Location": "Posizione", "Command": "Comando", "State": "Stato", "Status": "Stato", "Author": "Autore", "Folder": "Cartella", "Task": "Attività", "Type": "Tipo",
    "Service": "Servizio", "Start type": "Tipo di avvio", "Description": "Descrizione", "Source": "Origine", "Level": "Livello", "Message": "Messaggio", "Time": "Ora",
    "When": "Quando", "Why": "Perché", "Risk": "Rischio", "Impact": "Impatto", "Reason": "Motivo", "Improvement": "Miglioramento", "Score": "Punteggio",
    "Before": "Prima", "After": "Dopo", "Change": "Variazione", "Average": "Media", "Value": "Valore", "Data": "Dati", "Key": "Chiave",
    "Downloaded": "Scaricato", "Available": "Disponibile", "Device": "Dispositivo", "Maker": "Produttore", "Manufacturer": "Produttore",
    "Process": "Processo", "Memory": "Memoria", "Processor": "Processore", "Disk": "Disco", "Disks": "Dischi", "Volume": "Volume", "Volumes": "Volumi", "Free": "Libero",
    "Used": "Usato", "Temperature": "Temperatura", "Uptime": "Tempo di attività", "Kind": "Tipo", "For": "Per", "Website": "Sito web", "Safety": "Sicurezza",
    "Next run": "Prossima esecuzione", "Last run": "Ultima esecuzione", "Created": "Creato", "Restore point": "Punto di ripristino",
    "Restore points": "Punti di ripristino", "All results": "Tutti i risultati", "All origins": "Tutte le origini", "All states": "Tutti gli stati",
    "All kinds": "Tutti i tipi", "Any use": "Qualsiasi uso", "All Store apps": "Tutte le app dello Store", "Preinstalled extras": "Extra preinstallati",
    "Others": "Altri", "All": "Tutti", "All types": "Tutti i tipi", "All levels": "Tutti i livelli", "All logs": "Tutti i registri", "All sources": "Tutte le origini",
    "All start types": "Tutti i tipi di avvio", "Any status": "Qualsiasi stato", "Any state": "Qualsiasi stato", "Any": "Qualsiasi",

    // ---------- KPIs and cards that appear on many pages ----------
    "Overall health": "Salute generale", "Recommended improvements": "Miglioramenti consigliati", "Optimization actions": "Azioni di ottimizzazione",
    "Score trend": "Andamento del punteggio", "Recent activity": "Attività recente", "Improvements": "Miglioramenti", "Tools": "Strumenti",
    "Last scan": "Ultima scansione", "Key figures": "Numeri chiave", "Live system": "Sistema in tempo reale", "This visit": "Questa visita",
    "Today on this PC": "Oggi su questo PC", "Visit checklist": "Elenco della visita", "Health by area": "Salute per area", "Scores by area": "Punteggi per area",
    "Areas at a glance": "Le aree a colpo d'occhio", "Top recommended improvements": "Principali miglioramenti consigliati", "Security posture": "Stato della sicurezza",
    "Stability · 30 days": "Stabilità · 30 giorni", "Unexpected shutdowns": "Arresti imprevisti", "Pending updates": "Aggiornamenti in sospeso",
    "Free on C:": "Libero su C:", "CPU in use": "CPU in uso", "Free memory": "Memoria libera", "Space freed": "Spazio liberato", "Freed in 30 days": "Liberato in 30 giorni",
    "Recoverable": "Recuperabile", "Recoverable space by category": "Spazio recuperabile per categoria", "Startup programs": "Programmi all'avvio",
    "Installed applications": "Applicazioni installate", "Third-party scheduled tasks": "Attività pianificate di terze parti", "Third-party tasks": "Attività di terze parti",
    "Publishers": "Editori", "Installs per year": "Installazioni per anno", "Largest applications": "Applicazioni più grandi", "Physical disks": "Dischi fisici",
    "Network adapters": "Schede di rete", "Network latency": "Latenza di rete", "Internet latency": "Latenza Internet", "Packet loss": "Pacchetti persi",
    "Devices with problems": "Dispositivi con problemi", "Third-party drivers": "Driver di terze parti", "Memory modules": "Moduli di memoria",
    "Temperatures and fans": "Temperature e ventole", "Hardware sensors": "Sensori hardware", "Running services": "Servizi in esecuzione",
    "Report options": "Opzioni del report", "Data export": "Esportazione dati", "Technician notes": "Note del tecnico", "Scheduled runs": "Esecuzioni pianificate",
    "New schedule": "Nuova pianificazione", "My scripts": "I miei script", "Ready-made scripts": "Script pronti", "New script": "Nuovo script",
    "Activity calendar": "Calendario attività", "Before / after": "Prima / dopo", "Most run actions": "Azioni più eseguite", "Success rate": "Percentuale di successo",
    "Runs per day": "Esecuzioni al giorno",

    // ---------- Applications page ----------
    "What is installed, what is unsafe and what you no longer use": "Cosa è installato, cosa è insicuro e cosa non usi più",
    "Check app updates": "Controlla aggiornamenti app", "Not used for months": "Non usati da mesi", "Browser caches": "Cache dei browser",
    "Programs": "Programmi", "Updates": "Aggiornamenti", "Store apps": "App dello Store", "Browsers & leftovers": "Browser e residui", "Suggestions": "Suggerimenti",
    "Kinds of program": "Tipi di programma", "Use": "Uso", "Largest programs": "Programmi più grandi", "Installed in the last 30 days": "Installati negli ultimi 30 giorni",
    "Installed programs": "Programmi installati", "New (30 days)": "Nuovi (30 giorni)", "Over 1 GB": "Oltre 1 GB", "Start with Windows": "Avvio con Windows",
    "Leftovers": "Residui", "End of support": "Fine supporto", "Versions with known holes": "Versioni con falle note",
    "Adware and unwanted programs": "Adware e programmi indesiderati", "Remote access": "Accesso remoto",
    "Optimizers and driver updaters": "Ottimizzatori e aggiornatori di driver", "Unknown publisher": "Editore sconosciuto",
    "Support ending soon": "Supporto in scadenza", "How the verdict works": "Come funziona il giudizio", "App updates (winget)": "Aggiornamenti app (winget)",
    "Help": "Aiuto", "Update all": "Aggiorna tutto", "Microsoft Store apps": "App del Microsoft Store", "Clear cache": "Svuota cache", "Clear all caches": "Svuota tutte le cache",
    "Setup files left in Downloads": "File di installazione rimasti in Download", "Update the rules": "Aggiorna le regole", "Preinstalled extra": "Extra preinstallato",
    "Application": "Applicazione", "Driver / system": "Driver / sistema", "Optimizer": "Ottimizzatore", "Unwanted": "Indesiderato",
    "No use recorded": "Nessun uso registrato", "Startup": "Avvio", "Open": "Aperto", "Registry key": "Chiave di registro", "This account only": "Solo questo account",
    "Every account": "Tutti gli account", "Open System Restore": "Apri Ripristino configurazione di sistema", "Go on without it": "Continua senza",
    "No restore point": "Nessun punto di ripristino", "Command (read from Windows):": "Comando (letto da Windows):",
    "Creating a restore point first: it can take a minute.": "Prima creo un punto di ripristino: può volerci un minuto.",
    "Page refreshed.": "Pagina aggiornata.", "Scan completed.": "Scansione completata.", "Nothing was changed.": "Non è stato modificato nulla.",
    "Folder opened in File Explorer.": "Cartella aperta in Esplora file.", "Page refreshed: you were away for a while.": "Pagina aggiornata: eri via da un po'.",

    // ---------- reports ----------
    "Technician": "Tecnico", "Notes for the customer": "Note per il cliente", "Changes since": "Modifiche dal", "Before / After": "Prima / Dopo",
    "Full Maintenance": "Manutenzione completa", "Executive Summary": "Riepilogo", "Result of the maintenance": "Risultato della manutenzione",
    "Health before": "Salute prima", "Health after": "Salute dopo", "Operations done": "Operazioni eseguite", "What was done": "Cosa è stato fatto",
    "Operations with errors": "Operazioni con errori", "Still recommended": "Ancora consigliato", "Executive summary": "Riepilogo", "Generated": "Generato",
    "Machine ID": "ID macchina", "80 or more is healthy.": "80 o più è un buon punteggio.", "No improvements needed.": "Nessun miglioramento necessario.",
    "No actions were run in this period.": "Nessuna azione eseguita in questo periodo.", "No change was made in this period.": "Nessuna modifica in questo periodo.",
    "Operating system": "Sistema operativo", "Motherboard / firmware": "Scheda madre / firmware", "Graphics": "Grafica",

    // ---------- settings and preferences ----------
    "Appearance": "Aspetto", "Behaviour": "Comportamento", "Notifications": "Notifiche", "Start-up": "Avvio", "Dashboard sections": "Sezioni della dashboard",
    "Report branding": "Intestazione dei report", "Language": "Lingua", "Light": "Chiaro", "Dark": "Scuro", "Like Windows": "Come Windows", "Compact": "Compatta",
    "Comfortable": "Comoda", "Quiet hours": "Ore di silenzio", "Maintenance": "Manutenzione", "Diagnostics": "Diagnostica",
    "Keyboard shortcuts": "Scorciatoie da tastiera", "Command palette": "Tavolozza comandi", "This help": "Questo aiuto", "Close dialogs": "Chiudi le finestre",

    // ---------- console functions ----------
    "Notes for this PC": "Note per questo PC", "On this page": "In questa pagina", "On this page: jump to a card": "In questa pagina: vai a una sezione",
    "Search the table of this page": "Cerca nella tabella della pagina", "Show page errors": "Mostra errori della pagina", "Page errors": "Errori della pagina",
    "Copy a link to this tab": "Copia un link a questa scheda", "Open the Toolbox": "Apri gli strumenti", "Open the user guide": "Apri la guida",
    "Show activity": "Mostra attività", "Export full report": "Esporta report completo", "Apply all safe actions": "Applica tutte le azioni sicure",
    "Run every diagnostic report": "Esegui tutti i report diagnostici", "What's new in this version": "Novità di questa versione",
    "Toggle light / dark theme": "Tema chiaro / scuro", "Collapse or expand all cards": "Comprimi o espandi tutte le sezioni", "Copy the machine ID": "Copia l'ID macchina",
    "Copy a link to this page": "Copia un link a questa pagina", "Copy this page as text": "Copia questa pagina come testo",
    "Focus mode (hide the menu)": "Modalità concentrazione (nascondi il menu)", "Stop Windows Maintenance Manager": "Arresta Windows Maintenance Manager",
    "Compact density": "Densità compatta", "Dashboard auto-refresh": "Aggiornamento automatico della dashboard", "Recent pages": "Pagine recenti",
    "Recent commands": "Comandi recenti", "Categories": "Categorie", "Pages": "Pagine", "Commands": "Comandi", "Preferences": "Preferenze",
    "Favorite actions": "Azioni preferite", "Windows settings": "Impostazioni di Windows", "Welcome": "Benvenuto", "Take the tour": "Fai il giro guidato",
    "Start the tour": "Inizia il giro", "Skip tour": "Salta il giro", "How this page works": "Come funziona questa pagina", "Guide for this page": "Guida di questa pagina",
    "Back to top": "Torna su", "Search pages, actions and commands…": "Cerca pagine, azioni e comandi…", "navigate": "sposta", "open": "apri", "close": "chiudi",
    "Search programs, publishers, versions…": "Cerca programmi, editori, versioni…", "Search Store apps…": "Cerca app dello Store…", "Search updates…": "Cerca aggiornamenti…",
    "Search startup programs…": "Cerca programmi all'avvio…",
    // ---------- network scanner ----------
    "Network scanner": "Scanner di rete", "Scan the network": "Scansiona la rete", "Devices": "Dispositivi", "New devices": "Nuovi dispositivi",
    "Devices on the network": "Dispositivi in rete", "Open web page": "Apri pagina web", "Not seen in the last scan": "Non visti nell'ultima scansione",
    "Router / gateway": "Router / gateway", "This PC": "Questo PC", "Printer": "Stampante", "Camera": "Telecamera", "TV / media": "TV / multimedia",
    "Smart home device": "Dispositivo domotico", "Windows PC": "PC Windows", "Phone or tablet": "Telefono o tablet", "Device with a web page": "Dispositivo con pagina web",
    "Every device on your network: name, maker, open ports, web page and new arrivals.": "Ogni dispositivo della tua rete: nome, produttore, porte aperte, pagina web e nuovi arrivi.",
    "New": "Nuovo", "Open ports": "Porte aperte", "First seen": "Visto la prima volta", "Response": "Risposta",
    "With a web page": "Con pagina web", "Services to check": "Servizi da controllare", "none": "nessuna", "IP address": "Indirizzo IP",
    "TV, phone or appliance": "TV, telefono o elettrodomestico", "Amazon device (Echo, Fire TV, Kindle)": "Dispositivo Amazon (Echo, Fire TV, Kindle)",
    "Mac / Apple device": "Mac / dispositivo Apple", "since the previous scan": "dalla scansione precedente",
    "router, printer, NAS settings": "impostazioni di router, stampanti, NAS", "Telnet, FTP, VNC, Remote Desktop": "Telnet, FTP, VNC, Desktop remoto",
    "Search IP, name, maker, type…": "Cerca IP, nome, produttore, tipo…", "New since the previous scan": "Nuovo dalla scansione precedente",
    "Switched off, out of range or gone": "Spenti, fuori portata o rimossi",
    // ---------- Wi-Fi and Bluetooth scanners ----------
    "Network devices": "Dispositivi in rete", "Wi-Fi": "Wi-Fi", "Bluetooth": "Bluetooth", "Scan Wi-Fi": "Scansiona Wi-Fi", "Scan Bluetooth": "Scansiona Bluetooth",
    "Wi-Fi networks nearby": "Reti Wi-Fi nei dintorni", "Networks": "Reti", "Your network": "La tua rete", "Open or weak": "Aperte o deboli",
    "Best channel": "Canale migliore", "Channels in use": "Canali in uso", "Signal": "Segnale", "Band": "Banda", "Channel": "Canale",
    "Stations": "Dispositivi connessi", "Connected": "Connesso", "Hidden network": "Rete nascosta", "Advice": "Consigli",
    "Bluetooth devices": "Dispositivi Bluetooth", "Paired": "Associato", "Nearby": "Nelle vicinanze", "Distance": "Distanza",
    "Address": "Indirizzo", "Unnamed device": "Dispositivo senza nome", "Game controller": "Controller di gioco", "Phone": "Telefono",
    "Headphones": "Cuffie", "Speaker": "Altoparlante", "Smart light": "Luce smart", "Watch or wearable": "Orologio o indossabile",
    "Keyboard": "Tastiera", "Mouse": "Mouse", "Tracker": "Localizzatore", "Bluetooth device": "Dispositivo Bluetooth",
    "Interface": "Interfaccia", "Looking for interfaces…": "Ricerca delle interfacce…",
    "No adapter found: the default one is used": "Nessun adattatore trovato: si usa quello predefinito",
    "Windows always searches with its active Bluetooth adapter.": "Windows cerca sempre con l'adattatore Bluetooth attivo.",
    "very close (< 1 m)": "vicinissimo (< 1 m)", "near (1–3 m)": "vicino (1–3 m)", "in the room or next door": "nella stanza o accanto", "far": "lontano",
    // ---------- PCs, alerts, updates ----------
    "PCs": "PC", "PCs of the network": "PC della rete", "Health of the PCs of the network, read-only": "Salute dei PC della rete, in sola lettura",
    "Add a PC": "Aggiungi un PC", "Need attention": "Da controllare", "Unsafe programs": "Programmi insicuri", "This PC shares": "Questo PC condivide",
    "Share this PC": "Condividi questo PC", "Stop sharing": "Interrompi condivisione", "Create the key": "Crea la chiave", "Create a new key": "Crea una nuova chiave",
    "Allow it in the firewall": "Consentilo nel firewall", "Reachable": "Raggiungibile", "Not reachable": "Non raggiungibile",
    "Sharing key": "Chiave di condivisione", "Copy and close": "Copia e chiudi", "Port": "Porta", "Add": "Aggiungi",
    "PC name or IP address": "Nome del PC o indirizzo IP", "Search PCs…": "Cerca PC…", "No PC yet.": "Ancora nessun PC.", "Remove this PC": "Rimuovi questo PC",
    "Email and Telegram alerts": "Avvisi via email e Telegram", "Bot token": "Token del bot", "Chat ID": "ID della chat", "SMTP server": "Server SMTP",
    "User": "Utente", "Password": "Password", "Sender (optional)": "Mittente (facoltativo)", "Send to": "Invia a", "Send a test": "Invia una prova",
    "Forget the saved secrets": "Dimentica i segreti salvati", "A scheduled run failed": "Un'esecuzione pianificata non è riuscita",
    "The system drive is almost full": "Il disco di sistema è quasi pieno", "New unsafe programs were found": "Sono stati trovati nuovi programmi insicuri",
    "Program updates": "Aggiornamenti del programma", "Check now": "Controlla ora", "Install the update": "Installa l'aggiornamento", "Install": "Installa",
    "Alert settings saved.": "Impostazioni degli avvisi salvate.", "Search applications or publishers…": "Cerca applicazioni o editori…", "Search tasks…": "Cerca attività…"
  };
  // 2.6: search by symptom, before/after check, precise undo, network watch, router ports, Bluetooth trackers, Wi-Fi history.
  var IT_26 = {
    "Search a tool or describe the problem, e.g. Internet is slow… (press / )": "Cerca uno strumento o descrivi il problema, es. Internet lento… (premi / )",
    "Suggested for this problem": "Consigliato per questo problema", "Read first": "Prima leggi", "Then try": "Poi prova",
    "Run the reports": "Esegui i report", "Select the fixes": "Seleziona i fix",
    "Pick them in the selection bar, then run the ones the reports point to": "Li trovi nella barra di selezione: esegui quelli indicati dai report",
    "Fixes selected: read the reports, then run the ones you need from the selection bar.": "Fix selezionati: leggi i report, poi esegui quelli che servono dalla barra di selezione.",
    "Fixed": "Risolto", "Already fine": "Già a posto", "Applied": "Applicato", "Already set": "Già impostato", "Changed": "Cambiato",
    "Nothing changed": "Non è cambiato nulla", "Not fixed": "Non risolto", "Worse than before": "Peggio di prima", "Not verified": "Non verificato",
    "Undo": "Annulla", "Undone": "Annullato", "Verified": "Verifica", "Restore point…": "Punto di ripristino…",
    "The registry values this fix changed are put back exactly as they were before it ran. Nothing else on the PC changes: later fixes, programs and files stay as they are.":
      "I valori di registro modificati da questo fix tornano esattamente com'erano prima. Nient'altro cambia sul PC: fix successivi, programmi e file restano come sono.",
    "A restore point brings back the whole PC instead; it is still available from History.": "Un punto di ripristino invece riporta indietro tutto il PC; resta disponibile dalla Cronologia.",
    "Preview mode: nothing was put back.": "Modalità anteprima: non è stato ripristinato nulla.",
    "Ports the router opened to the internet (UPnP)": "Porte aperte dal router verso Internet (UPnP)", "Read the router": "Leggi il router",
    "Network watch": "Sorveglianza della rete", "Schedule it": "Pianificala", "Wi-Fi history": "Storico del Wi-Fi", "Schedule samples": "Pianifica le rilevazioni",
    "Record a sample every 15-30 minutes": "Registra una rilevazione ogni 15-30 minuti",
    "Unknown devices that keep showing up": "Dispositivi sconosciuti che continuano a comparire",
    "Unpaired devices seen in 3 or more scans over an hour are flagged as possibly following.": "I dispositivi non associati visti in 3 o più scansioni nell'arco di un'ora vengono segnalati come possibili inseguitori.",
    "Schedule Bluetooth scans": "Pianifica le scansioni Bluetooth", "to get an alert.": "per ricevere un avviso.",
    "May be following": "Potrebbe seguirti", "Seen": "Visto", "Mark as known": "Segna come noto",
    "Marked as known: it is no longer reported as following.": "Segnato come noto: non verrà più indicato come possibile inseguitore.",
    "Asking the router which ports it opened: a few seconds.": "Chiedo al router quali porte ha aperto: qualche secondo.",
    "Turn UPnP off on the router, or remove these forwards, unless you really need to reach the device from outside.":
      "Disattiva UPnP sul router, o rimuovi questi inoltri, a meno che tu non debba davvero raggiungere il dispositivo da fuori.",
    "No router answered the UPnP search: UPnP is off on the router (good), or this network blocks the search.":
      "Nessun router ha risposto alla ricerca UPnP: UPnP è spento sul router (bene) oppure questa rete blocca la ricerca.",
    "A UPnP device answered, but it exposes no port mapping service.": "Un dispositivo UPnP ha risposto, ma non espone il servizio di inoltro delle porte.",
    "UPnP is on, but no device opened a port right now.": "UPnP è attivo, ma in questo momento nessun dispositivo ha aperto porte.",
    "FTP sends passwords in clear text": "FTP invia le password in chiaro", "SSH is a constant target of password guessing": "SSH è un bersaglio continuo di tentativi sulle password",
    "Telnet has no encryption at all": "Telnet non ha alcuna crittografia",
    "a web admin page (cameras, NAS, printers) reachable from the internet": "una pagina di amministrazione (telecamere, NAS, stampanti) raggiungibile da Internet",
    "a web admin page reachable from the internet": "una pagina di amministrazione raggiungibile da Internet",
    "Windows file sharing (SMB): the way ransomware spreads": "condivisione file di Windows (SMB): la via con cui si diffonde il ransomware",
    "old Windows file sharing (NetBIOS)": "vecchia condivisione file di Windows (NetBIOS)", "a camera video stream (RTSP)": "il flusso video di una telecamera (RTSP)",
    "MQTT for smart-home devices, often without a password": "MQTT dei dispositivi domotici, spesso senza password",
    "Remote Desktop, the most attacked service on the internet": "Desktop remoto, il servizio più attaccato su Internet",
    "a NAS admin page (Synology DSM)": "la pagina di amministrazione di un NAS (Synology DSM)", "VNC remote control": "controllo remoto VNC",
    "a camera or DVR web page": "la pagina web di una telecamera o di un DVR", "a web admin page of a device": "la pagina di amministrazione di un dispositivo",
    "a device admin page": "la pagina di amministrazione di un dispositivo", "a Dahua camera or DVR": "una telecamera o un DVR Dahua",
    "a cheap DVR or camera (often with known flaws)": "un DVR o una telecamera economici (spesso con falle note)",
    "Samples": "Rilevazioni", "Weakest hour": "Ora più debole", "Channel or access point changes": "Cambi di canale o di access point",
    "Average signal by hour of the day (orange: below 50%)": "Segnale medio per ora del giorno (arancione: sotto il 50%)", "Latest changes": "Ultimi cambi",
    "From": "Da", "To": "A", "A new device joined the network": "Un nuovo dispositivo è entrato in rete",
    "Press": "Premi", "Schedule": "Pianifica",
    // The Toolbox page around the tools: help box, KPIs, filters, selection bar, cards.
    "Every tool in one place, by area. Fixes change the PC; reports only read it.": "Tutti gli strumenti in un posto, per area. I fix modificano il PC, i report lo leggono soltanto.",
    "Pick an area tab and switch between Fixes and Reports.": "Scegli un'area e passa tra Fix e Report.",
    "Run a tool, or tick several and press Run selected.": "Esegui uno strumento, oppure spuntane diversi e premi Esegui selezionati.",
    "Run diagnostics runs every report in the current view and opens their output.": "Esegui diagnostica avvia tutti i report della vista corrente e ne apre il risultato.",
    "Every maintenance tool in one place: find it, run it, schedule it or combine several": "Ogni strumento di manutenzione in un posto: trovalo, eseguilo, pianificalo o combinane diversi",
    "Run diagnostics": "Esegui diagnostica", "List": "Elenco", "Cards": "Schede", "Fixes": "Fix", "Fix": "Fix", "Tools": "Strumenti",
    "Read-only diagnostics": "Diagnostica in sola lettura", "Starred tools, shown first and on the dashboard": "Strumenti con la stella, mostrati per primi e nella dashboard",
    "Used this week": "Usati questa settimana", "Different tools run in 7 days": "Strumenti diversi eseguiti in 7 giorni", "All areas": "Tutte le aree",
    "Sort": "Ordina", "Shortest first": "Più brevi prima", "Recently run": "Eseguiti di recente", "Favorites only": "Solo preferiti", "Never run": "Mai eseguiti",
    "Search tools": "Cerca strumenti", "Clear": "Svuota", "Copy": "Copia", "Save as playbook": "Salva come sequenza", "Run selected": "Esegui selezionati",
    "No tool matches": "Nessuno strumento corrisponde", "Change the area, the filters or the search text.": "Cambia area, filtri o testo della ricerca.",
    "Details": "Dettagli", "Add to favorites": "Aggiungi ai preferiti", "Remove from favorites": "Togli dai preferiti", "Pin to the dashboard": "Fissa nella dashboard",
    "Last output": "Ultimo risultato", "Compact list or cards with descriptions": "Elenco compatto o schede con descrizione",
    "Run every read-only report in the current view": "Esegui tutti i report in sola lettura della vista corrente",
    "Names and IDs of the selected tools, for a ticket or a script": "Nomi e ID degli strumenti selezionati, per un ticket o uno script",
    "Keep the selection as one of My playbooks, to run it again with one click": "Conserva la selezione tra Le mie sequenze, per rieseguirla con un clic",
    "Fixes change a setting or delete files. Reports only read the PC and open their output when they finish.":
      "I fix cambiano un'impostazione o eliminano file. I report leggono soltanto il PC e mostrano il risultato quando finiscono.",
    "Safe tools run without asking. Moderate and high ones ask first and create a restore point.":
      "Gli strumenti sicuri partono senza chiedere. Quelli moderati e alti chiedono prima e creano un punto di ripristino.",
    "Changes a setting or deletes files": "Cambia un'impostazione o elimina file", "Read-only: changes nothing": "Sola lettura: non cambia nulla",
    "No favorites yet: press the star on a tool.": "Nessun preferito: premi la stella su uno strumento.",
    "Added to favorites: shown first here and on the dashboard.": "Aggiunto ai preferiti: compare per primo qui e nella dashboard.",
    "Removed from favorites.": "Tolto dai preferiti.", "Saved in Playbooks › My playbooks.": "Salvata in Sequenze › Le mie sequenze.",
    "e.g. Monthly visit at the office": "es. Visita mensile in ufficio",
    "No tool name contains these words: the suggestions above fit the problem you described.": "Nessun nome di strumento contiene queste parole: i suggerimenti qui sopra corrispondono al problema descritto.",
    ": it asks the router, through UPnP, which ports it opened to the internet and which device asked for each one. Cameras, NAS and consoles often do it by themselves. Nothing is changed.":
      ": chiede al router, tramite UPnP, quali porte ha aperto verso Internet e quale dispositivo le ha chieste. Telecamere, NAS e console lo fanno spesso da soli. Non viene modificato nulla.",
    "(for example every hour): each time it scans the network and sends an e-mail or Telegram alert when a device never seen before joins. Alerts are set in Settings › Alerts.":
      "(per esempio ogni ora): ogni volta scansiona la rete e invia un avviso via email o Telegram quando entra un dispositivo mai visto. Gli avvisi si impostano in Impostazioni › Avvisi.",
    "Every Wi-Fi scan records the signal, the channel and how crowded it is. Schedule": "Ogni scansione Wi-Fi registra segnale, canale e affollamento. Pianifica",
    "every 15-30 minutes: after a day you see whether the drops depend on the hour, on a neighbour changing channel or on the router.":
      "ogni 15-30 minuti: dopo un giorno vedi se le cadute dipendono dall'ora, da un vicino che cambia canale o dal router.",
    "A tracker (AirTag, Tile, SmartTag) hidden in a bag or a car behaves like this. If one is yours or a neighbour's, mark it as known.":
      "Un localizzatore (AirTag, Tile, SmartTag) nascosto in una borsa o in un'auto si comporta così. Se è tuo o di un vicino, segnalo come noto.",
    "An unknown Bluetooth tracker keeps showing up": "Un localizzatore Bluetooth sconosciuto continua a comparire"
  };
  Object.keys(IT_26).forEach(function (k) { if (!Object.prototype.hasOwnProperty.call(IT, k)) IT[k] = IT_26[k]; });
  // The 351 Toolbox tools (names, descriptions, warnings) live in i18n_tools.js; the console's own phrases win on a clash.
  Object.keys(window.I18N_TOOLS || {}).forEach(function (k) { if (!Object.prototype.hasOwnProperty.call(IT, k)) IT[k] = window.I18N_TOOLS[k]; });
  // The pages outside the Toolbox (2.7) live in i18n_pages.js.
  Object.keys(window.I18N_PAGES || {}).forEach(function (k) { if (!Object.prototype.hasOwnProperty.call(IT, k)) IT[k] = window.I18N_PAGES[k]; });

  // Dynamic text: [pattern, replacement or function]. Applied when the exact phrase is not in the dictionary.
  var MONTHS = { Jan: "gen", Feb: "feb", Mar: "mar", Apr: "apr", May: "mag", Jun: "giu", Jul: "lug", Aug: "ago", Sep: "set", Oct: "ott", Nov: "nov", Dec: "dic" };
  function HOUSE(who, of) {  // one of the two PCs of the speed test, or both
    return who.split(/ and (?:of )?/).map(function (x) { return x === "this PC" ? (of ? "di " : "") + "questo PC" : of ? "dell'altro PC" : "l'altro PC"; }).join(" e ");
  }
  var RULES = [
    [/^Not enough space on the disk: it needs (\d+) GB free\.$/, "Sul disco non c'è abbastanza spazio: servono $1 GB liberi."],
    [/^(\d+) tasks? in Task Scheduler$/, function (m, n) { return n + " attività nell'Utilità di pianificazione"; }],
    [/^(\d+) decoy files? of the ransomware protection$/, "$1 file trappola della protezione dal ransomware"],
    [/^User profile: very large, measured for (\d+) s \(sizes are a minimum\)$/, "Profilo utente: molto grande, misurato per $1 s (le dimensioni sono un minimo)"],
    [/^(.+): very large folder, measured for (\d+) s \(the value is a minimum\)$/, "$1: cartella molto grande, misurata per $2 s (il valore è un minimo)"],
    [/^Windows\.old: measured for (\d+) s \(size is a minimum\)$/, "Windows.old: misurata per $1 s (la dimensione è un minimo)"], [/^of (\d+) installed$/, "di $1 installati"],
    [/^Card (\d+) of (\d+)$/, "Scheda $1 di $2"], [/^Width (\d+)%$/, "Larghezza $1%"], [/^Height (\d+) pixels$/, "Altezza $1 pixel"],
    [/^(\d+) addresses checked$/, "$1 indirizzi controllati"], [/^(.+) reported size$/, "$1 di dimensione dichiarata"],
    [/^(\d+) shown$/, "$1 mostrati"], [/^(\d+) handles$/, "$1 handle"], [/^Largest: (.+)$/, "Il più grande: $1"],
    [/^Windows: (.+)$/, function (m, what) { return "Windows: " + (translate(what) || what); }],
    [/^Animations: (fun|subtle|off)$/, function (m, what) { return "Animazioni: " + { fun: "vivaci", subtle: "discrete", off: "spente" }[what]; }],
    // 2.24: the search, the line of what is running, the pages that take long.
    [/^Settings › (.+)$/, function (m, what) { return "Impostazioni › " + (translate(what) || what); }],
    [/^(.+) — before: (.*) · after: (.*)$/, function (m, what, a, b) { return (translate(what) || what) + " — prima: " + a + " · dopo: " + b; }],
    [/^Run playbook: (.+)$/, function (m, what) { return "Esegui la sequenza: " + (translate(what) || what); }],
    [/^Schedule: (.+)$/, function (m, what) { return "Pianifica: " + (translate(what) || what); }],
    [/^(Pin|Unpin) (.+) (?:to|from) the dashboard$/, function (m, verb, what) { return (verb === "Pin" ? "Fissa " : "Togli ") + (translate(what) || what) + (verb === "Pin" ? " alla Dashboard" : " dalla Dashboard"); }],
    [/^about (\d+) min left$/, "circa $1 min alla fine"], [/^about (\d+) h (\d+) min left$/, "circa $1 h $2 min alla fine"],
    [/^It usually takes about (\d+) s\.$/, "Di solito ci vogliono circa $1 s."], [/^(\d+) results$/, "$1 risultati"],
    [/^(\d+)% free \((.+)\)\.$/, "Libero il $1% ($2)."], [/^(\d+) actions$/, "$1 azioni"],
    // 2.23: printers, time of use, rescue drive, the tests of the devices
    [/^(\d+) printers? that makes? files$/, function (m, n) { return n === "1" ? "1 stampante che crea file" : n + " stampanti che creano file"; }], [/^(\d+) of (\d+) tried$/, "$1 di $2 provati"], [/^(\d+) of (\d+) keys$/, "$1 di $2 tasti"],
    [/^Recording: (\d)$/, "Registrazione: $1"], [/^Try: (.+)$/, function (m, a) { return "Prova: " + (translate(a) || a); }], [/^The device cannot be read: (.+)$/, "Il dispositivo non è leggibile: $1"],
    [/^Default printer: (.+)$/, "Stampante predefinita: $1"], [/^Queue emptied: (.+)$/, "Coda svuotata: $1"], [/^Test page printed: (.+)$/, "Pagina di prova stampata: $1"],
    [/^Printer (paused|resumed|removed): (.+)$/, function (m, a, b) { return "Stampante " + { paused: "in pausa", resumed: "ripresa", removed: "rimossa" }[a] + ": " + b; }],
    [/^Document (paused|resumed|printed again|cancelled): (.+)$/, function (m, a, b) { return "Documento " + { paused: "in pausa", resumed: "ripreso", "printed again": "stampato di nuovo", cancelled: "annullato" }[a] + ": " + b; }],
    [/^Rescue menu on the USB drive ([A-Z]):$/, "Menu di emergenza sulla chiavetta USB $1:"], [/^The folder (\S+) of this USB drive cannot be emptied: delete it, then try again\.$/, "La cartella $1 di questa chiavetta non si svuota: eliminala, poi riprova."], [/^The folder (\S+) of this USB drive is a link: delete it, then try again\.$/, "La cartella $1 di questa chiavetta è un collegamento: eliminala, poi riprova."],
    [/^The rescue menu is on the USB drive ([A-Z]): with (\d+) drivers?\.(?: Not copied: (.+)\.)?$/, function (m, l, n, x) { return "Il menu di emergenza è sulla chiavetta USB " + l + ": con " + n + " driver." + (x ? " Non copiati: " + x + "." : ""); }],
    [/^(The printers cannot be read|This printer cannot be opened|The printer did not take the command|The document did not take the command|The default printer was not changed|The printer was not removed|The printer was not connected): (.+)$/, function (m, a, b) {
      return { "The printers cannot be read": "Le stampanti non sono leggibili", "This printer cannot be opened": "Questa stampante non si apre", "The printer did not take the command": "La stampante non ha accettato il comando", "The document did not take the command": "Il documento non ha accettato il comando",
        "The default printer was not changed": "La stampante predefinita non è cambiata", "The printer was not removed": "La stampante non è stata rimossa", "The printer was not connected": "La stampante non è stata collegata" }[a] + ": " + (b === "Windows wants an administrator, or the person who printed." ? "Windows vuole un amministratore, o chi ha stampato." : b); }],
    // 2.22: privacy, programs and updates
    [/^([\d.,]+ [KMGT]?B) free$/, "$1 liberi"],
    [/^(\d+) times?$/, function (m, n) { return n === "1" ? "1 volta" : n + " volte"; }], [/^(\d+) (program|Wi-Fi network|printer|folder|preference)s?$/, function (m, n, w) { return n + " " + ({ program: ["programma", "programmi"], "Wi-Fi network": ["rete Wi-Fi", "reti Wi-Fi"], printer: ["stampante", "stampanti"], folder: ["cartella", "cartelle"], preference: ["preferenza", "preferenze"] })[w][n === "1" ? 0 : 1]; }],
    [/^It appears ([\d.,\s]+) times? in the lists of the thieves\. Change it on every site where you use it, with a different one for each site\.$/, function (m, n) { return "Compare " + n + (n === "1" ? " volta" : " volte") + " negli elenchi dei ladri. Cambiala su ogni sito dove la usi, con una diversa per ogni sito."; }],
    [/^Put back (.+)$/, "Rimetti a posto $1"], [/^Put (.+) in quarantine$/, "Metti $1 in quarantena"], [/^(.+) put in quarantine$/, "$1 messo in quarantena"], [/^(.+) taken out of the quarantine$/, "$1 tolto dalla quarantena"], [/^(.+) deleted from the quarantine$/, "$1 eliminato dalla quarantena"],
    [/^The service of the stolen passwords does not answer: (.+)$/, "Il servizio delle password rubate non risponde: $1"], [/^The folder (.+) is no longer there\.$/, "La cartella $1 non c'è più."], [/^Another file is now in its place: (.+)$/, "Al suo posto ora c'è un altro file: $1"],
    [/^Uninstall (\d+) programs?$/, function (m, n) { return "Disinstalla " + n + (n === "1" ? " programma" : " programmi"); }], [/^Install (\d+) programs?$/, function (m, n) { return "Installa " + n + (n === "1" ? " programma" : " programmi"); }],
    [/^(\d+) of (\d+) programs? (uninstalled|installed)\.$/, function (m, a, b, c) { return a + " di " + b + (b === "1" ? " programma " : " programmi ") + (c === "installed" ? "installati." : "disinstallati."); }],
    [/^(\d+) of them opens? (?:its|their) own window: answer there to go on\.$/, function (m, n) { return n === "1" ? "1 apre una sua finestra: rispondi lì per andare avanti." : n + " aprono una loro finestra: rispondi lì per andare avanti."; }],
    [/^(\d+) without an uninstaller stays? out\.$/, function (m, n) { return n === "1" ? "1 senza disinstallazione resta fuori." : n + " senza disinstallazione restano fuori."; }],
    [/^(\d+) settings? brought to this PC\.$/, function (m, n) { return n === "1" ? "1 impostazione portata su questo PC." : n + " impostazioni portate su questo PC."; }], [/^Settings of (.+) brought to this PC$/, function (m, a) { return "Impostazioni di " + (a === "another PC" ? "un altro PC" : a) + " portate su questo PC"; }],
    [/^Settings of this console(, not brought)?: (.+)$/, function (m, a, b) { return "Impostazioni di questa console" + (a ? ", non portate" : "") + ": " + b; }],
    [/^(Uninstall|Install) (\d+) program\(s\): (.+)$/, function (m, a, n, b) { return (a === "Install" ? "Installa " : "Disinstalla ") + n + (n === "1" ? " programma: " : " programmi: ") + b; }], [/^(\d+) of (\d+) done$/, "$1 di $2 fatti"],
    [/^Choose from 1 to (\d+) programs\.$/, "Scegli da 1 a $1 programmi."], [/^winget ended with code (.+)$/, "winget è terminato con il codice $1"], [/^(.+) has no uninstaller: use Remove entry if the program is already gone\.$/, "$1 non ha una disinstallazione: usa Rimuovi voce se il programma non c'è già più."],
    [/^No restore point, nothing was changed\. (.+)$/, "Nessun punto di ripristino, non è stato modificato nulla. $1"], [/^Windows refused this network \(code (\d+)\)\.$/, "Windows ha rifiutato questa rete (codice $1)."], [/^Windows refused with code (.+)\.$/, "Windows ha rifiutato con il codice $1."],
    [/^Pause the updates for (\d+) days$/, "Sospendi gli aggiornamenti per $1 giorni"], [/^Updates of Windows paused for (\d+) days$/, "Aggiornamenti di Windows sospesi per $1 giorni"], [/^Remove the update (.+)$/, "Rimuovi l'aggiornamento $1"],
    [/^(\d+) drivers copied to (.+)$/, "$1 driver copiati in $2"], [/^(\d+) drivers put back\.$/, "$1 driver rimessi."], [/^(\d+) file\(s\) of the copy could not be deleted\.$/, "$1 file della copia non si sono potuti eliminare."], [/^Windows accepted none of these drivers\. ?(.*)$/, "Windows non ha accettato nessuno di questi driver. $1"],
    [/^Disk ([A-Z]):$/, "Disco $1:"], [/^(Webcam|Microphone|Location|Screenshots|Contacts|Calendar|Email|Messages|Phone calls|Call history|Notifications|Name and picture|Other open apps) (blocked|no longer blocked) for (.+)$/, function (m, a, b, c) { return (IT[a] || a) + (b === "blocked" ? ": bloccato per " : ": non più bloccato per ") + c; }],
    // 2.21: the network
    [/^Show all (\d+)$/, "Mostra tutti e $1"], [/^No internet for (.+)$/, "Niente internet per $1"], [/^Internet again for (.+)$/, "Di nuovo internet per $1"],
    [/^A good connection: (\d+) ms\.$/, "Una buona connessione: $1 ms."], [/^The path is good up to the last step that answers \((\d+) ms\); this site does not answer\.$/, "La strada è buona fino all'ultimo passo che risponde ($1 ms); questo sito non risponde."],
    [/^The delay starts at home: (\d+) ms before your router\. Use a cable, or move closer to the Wi-Fi\.$/, "Il ritardo inizia in casa: $1 ms prima del tuo router. Usa un cavo, o avvicinati al Wi-Fi."],
    [/^The delay starts at your provider: (\d+) ms on its first steps\. Restart the router; if it stays, call them\.$/, "Il ritardo inizia dal tuo operatore: $1 ms nei suoi primi passi. Riavvia il router; se resta, chiamalo."],
    [/^The delay is far from you \((\d+) ms at step (\d+)\): the site is distant or its network is slow\. Nothing to change on this PC\.$/, "Il ritardo è lontano da te ($1 ms al passo $2): il sito è distante o la sua rete è lenta. Niente da cambiare su questo PC."],
    [/^Waiting for (\d+) more minutes$/, function (m, n) { return n === "1" ? "Aspetto ancora un minuto" : "Aspetto ancora " + n + " minuti"; }], [/^(\d+) measure\(s\) made$/, function (m, n) { return n === "1" ? "1 misura fatta" : n + " misure fatte"; }],
    [/^The cable of (.+) is working at 100 Mbit: try another cable \(all eight wires are needed\) or another port of the router\.$/, function (m, a) { return "Il cavo " + HOUSE(a, true) + " lavora a 100 Mbit: prova un altro cavo (servono tutti e otto i fili) o un'altra porta del router."; }],
    [/^Good for Wi-Fi \((.+)\)\. With a cable it would be about 940 Mbit\.$/, function (m, a) { return "Bene per un Wi-Fi (" + HOUSE(a) + "). Con un cavo sarebbe circa 940 Mbit."; }],
    [/^The Wi-Fi of (.+) holds it back: enough for films, slow for large copies\. Move closer to the router, use the 5 GHz network, or a cable\.$/, function (m, a) { return "La frena il Wi-Fi " + HOUSE(a, true) + ": basta per i film, è lento per le copie grandi. Avvicinati al router, usa la rete a 5 GHz, o un cavo."; }],
    [/^The Wi-Fi of (.+) is weak: move closer to the router, use the 5 GHz network, or a cable\.$/, function (m, a) { return "Il Wi-Fi " + HOUSE(a, true) + " è debole: avvicinati al router, usa la rete a 5 GHz, o un cavo."; }],
    [/^Waiting for it to answer \((\d+) s\)$/, "Aspetto che risponda ($1 s)"], [/^It answered after (\d+) s$/, "Ha risposto dopo $1 s"],
    [/^This network does not let (.+) answer over HTTPS: nothing was changed\.$/, "Questa rete non lascia rispondere $1 in HTTPS: non è stato modificato nulla."], [/^Encrypted DNS with (.+)$/, "DNS cifrato con $1"],
    [/^This PC (can|cannot) be turned on from the network \((.+)\)$/, function (m, a, n) { return "Questo PC " + (a === "can" ? "si può" : "non si può") + " accendere dalla rete (" + n + ")"; }],
    [/^(.+) was not made by this console: rename it, then try again\.$/, "$1 non è stata creata da questa console: rinominala, poi riprova."],
    [/^Every user of this PC can change the folders of (.+): a program moved there would no longer be safe\. Move a folder of yours instead\.$/, "Ogni utente di questo PC può modificare le cartelle di $1: un programma spostato lì non sarebbe più sicuro. Sposta invece una tua cartella."],
    [/^Windows did not say who can change this folder: (.+)$/, "Windows non ha detto chi può modificare questa cartella: $1"],
    // 2.20: performance and disk
    [/^Other programs were using (\d+)% of the processor: the PC is faster than this\. Measure again when it is quiet\.$/, "Altri programmi usavano il $1% del processore: il PC è più veloce di così. Misura di nuovo quando è tranquillo."],
    [/^(.*[▲▼] ?[+-]?\d+) since the previous scan$/, "$1 dalla scansione precedente"],
    [/^The (processor|disk|memory) was (full|full of work|almost full) \((\d+)%\)\.$/, function (m, a, b, n) { return ({ processor: "Il processore era al massimo", disk: "Il disco era pieno di lavoro", memory: "La memoria era quasi piena" })[a] + " (" + n + "%)."; }],
    [/^([\d.,]+) hours a day$/, "$1 ore al giorno"], [/^from the last (\d+) days$/, "dagli ultimi $1 giorni"], [/^(.+) in a year$/, "$1 in un anno"], [/^On since (.+)$/, "Attivo da $1"],
    [/^(Faster|Slower) than the measure before by ([\d.,]+)%\.$/, function (m, a, n) { return (a === "Faster" ? "Più veloce" : "Più lento") + " della misura precedente del " + n + "%."; }], [/^(\d+) points$/, "$1 punti"],
    [/^in (\d+) seconds$/, "in $1 secondi"], [/^usually ([\d.,]+) ms$/, "di solito $1 ms"], [/^stops at (\d+) °C$/, "si ferma a $1 °C"], [/^of (\d+) minutes?$/, function (m, n) { return "di " + n + (n === "1" ? " minuto" : " minuti"); }],
    [/^(.+) was working during the stutters$/, "$1 lavorava durante gli scatti"], [/^No frame of (.+) was seen: open the game, keep it in front and try again\.(.*)$/, "Nessun fotogramma di $1: apri il gioco, tienilo in primo piano e riprova.$2"],
    [/^PresentMon is not started: standard users can change (.+)$/, "PresentMon non viene avviato: gli utenti standard possono modificare $1"], [/^winget could not install PresentMon: (.+)$/, "winget non ha installato PresentMon: $1"],
    [/^the disk test (could not start|stopped) \(error (\d+)\)$/, function (m, a, n) { return "la prova del disco " + (a === "stopped" ? "si è fermata" : "non è partita") + " (errore " + n + ")"; }], [/^Nothing could be measured: (.+)$/, "Non è stato possibile misurare: $1"],
    [/^Stopped at (\d+) °C: the cooling is not enough\. Clean the dust and check the fans and the thermal paste\.$/, "Fermata a $1 °C: il raffreddamento non basta. Togli la polvere e controlla le ventole e la pasta termica."],
    [/^Stable, but hot: (\d+) °C at most\. Clean the dust and check the fans\.$/, "Stabile, ma calda: $1 °C al massimo. Togli la polvere e controlla le ventole."], [/^Stable and cool: (\d+) °C at most\.$/, "Stabile e fresca: $1 °C al massimo."],
    [/^The test stopped by itself: (.*)$/, "La prova si è fermata da sola: $1"], [/^The test lasts from 1 to (\d+) minutes\.$/, "La prova dura da 1 a $1 minuti."], [/^The temperature limit is between (\d+) and (\d+) °C\.$/, "Il limite di temperatura è tra $1 e $2 °C."],
    [/^([\d.,]+) files looked at in (.+)$/, "$1 file guardati in $2"], [/^(.+) is deleted by Windows when the PC restarts\. It does not go to the Recycle Bin and cannot be undone\.$/, "$1 viene eliminato da Windows quando il PC si riavvia. Non va nel Cestino e non si può annullare."],
    [/^(less than two minutes) left$/, "meno di due minuti alla fine"], [/^about (\d+) minutes left$/, "circa $1 minuti alla fine"],
    [/^(.+) go to (.+)\. Do not open it until the end\. You can move it back from here\.$/, "$1 vanno in $2. Non aprirla fino alla fine. Puoi riportarla indietro da qui."], [/^There is a link inside: (.+)$/, "C'è un collegamento all'interno: $1"],
    [/^A folder cannot be read: (.+)$/, "Una cartella non si può leggere: $1"], [/^Some files are only in the cloud \(OneDrive or similar\): (.+)$/, "Alcuni file sono solo nel cloud (OneDrive o simili): $1"], [/^The disk must be NTFS \(this one is (.+)\)\.$/, "Il disco deve essere NTFS (questo è $1)."],
    [/^There is not enough room on (.+): ([\d.,]+) GB to move, ([\d.,]+) GB free \(5 GB must stay free\)\.$/, "Non c'è abbastanza spazio su $1: $2 GB da spostare, $3 GB liberi (5 GB devono restare liberi)."], [/^The copy failed: (.+)$/, "La copia non è riuscita: $1"],
    [/^The copy is different from the original \((.+)\): the folder is where it was\.$/, "La copia è diversa dall'originale ($1): la cartella è dov'era."], [/^Close these programs first: (.+)$/, "Prima chiudi questi programmi: $1"],
    [/^Windows (cannot check these files|did not answer) \(error (\d+)\)$/, function (m, a, n) { return (a === "did not answer" ? "Windows non ha risposto" : "Windows non può controllare questi file") + " (errore " + n + ")"; }],
    [/^(Game|Work|Quiet) profile on(?: \(started by (.+)\))?$/, function (m, a, e) { return "Profilo " + IT[a] + " attivo" + (e ? " (avviato da " + e + ")" : ""); }],
    [/^Move (.+) to ([A-Z]:)(.*)$/, "Sposta $1 su $2$3"], [/^Move (.+) back$/, "Riporta indietro $1"], [/^Delete (.+) at the next restart$/, "Elimina $1 al prossimo riavvio"], [/^Copy the version of (.+) of (.+)$/, "Copia la versione del $1 di $2"],
    [/^(\d+) days old$/, "$1 giorni"],
    [/^All (\d+) improvements$/, "Tutti i $1 miglioramenti"], [/^What's new in ([\d.]+)$/, "Novità della $1"],
    // 2.19: short texts with a number or a name
    [/^(\d+) running$/, "$1 in esecuzione"], [/^(\d+) security finding\(s\)$/, "$1 problemi di sicurezza"], [/^(\d+(?:\.\d+)?%?) of (\d.*)$/, "$1 di $2"], [/^of (\d.*)$/, "di $1"], [/^\/ (\d+) on$/, "/ $1 attivi"],
    [/^(Expand|Collapse) (.+)$/, function (m, a, r) { return (a === "Expand" ? "Espandi " : "Comprimi ") + r; }],
    [/^(.+) page$/, function (m, a) { return IT[a] ? "Pagina " + IT[a] : m; }],
    [/^(Startup & Apps|System Integrity|Updates & Drivers|Performance|Cleanup|Storage|Services|Security|Network): (\d+) \/ 100$/, function (m, a, n) { return (IT[a] || a) + ": " + n + " / 100"; }],
    [/^the (\d+) improvement\(s\) of this area$/, function (m, n) { return n === "1" ? "il miglioramento di quest'area" : "i " + n + " miglioramenti di quest'area"; }],
    [/^(.+) · (\d+)% load · (.+)$/, "$1 · carico $2% · $3"], [/^(\d+) GB video memory$/, "$1 GB di memoria video"], [/^User temp: (.+)$/, "Temporanei dell'utente: $1"], [/^(.+) is writable$/, "$1 è scrivibile"],
    [/^(.+) · (Disconnected|Up)(?: · (.+))?$/, function (m, a, s, r) { return a + " · " + (s === "Up" ? "collegata" : "scollegata") + (r ? " · " + r : ""); }],
    // 2.19: the outcome of a run in one sentence, to do now, since the last visit
    [/^(All done|Not everything worked): (.+)\.$/, function (m, a, parts) {
      return (a === "All done" ? "Tutto fatto: " : "Non tutto ha funzionato: ") + parts.split(", ").map(function (x) {
        return x.replace(/^(\d+) failed$/, function (y, n) { return n + (n === "1" ? " non riuscito" : " non riusciti"); }).replace(/^(\d+) did not solve the problem$/, function (y, n) { return n + (n === "1" ? " non ha risolto il problema" : " non hanno risolto il problema"); })
          .replace(/^(\d+) fixed$/, function (y, n) { return n + (n === "1" ? " risolto" : " risolti"); }).replace(/^(\d+) completed$/, function (y, n) { return n + (n === "1" ? " completato" : " completati"); })
          .replace(/^(\d+) already fine$/, "$1 già a posto").replace(/^(.+) freed$/, "$1 liberati");
      }).join(", ") + ".";
    }],
    [/^Done: (.+) freed\.$/, "Fatto: $1 liberati."],
    [/^Only (\d+) GB of (\d+) GB are free: updates can fail and the PC slows down\.$/, "Solo $1 GB liberi su $2: gli aggiornamenti possono fallire e il PC rallenta."],
    [/^The oldest check is (\d+) days old\.$/, "Il controllo più vecchio ha $1 giorni."], [/^then (\d+) more$/, function (m, n) { return n === "1" ? "poi un'altra cosa" : "poi altre " + n + " cose"; }],
    [/^(\d+) tools ran(?:, (\d+) by themselves)?$/, function (m, n, s) { return (n === "1" ? "1 strumento eseguito" : n + " strumenti eseguiti") + (s ? ", " + s + " da soli" : ""); }],
    [/^Installed or updated: (.+)$/, "Installato o aggiornato: $1"], [/^New: (.+)$/, function (m, a) { return "Novità: " + a.split("; ").map(function (x) { return translate(x) || x; }).join("; "); }],
    [/^You were here (.+)\.$/, function (m, a) { return "Eri qui " + (translate(a) || a) + "."; }],
    [/^(\d+) checks on what slows a PC down$/, "$1 controlli su ciò che rallenta un PC"],
    [/^Updated (.+?) · oldest area scan (.+)$/, function (m, a, b) { return "Aggiornato alle " + a + " · controllo più vecchio " + (translate(b) || b); }],
    [/^Checking again (\d+) areas not checked for more than (\d+) days\.$/, function (m, n, g) { return "Ricontrollo " + (n === "1" ? "un'area non controllata" : n + " aree non controllate") + " da più di " + (g === "1" ? "un giorno." : g + " giorni."); }],
    [/^Areas not checked for (\d+) day\(s\) are scanned by themselves\.$/, function (m, n) { return "Le aree non controllate da " + (n === "1" ? "un giorno" : n + " giorni") + " vengono scansionate da sole."; }],
    [/^(.+) can be changed by standard users: schedules are disabled\. (.+)$/, function (m, a, b) { return a + " può essere modificato dagli utenti normali: le pianificazioni sono disattivate. " + (translate(b) || b); }],
    [/^(\d+) tools available \((.+)\)$/, "$1 strumenti disponibili ($2)"], [/^(\d+) modules in (\d+) slots · board maximum (.+)$/, "$1 moduli in $2 slot · massimo della scheda $3"],
    [/^Machine ID: (.+)$/, "ID macchina: $1"], [/^(Startup & Apps|System Integrity|Updates & Drivers|Performance|Cleanup|Storage|Services|Security|Network) · (.+)$/, function (m, a, r) { return (IT[a] || a) + " · " + r; }],
    [/^(\d+) (access points|automatic|connected now|enabled|errors|found|installations|installed|jobs waiting|online|successful|turned off|values|subkeys|steps|runs|threads|cores)$/, function (m, n, w) {
      return n + " " + { "access points": "punti di accesso", automatic: "automatici", "connected now": "collegati ora", enabled: "attivi", errors: "errori", found: "trovati", installations: "installazioni",
        installed: "installati", "jobs waiting": "lavori in attesa", online: "in linea", successful: "riuscite", "turned off": "spenti", values: "valori", subkeys: "sottochiavi", steps: "passaggi", runs: "esecuzioni",
        threads: "thread", cores: "core" }[w];
    }],
    [/^(\d+) (high impact|medium|low)$/, function (m, n, w) { return n + " " + { "high impact": "ad alto impatto", medium: "medi", low: "bassi" }[w]; }],
    [/^(\d+) days? old$/, "vecchia di $1 giorni"], [/^(\d+) volume\(s\)$/, "$1 volumi"], [/^(.+): (\d+) runs$/, "$1: $2 esecuzioni"], [/^(\d+) files in (\d+) categories$/, "$1 file in $2 categorie"],
    [/^(\d+) steps · (.+)$/, "$1 passaggi · $2"], [/^(\d+) cores · (\d+) threads$/, "$1 core · $2 thread"], [/^(\d+) OK · (\d+) warnings? · (\d+) failed$/, "$1 OK · $2 avvisi · $3 non superati"],
    [/^(\d+) routines · (\d+) playbooks$/, "$1 routine · $2 playbook"], [/^(\d+) enabled · (\d+) routines$/, "$1 attive · $2 routine"], [/^(\d+) managed PCs · (\d+) online$/, "$1 PC gestiti · $2 in linea"],
    [/^(\d+) network devices · (\d+) Wi-Fi access points · (\d+) Bluetooth devices$/, "$1 dispositivi in rete · $2 punti di accesso Wi-Fi · $3 dispositivi Bluetooth"],
    [/^(\d+) devices · read in ([\d.]+) s$/, "$1 dispositivi · letti in $2 s"], [/^([\d.]+) \/ ([\d.]+) GB free$/, "$1 / $2 GB liberi"], [/^(\d+)% load · (.+)$/, "carico $1% · $2"],
    [/^(.+) · made in (\d{4})$/, "$1 · prodotto nel $2"], [/^Ends around (.+)$/, "Finisce verso le $1"], [/^Fix recommended \((\d+)\)$/, "Correggi i consigliati ($1)"], [/^Generated (.+)$/, "Creato il $1"],
    [/^Health score (\d+)\/100$/, "Punteggio di salute $1/100"], [/^Integrity check passed \((.+)\)$/, "Controllo di integrità superato ($1)"], [/^Updated (\d.+)$/, "Aggiornato alle $1"],
    [/^Read (.+) · Write (.+)$/, "Lettura $1 · Scrittura $2"], [/^R (.+\/s) · W (.+\/s)$/, "L $1 · S $2"], [/^In (.+\/s) · Out (.+\/s)$/, "Ricevuti $1 · Inviati $2"], [/^([\d.]+) of ([\d.]+) GB in use$/, "$1 di $2 GB in uso"],
    [/^Scan · (.+) · took (\d+) s$/, "Scansione · $1 · durata $2 s"], [/^Scan · (.+)$/, function (m, a) { return "Scansione · " + (IT[a] || a); }], [/^· (.+)$/, function (m, a) { return IT[a] ? "· " + IT[a] : m; }],
    [/^(.+?) score · (.+)$/, function (m, a, r) { return IT[a] ? IT[a] + " · punteggio · " + r : m; }], [/^just now · (.+)$/, "adesso · $1"], [/^Version ([\d.]+)$/, "Versione $1"], [/^Local agent · (.+)$/, "Agente locale · $1"],
    [/^Weakest: (.+) (\d+)$/, function (m, a, n) { return "Punto debole: " + (IT[a] || a) + " " + n; }], [/^This scan is (\d+) days old\.$/, "Questa scansione ha $1 giorni."],
    [/^(.+): (\d+) versions installed$/, "$1: $2 versioni installate"], [/^(.+) gets no security fixes since (.+)\.$/, "$1 non riceve correzioni di sicurezza dal $2."], [/^Top: (.+)$/, "Più attivo: $1"],
    [/^Every (\d+) min$/, "Ogni $1 min"], [/^Auto-refresh every minute$/, "Aggiornamento automatico ogni minuto"], [/^Auto-refresh every (.+)$/, "Aggiornamento automatico ogni $1"],
    [/^Installing version ([\d.]+)$/, "Installazione della versione $1"], [/^Updated to version ([\d.]+)\.$/, "Aggiornata alla versione $1."],
    [/^Version ([\d.]+) is ready\.$/, "La versione $1 è pronta."], [/^Version ([\d.]+) is back, with your data as it was\.$/, "La versione $1 è tornata, con i tuoi dati com'erano."],
    [/^Go back to version ([\d.]+)$/, "Torna alla versione $1"], [/^Version ([\d.]+) did not start: (.+)$/i, "La versione $1 non è partita: $2"],
    // 2.13: the Backup tab
    [/^Windows, the programs and the data of this app cannot be saved nor used as destination: (.+)$/, "Windows, i programmi e i dati di questa app non si possono salvare né usare come destinazione: $1"],
    [/^(\d+) on a schedule$/, "$1 pianificati"],
    [/^(\d+) due now$/, "$1 in scadenza ora"],
    [/^(.+) at the destinations$/, "$1 nelle destinazioni"],
    [/^· (\d+) files, (.+)$/, "· $1 file, $2"],
    [/^(\d+) of (\d+) kept · (.+)$/, "$1 di $2 conservate · $3"],
    [/^(\d+) \/ (\d+) files$/, "$1 / $2 file"],
    [/^Restores (\d+) chosen files\.$/, "Ripristina $1 file scelti."],
    [/^Restores every file\.$/, "Ripristina tutti i file."],
    [/^(\S+) files, (.+)\. Select the files to bring back, then choose where\.$/, "$1 file, $2. Seleziona i file da riportare, poi scegli dove."],
    [/^(\d+) files read back without errors\.$/, "$1 file riletti senza errori."],
    [/^(\d+) files found at the destination\.$/, "$1 file trovati nella destinazione."],
    [/^(\d+) files missing and (\d+) different: run the backup again\.$/, "$1 file mancanti e $2 diversi: esegui di nuovo il backup."],
    [/^(\d+) files expected, (\d+) found\.$/, "$1 file attesi, $2 trovati."],
    [/^Damaged file: (.+)$/, "File danneggiato: $1"],
    [/^This folder does not exist: (.+)$/, "Questa cartella non esiste: $1"],
    [/^Up to (\d+) backups\.$/, "Al massimo $1 backup."],
    [/^(.+) \(at least\)$/, "$1 (almeno)"],
    // 2.12
    [/^(\d+) of (\d+) in good shape\. Each line opens its section\.$/, "$1 su $2 in buono stato. Ogni riga apre la sua sezione."],
    [/^(\d+) selected$/, "$1 selezionate"],
    [/^(\d+) rules and (\d+) goals$/, "$1 regole e $2 obiettivi"],
    [/^Alerts go out by (.+)$/, "Gli avvisi partono via $1"],
    [/^Your files are copied to (.+)$/, "I tuoi file vengono copiati in $1"],
    [/^Last copy (.+)\.$/, "Ultima copia $1."],
    [/^Last copy (.+)$/, "Ultima copia $1"],
    [/^Approval needed for (.+) risk\.$/, "Approvazione richiesta per il rischio $1."],
    [/^The processor is at (\d+)%$/, "Il processore è al $1%"],
    [/^Memory is almost full \((\d+) MB free of (\d+) MB\)$/, "La memoria è quasi piena ($1 MB liberi su $2 MB)"],
    [/^The disk is busy (\d+)% of the time$/, "Il disco è occupato il $1% del tempo"],
    [/^The PC has not restarted for (\d+) days$/, "Il PC non viene riavviato da $1 giorni"],
    [/^The power plan is (.+)$/, "La combinazione per il risparmio di energia è $1"],
    [/^(.+) uses (\d+)% of the processor\.$/, "$1 usa il $2% del processore."],
    [/^(.+) uses (\d+) MB\. Close programs you do not use, or add memory\.$/, "$1 usa $2 MB. Chiudi i programmi che non usi, o aggiungi memoria."],
    [/^(\d+) cores$/, "$1 core"],
    [/^queue (.+)$/, "coda $1"],
    [/^(\d+(?:\.\d+)?) days$/, "$1 giorni"],
    [/^(\d+) days ago$/, "$1 giorni fa"],
    [/^in about (\d+) days$/, "tra circa $1 giorni"],
    [/^in (\d+) days$/, "tra $1 giorni"],
    [/^ended (\d+) days ago$/, "terminato $1 giorni fa"],
    [/^(\d+) groups · (.+) could be freed\. The oldest file of each group is marked as the original\.$/, "$1 gruppi · si possono liberare $2. Il file più vecchio di ogni gruppo è indicato come originale."],
    [/^(\d+) files · (.+)$/, "$1 file · $2"],
    [/^(\d+) files \((.+)\) go to the Recycle Bin: you can put them back from there\.$/, "$1 file ($2) vanno nel Cestino: da lì puoi rimetterli a posto."],
    [/^Preview mode: (\d+) files would be moved\.$/, "Modalità anteprima: verrebbero spostati $1 file."],
    [/^(\d+) files moved to the Recycle Bin\.$/, "$1 file spostati nel Cestino."],
    [/^(\d+) extensions, (\d+) with wide powers\. Remove those you do not know or do not use from the browser menu \(Extensions\)\.$/,
      "$1 estensioni, $2 con poteri ampi. Togli quelle che non conosci o non usi dal menu del browser (Estensioni)."],
    [/^Connected through (.+)\.$/, "Collegato tramite $1."],
    [/^Address (.+)\.$/, "Indirizzo $1."],
    [/^The router (.+) answers\.$/, "Il router $1 risponde."],
    [/^(\d+) done, (\d+) failed, (\d+) waiting$/, "$1 completati, $2 non riusciti, $3 in attesa"],
    [/^(\w+) · (\d+) PCs · created (.+?)( · by (.+))?$/, function (m, k, n, c, x, d) { return k + " · " + n + " PC · creata " + c + (d ? " · entro " + d : ""); }],
    [/^health (\d+)$/, "salute $1"], [/^(\d+) problems$/, "$1 problemi"], [/^silent for (\d+) days$/, "silenzioso da $1 giorni"], [/^compliance (\d+)%$/, "conformità $1%"],
    [/^Compared with the scans of (.+)$/, "Confronto con le scansioni del $1"],
    [/^(\d+) runs since then$/, "$1 esecuzioni da allora"],
    [/^New: (.+)$/, "Nuovi: $1"], [/^Solved: (.+)$/, "Risolti: $1"],
    [/^Met · (.+)$/, "Rispettato · $1"], [/^Not met · (.+)$/, "Non rispettato · $1"], [/^Now (.+)$/, "Ora $1"],
    [/^(.+) (at least|at most) (\d+(?:\.\d+)?)$/, function (m, a, op, v) { var t = translate(a); return (t || a) + (op === "at least" ? " almeno " : " al massimo ") + v; }],
    [/^Score of (.+)$/, function (m, a) { return "Punteggio di " + (IT[a] || a); }],
    [/^By the scan of (.+), (.+)\.$/, function (m, a, q) { return "Dalla scansione di " + (IT[a] || a) + ", " + (translate(q) || q) + "."; }],
    [/^About a minute\.$/, "Circa un minuto."], [/^About (\d+) minutes\.$/, "Circa $1 minuti."],
    [/^Open (.+) to see the details: this improvement has no one-click fix\.$/, function (m, a) { return "Apri " + (IT[a] || a) + " per i dettagli: questo miglioramento non ha una correzione con un clic."; }],
    [/^When nobody uses the PC for (\d+) min$/, "Quando nessuno usa il PC per $1 min"],
    [/^Build (\d+)$/, "Build $1"],
    [/^no sign-in for (\d+) days$/, "nessun accesso da $1 giorni"],
    [/^of (\d+)$/, "di $1"],
    [/^by (.+)$/, "da $1"],
    [/^(\d+) PCs will run it at their next contact\.$/, "$1 PC lo eseguiranno al prossimo contatto."],
    [/^Encrypted: (\d+)%(.*)$/, "Cifrato: $1%$2"],
    // 2.11: texts with numbers found by the Italian check of every page (tests/e2e/i18n_check.js).
    [/^(\d+) of (\d+) scripts$/, "$1 di $2 script"],
    [/^(\d+) modules of (\d+) slots$/, "$1 moduli su $2 slot"],
    [/^(\d+)% of the limit$/, "$1% del limite"],
    [/^Health: (\d+) of 100$/, "Salute: $1 su 100"],
    [/^(\d+) shortcuts to recently opened files are stored\.$/, "Sono salvati $1 collegamenti ai file aperti di recente."],
    [/^(\d+) setup files older than (\d+) days in (.+): ([\d.,]+ [KMGT]?B)\. The programs are installed: you can delete the files from File Explorer\.$/,
      "$1 file di installazione più vecchi di $2 giorni in $3: $4. I programmi sono installati: puoi eliminare i file da Esplora file."],
    [/^([\d.,]+ [KMGT]?B) of temporary files and caches can be recovered\.$/, "Si possono recuperare $1 di file temporanei e cache."],
    [/^([\d.,]+ [KMGT]?B) to free$/, "$1 da liberare"],
    [/^(\d+) preinstalled extras you can remove safely$/, "$1 extra preinstallati che puoi togliere senza rischi"],
    [/^: (\d+) programs with none of these problems\. Keep them updated from the Updates tab\.$/, ": $1 programmi senza nessuno di questi problemi. Tienili aggiornati dalla scheda Aggiornamenti."],
    [/^(\d+) non-essential services are enabled: (.+)\.$/, "$1 servizi non essenziali sono attivi: $2."],
    [/^(\d+) services can be turned off or set to Manual without losing anything: (.+)\.$/, "$1 servizi si possono spegnere o mettere su Manuale senza perdere nulla: $2."],
    [/^(\d+) updaters, helpers or other programs' services start with Windows\. Open Services and confirm the ones you do not need\.$/,
      "$1 servizi di aggiornamento, helper o altri programmi partono con Windows. Apri Servizi e conferma quelli che non ti servono."],
    [/^(\d+) can be turned off without losing anything; (\d+) need your confirmation, one by one\.$/, "$1 si possono spegnere senza perdere nulla; per $2 serve la tua conferma, uno per uno."],
    [/^(\d+) more need your confirmation$/, "per altri $1 serve la tua conferma"], [/^(\d+) to confirm one by one$/, "$1 da confermare uno per uno"],
    [/^(.+) Needed by: (.+)\.$/, function (m, testo, chi) { return (translate(testo) || testo) + " Serve a: " + chi + "."; }], [/^Needed by: (.+)$/, "Serve a: $1"],
    [/^Not changed, their program protects them: (.+)$/, "Non modificati, il loro programma li protegge: $1"], [/^Still running: (.+)$/, "Ancora in esecuzione: $1"],
    [/^(\d+) processes closed, (\d+) MB freed\.$/, "$1 processi chiusi, $2 MB liberati."], [/^Close (\d+) program\(s\)$/, "Chiudi $1 programmi"],
    [/^(\d+) MB of memory$/, "$1 MB di memoria"], [/^(\d+) processes$/, "$1 processi"],
    [/^(\d+) checks on what slows a PC down:\s*$/, "$1 controlli su ciò che rallenta un PC:"], [/^(\d+) can be improved\.$/, "$1 si possono migliorare."],
    [/^1 program without a window, (\d+) MB of memory\.$/, "1 programma senza finestre, $1 MB di memoria."],
    [/^(\d+) programs without a window, (\d+) MB of memory\.$/, "$1 programmi senza finestre, $2 MB di memoria."],
    [/^1 service does nothing useful here\.$/, "1 servizio non fa nulla di utile qui."], [/^1 service only you can judge\.$/, "1 servizio che puoi giudicare solo tu."],
    [/^(\d+) MB in programs only you can judge\.$/, "$1 MB in programmi che puoi giudicare solo tu."],
    [/^(\d+) services do nothing useful here\.$/, "$1 servizi non fanno nulla di utile qui."], [/^(\d+) services only you can judge\.$/, "$1 servizi che puoi giudicare solo tu."],
    [/^(\d+) programs that are not essential start with Windows\.$/, "Con Windows partono $1 programmi non essenziali."],
    [/^(\d+) GB free\. Scan Cleanup to know how much can be freed\.$/, "$1 GB liberi. Analizza Pulizia per sapere quanto se ne può liberare."],
    [/^Only (\d+) GB free \((\d+)%\)\.$/, "Solo $1 GB liberi ($2%)."], [/^(\d+) GB free: enough\.$/, "$1 GB liberi: bastano."],
    [/^(\d+) GB free, ([\d.]+) GB of temporary files to remove\.$/, "$1 GB liberi, $2 GB di file temporanei da rimuovere."],
    [/^The power plan stops the processor at (\d+)% of its speed\.$/, "Il profilo energetico ferma il processore al $1% della velocità."],
    [/^(\d+) found by the analysis of this PC$/, "$1 trovati dall'analisi di questo PC"],
    [/^(\d+) services analysed, (\d+) from other makers\.\s*$/, "$1 servizi analizzati, $2 di altri produttori. "],
    [/^(\d+) can be changed without losing anything \(ticked\); (\d+) are worth a look before changing them\.$/, "$1 si possono modificare senza perdere nulla (spuntati); $2 meritano un controllo prima di cambiarli."],
    [/^Change (\d+) service\(s\)$/, "Modifica $1 servizi"], [/^(\d+) service\(s\) changed\.$/, "$1 servizi modificati."],
    [/^Uses (\d+) MB of memory from the start of Windows\.$/, "Usa $1 MB di memoria dall'avvio di Windows."],
    [/^(.+) This PC is managed by a company: check with IT first\.$/, function (m, testo) { return (translate(testo) || testo) + " Questo PC è gestito da un'azienda: chiedi prima all'IT."; }],
    [/^Runs from a folder any program can write to \((.+)\): check what it is\.$/, "Parte da una cartella in cui qualsiasi programma può scrivere ($1): controlla cos'è."],
    [/^(\d+) protected services \((.+)\) are never modified\.$/, "$1 servizi protetti ($2) non vengono mai modificati."],
    [/^(\d+) scripts and the stylesheet are present$/, "$1 script e il foglio di stile sono presenti"],
    [/^Rules of (.+) \(built in\): (\d+) end-of-support products and (\d+) minimum safe versions\.$/, "Regole del $1 (incluse): $2 prodotti a fine supporto e $3 versioni minime sicure."],
    [/^Dependencies and environment verified at start-up · (.+)$/, "Dipendenze e ambiente verificati all'avvio · $1"],
    [/^Removing them frees about ([\d.,]+ [KMGT]?B) and leaves fewer programs to keep updated\.$/, "Toglierli libera circa $1 e lascia meno programmi da aggiornare."],
    [/^Live, every (\d+) s$/, "In tempo reale, ogni $1 s"],
    [/^Every (\d+) s$/, "Ogni $1 s"],
    [/^Disks alert (\d+) °C lower\. The Hardware page warns once every (\d+) minutes per sensor\.$/, "Per i dischi l'avviso scatta $1 °C prima. La pagina Hardware avvisa una volta ogni $2 minuti per sensore."],
    [/^Controlled folder access of Defender: (On|Off)$/, function (m, v) { return "Accesso controllato alle cartelle di Defender: " + (v === "On" ? "attivo" : "spento"); }],
    [/^(\d+) PCs will move at their next contact\.$/, "$1 PC si sposteranno al prossimo contatto."],
    [/^(\d+) PCs moved\.$/, "$1 PC spostati."],
    [/^Restored: (\d+) PCs\.$/, "Ripristinato: $1 PC."],
    [/^(\d+)% free · (\d+)% after cleanup$/, "$1% libero · $2% dopo la pulizia"],
    [/^Drivers older than (\d+) years$/, "Driver più vecchi di $1 anni"],
    [/^Last (\d+) readings, from (.+) to (.+)$/, "Ultime $1 letture, da $2 a $3"],
    [/^(Full Maintenance|Executive Summary|Cleanup|System Integrity|Services|Performance|Storage|Network|Startup & Apps|Security|Updates & Drivers) report( · .+)?$/, function (m, a, pc) { return "Report " + (IT[a] || a) + (pc || ""); }],
    [/^Before \/ After report( · .+)?$/, function (m, pc) { return "Report Prima / Dopo" + (pc || ""); }],
    // 2.6: precise undo, router ports, Bluetooth sightings, Wi-Fi history.
    [/^Put back only the (\d+) registry values this fix changed$/, "Ripristina solo i $1 valori di registro modificati da questo fix"],
    [/^(\d+) of (\d+) values put back(?:; (\d+) could not be changed)?\.$/, function (m, a, b, c) {
      return a + " di " + b + " valori ripristinati" + (c ? "; " + c + " non modificabili" : "") + ".";
    }],
    [/^Undo (.+)$/, function (m, what) { return "Annulla " + (translate(what) || what); }],
    [/^(\d+) ports opened through UPnP, (\d+) worth closing\.$/, "$1 porte aperte tramite UPnP, $2 da chiudere."],
    [/^No router answered with a port mapping service: UPnP looks off on the router \(good\)\. Only other devices answered: (.+)\.$/,
      "Nessun router ha risposto con il servizio di inoltro delle porte: UPnP sembra spento sul router (bene). Hanno risposto solo altri dispositivi: $1."],
    [/^scanned ([A-Z][a-z]{2} \d{1,2}, \d{4}.*)$/, function (m, when) { return "scansione del " + (translate(when) || when); }],
    [/^(\d+) scans$/, "$1 scansioni"], [/^over (\d+) min$/, "in $1 min"], [/^(\d+) samples so far\.$/, "$1 rilevazioni finora."],
    [/^average signal (.+)$/, "segnale medio $1"],
    // The Toolbox counters and the per-tool labels ("Select Flush DNS", "Schedule Flush DNS").
    [/^(\d+) of (\d+) tools$/, "$1 di $2 strumenti"], [/^(\d+) tools$/, "$1 strumenti"], [/^(\d+) areas$/, "$1 aree"],
    [/^(\d+) safe, the others ask first$/, "$1 sicuri, gli altri chiedono prima"], [/^(\d+) read-only reports in the current view$/, "$1 report in sola lettura nella vista corrente"],
    [/^(\d+) tools: (\d+) fixes and (\d+) read-only reports$/, "$1 strumenti: $2 fix e $3 report in sola lettura"],
    [/^(\d+) selected$/, "$1 selezionati"], [/^(\d+) ask first$/, "$1 chiedono prima"],
    [/^(\d+) tools, in a safe order\. It appears in Playbooks › My playbooks\.$/, "$1 strumenti, in un ordine sicuro. Compare in Sequenze › Le mie sequenze."],
    [/^(Select|Schedule|Run) (.+)$/, function (m, verb, what) {
      var t = translate(what);
      return t == null ? m : { Select: "Seleziona ", Schedule: "Pianifica ", Run: "Esegui " }[verb] + t;
    }],
    [/^All of (.+)$/, function (m, what) { var t = translate(what); return t == null ? m : "Tutto in " + t; }],
    [/^(Open|More in|Hide the pages of) (.+)$/, function (m, verb, what) {
      var t = translate(what);
      return t == null ? m : { "Open": "Apri ", "More in": "Altro in ", "Hide the pages of": "Nascondi le pagine di " }[verb] + t;
    }],
    [/^Run (.+) again$/, function (m, what) { var t = translate(what); return t == null ? m : "Esegui di nuovo " + t; }],
    // The advice of the scans, whose reasons carry a figure or a name (2.27). tests/test_v227.py fills in every one of them.
    [/^([\d.,]+ \w+) of temporary files and caches can be recovered\.$/, "Si possono recuperare $1 di file temporanei e cache."],
    [/^The Recycle Bin holds ([\d.,]+ \w+)\.$/, "Il Cestino contiene $1."],
    [/^Crash dumps use ([\d.,]+ \w+)\. Keep them only if a crash is being investigated\.$/, "I dump degli arresti anomali occupano $1. Tienili solo se stai cercando la causa di un arresto."],
    [/^([\d.,]+)% free \((.+) GB\)\.$/, "$1% libero ($2 GB)."], [/^([\d.,]+)% free\. Review the largest folders and files below\.$/, "$1% libero. Guarda qui sotto le cartelle e i file più grandi."],
    [/^Free up space on drive (\w+):$/, "Libera spazio sull'unità $1:"], [/^Drive (\w+): is almost full$/, "L'unità $1: è quasi piena"], [/^Drive (\w+): is getting full$/, "L'unità $1: si sta riempiendo"],
    [/^Replace or back up (.+)$/, "Sostituisci $1 o fanne una copia"], [/^Plan the replacement of (.+)$/, "Prevedi la sostituzione di $1"], [/^Check (.+) for bad sectors$/, "Cerca settori danneggiati su $1"],
    [/^Disk health is reported as (.+)\.$/, "Lo stato di salute indicato dal disco è $1."], [/^SSD wear is at ([\d.,]+)%\.$/, "L'usura dell'SSD è al $1%."],
    [/^(\d+) uncorrected read errors\.$/, function (m, n) { return n === "1" ? "Un errore di lettura non corretto." : n + " errori di lettura non corretti."; }],
    [/^(\d+) WHEA hardware errors in the last 30 days \(CPU, RAM or PCIe\)\.$/, function (m, n) { return (n === "1" ? "Un errore hardware WHEA" : n + " errori hardware WHEA") + " negli ultimi 30 giorni (CPU, RAM o PCIe)."; }],
    [/^Signatures are (\d+) days old\.$/, function (m, n) { return n === "1" ? "Le firme sono di ieri." : "Le firme hanno " + n + " giorni."; }],
    [/^(\d+) errors in 7 days; most from (.+) \((\d+)\)\.$/, "$1 errori in 7 giorni; la maggior parte da $2 ($3)."],
    [/^(\d+) services can be turned off or set to Manual without losing anything: (.+)$/, function (m, n, x) { return (n === "1" ? "Un servizio si può" : n + " servizi si possono") + " disattivare o impostare su Manuale senza perdere niente: " + x; }],
    [/^(\d+) non-essential services are enabled: (.+)$/, function (m, n, x) { return (n === "1" ? "Un servizio non essenziale è attivo: " : n + " servizi non essenziali sono attivi: ") + x; }],
    [/^Commit charge at ([\d.,]+)% of the limit\. Enlarge the page file or close applications\.$/, "La memoria impegnata è al $1% del limite. Aumenta il file di paging o chiudi qualche programma."],
    [/^Running for ([\d.,]+) days without a restart\.$/, function (m, n) { return "Acceso da " + (n === "1" ? "un giorno" : n + " giorni") + " senza un riavvio."; }],
    [/^The battery holds ([\d.,]+)% of its design capacity\.$/, "La batteria tiene il $1% della capacità di fabbrica."],
    [/^Windows Error Reporting keeps ([\d.,]+ \w+) of reports\.$/, "Segnalazione errori di Windows conserva $1 di segnalazioni."], [/^The thumbnail cache uses ([\d.,]+ \w+)\.$/, "La cache delle anteprime occupa $1."],
    [/^Windows\.old uses ([\d.,]+ \w+)\. Remove it with Disk Cleanup › Clean up system files once the upgrade is confirmed\.$/, "Windows.old occupa $1. Quando sei sicuro dell'aggiornamento, eliminalo con Pulizia disco › Pulizia file di sistema."],
    [/^Restore points use ([\d.,]+) GB on (\w+):\.$/, "I punti di ripristino occupano $1 GB su $2:."],
    [/^Packet loss towards (.+)$/, "Pacchetti persi verso $1"], [/^(\d+) of (\d+) packets lost\.$/, "$1 pacchetti persi su $2."],
    [/^(\d+) of (\d+) packets lost: the problem is on the local network \(cable, Wi-Fi, router\)\.$/, "$1 pacchetti persi su $2: il problema è nella rete locale (cavo, Wi-Fi, router)."],
    [/^Average ([\d.,]+) ms towards (.+)\.$/, "Media di $1 ms verso $2."], [/^Jitter of ([\d.,]+) ms: calls and games will stutter\.$/, "Variazione di $1 ms: chiamate e giochi andranno a scatti."],
    [/^DNS lookups take ([\d.,]+) ms\.$/, "Le ricerche DNS durano $1 ms."],
    [/^Traffic goes through (.+)\. Check it is expected \(malware often sets one\)\.$/, function (m, x) { return "Il traffico passa da " + (x === "a proxy" ? "un proxy" : x) + ". Controlla che sia voluto (spesso lo imposta un malware)."; }],
    [/^(\d+) custom entries, e\.g\. (.+)\.$/, function (m, n, x) { return (n === "1" ? "Una voce aggiunta: " : n + " voci aggiunte, per esempio ") + x + "."; }],
    [/^Slow link on (.+)$/, "Collegamento lento su $1"], [/^The adapter links at (.+)\.$/, "La scheda è collegata a $1."],
    [/^(\d+) programs start with Windows\. Optimize startup turns off the non-essential ones\.$/, "$1 programmi partono con Windows. Ottimizza avvio disattiva quelli non essenziali."],
    [/^(\d+) non-Microsoft scheduled tasks are registered\.$/, "Ci sono $1 attività pianificate non di Microsoft."],
    [/^Last quick scan (\d+) days ago\.$/, function (m, n) { return "Ultima analisi rapida " + (n === "1" ? "ieri." : n + " giorni fa."); }], [/^Firewall off on: (.+)\.$/, "Firewall spento su: $1."],
    [/^(\d+) accounts are local administrators: (.+)\.$/, "$1 account sono amministratori di questo PC: $2."],
    [/^(\d+) updates are waiting, (\d+) critical or important\.$/, function (m, a, b) { return (a === "1" ? "Un aggiornamento in attesa" : a + " aggiornamenti in attesa") + ", " + (b === "1" ? "uno critico o importante." : b + " critici o importanti."); }],
    [/^(\d+) devices report an error: (.+)\. Check Device Manager\.$/, function (m, n, x) { return (n === "1" ? "Un dispositivo segnala un errore: " : n + " dispositivi segnalano un errore: ") + x + ". Guarda in Gestione dispositivi."; }],
    // Numbers in the middle of page texts (2.7).
    [/^(.+) score: (\d+) of 100$/, function (m, what, n) { var t = translate(what); return t == null ? m : "Punteggio " + t + ": " + n + " su 100"; }],
    [/^Overall health: (\d+) of 100$/, "Salute generale: $1 su 100"],
    [/^(\d+) fixes match what this PC shows now: run them in this order\.$/, "$1 fix corrispondono a ciò che mostra ora questo PC: eseguili in questo ordine."],
    [/^(\d+) ports opened through UPnP, (\d+) worth closing\.$/, "$1 porte aperte tramite UPnP, $2 da chiudere."],
    [/^Only minor improvements are suggested\. (\d+) of (\d+) areas assessed\.$/, "Sono suggeriti solo piccoli miglioramenti. $1 aree valutate su $2."],
    [/^Some areas have issues worth fixing during this visit\. (\d+) of (\d+) areas assessed\.$/, "Alcune aree hanno problemi da risolvere in questa visita. $1 aree valutate su $2."],
    [/^Several areas have significant problems\. (\d+) of (\d+) areas assessed\.$/, "Diverse aree hanno problemi importanti. $1 aree valutate su $2."],
    [/^(\d+) of (\d+) assessed ·$/, "$1 su $2 valutate ·"], [/^([\d.,]+) of ([\d.,]+) GB in use$/, "$1 di $2 GB in uso"],
    [/^([\d.,]+) of ([\d.,]+) GB · commit (\d+)%$/, "$1 di $2 GB · impegnata $3%"], [/^In (.+) · Out (.+)$/, "In entrata $1 · In uscita $2"],
    [/^across (\d+) areas\. (\d+) improvement\(s\) are recommended(;.*|\.)$/, function (m, a, n, r) { return "su " + a + " aree. " + (n === "1" ? "1 miglioramento consigliato" : n + " miglioramenti consigliati") + (r === "." ? "." : "; l'area che ha più bisogno di attenzione è"); }],
    [/^(\d+) pages$/, "$1 pagine"], [/^Weakest: ([^\d]+)$/, function (m, a) { return "Punto debole: " + (translate(a) || a); }], [/^Top improvements in (.+)$/, function (m, a) { return "Miglioramenti principali: " + (translate(a) || a); }],
    [/^(Scanned .+|Not scanned yet) · (\d+) improvements?$/, function (m, a, n) { return (translate(a) || a) + " · " + n + (n === "1" ? " miglioramento" : " miglioramenti"); }],
    [/^View all (\d+)$/, "Vedi tutti ($1)"], [/^Open the (\d+) improvement\(s\) of this area$/, "Apri i $1 miglioramenti di quest'area"],
    [/^Show dismissed and snoozed \((\d+)\)$/, "Mostra nascosti e rinviati ($1)"], [/^Last quick scan (\d+) days ago$/, "Ultima analisi rapida $1 giorni fa"],
    [/^(\d+) stability events in the last 30 days\.$/, "$1 eventi di stabilità negli ultimi 30 giorni."], [/^(\d+) actions recorded on this device\.$/, "$1 azioni registrate su questo dispositivo."],
    [/^(\d+) updates are waiting\.$/, "$1 aggiornamenti in attesa."], [/^(\d+) programs start with Windows\. Turn off the ones you do not need in the list below\.$/,
      "$1 programmi partono con Windows. Disattiva quelli che non ti servono nell'elenco qui sotto."],
    [/^(\d+) programs start with Windows\. Disable unneeded ones in Task Manager > Startup apps\.$/, "$1 programmi partono con Windows. Disattiva quelli superflui in Gestione attività > App di avvio."],
    [/^Drive C: has (\d+)% free: the component store can usually shrink by several GB\.$/, "L'unità C: ha il $1% libero: di solito l'archivio componenti può ridursi di diversi GB."],
    [/^Browser caches use (.+)\.$/, "Le cache dei browser occupano $1."], [/^hiberfil\.sys uses (.+) on this desktop PC\.$/, "hiberfil.sys occupa $1 su questo PC desktop."],
    [/^The firmware is (\d+) years old\.$/, "Il firmware ha $1 anni."], [/^Not updated since (\d{4}): check whether a newer version exists\.$/, "Non aggiornato dal $1: controlla se esiste una versione più recente."],
    [/^(\d+) third-party drivers are older than 3 years \(e\.g\. (.+)\)\.$/, "$1 driver di terze parti hanno più di 3 anni (es. $2)."],
    [/^(\d+) PCs of the network · (\d+) reachable$/, "$1 PC della rete · $2 raggiungibili"], [/^(\d+) of (\d+) others reachable$/, "$1 di $2 altri raggiungibili"],
    [/^(.+) \(this PC\)$/, "$1 (questo PC)"], [/^At every startup, after (\d+) min$/, "A ogni avvio, dopo $1 min"], [/^At every sign-in, after (\d+) min$/, "A ogni accesso, dopo $1 min"],
    [/^Peak in view (\d+)%$/, "Picco nella vista $1%"], [/^In use: (.+)$/, "In uso: $1"], [/^Not used: (.+)$/, "Non usati: $1"], [/^of (\d+) installed$/, "su $1 installati"],
    [/^(\d+) safe, no confirmation$/, "$1 sicuri, senza conferma"], [/^(\d+) not readable$/, "$1 non leggibili"], [/^(\d+) run\(s\), (\d+) scan\(s\)$/, "$1 esecuzioni, $2 scansioni"],
    [/^(\d+) service\(s\) in the restore backup$/, "$1 servizi nel backup di ripristino"], [/^(\d+) cleanup run\(s\)$/, "$1 pulizie eseguite"],
    [/^(\d+) actions between the two dates · (.+) freed\.$/, "$1 azioni tra le due date · $2 liberati."], [/^Nothing planned in the next 7 days\.$/, "Nulla in programma nei prossimi 7 giorni."],
    [/^Hide it for 7 days, then show it again$/, "Nascondilo per 7 giorni, poi mostralo di nuovo"],
    [/^Updated (.+) · oldest area scan (.+)$/, function (m, a, b) { return "Aggiornato " + a + " · scansione più vecchia " + (translate(b) || b); }],
    [/^Last check (.+) · baseline from (.+)$/, function (m, a, b) { return "Ultimo controllo " + (translate(a) || a) + " · riferimento del " + (translate(b) || b); }],
    [/^last reading (.+)$/, function (m, a) { return "ultima rilevazione " + (translate(a) || a); }], [/^since (.+)$/, function (m, a) { return "dal " + (translate(a) || a); }],
    [/^Last run (.+)$/, function (m, a) { return "Ultima esecuzione " + (translate(a) || a); }],
    [/^(\d+):00 · signal (.+) · (\d+) samples · (.+) networks on the same channel$/, "$1:00 · segnale $2 · $3 rilevazioni · $4 reti sullo stesso canale"],
    [/^(\d+) devices compared with (\d+) vulnerabilities · CISA catalog (.*)$/, "$1 dispositivi confrontati con $2 vulnerabilità · catalogo CISA $3"],
    [/^(\d+) daily readings since (.+)$/, function (m, n, a) { return n + " rilevazioni giornaliere dal " + (translate(a) || a); }],
    [/^(.+) \(preview: nothing changed\)$/, function (m, what) { return (translate(what) || what) + " (anteprima: nulla è cambiato)"; }],
    [/^Restart in (\d+) minute\(s\)$/, "Riavvio tra $1 minuti"], [/^Shut down in (\d+) minute\(s\)$/, "Arresto tra $1 minuti"],
    [/^Clear the (.+) cache$/, "Svuota la cache di $1"], [/^Start the uninstaller of (.+)$/, "Avvia il programma di disinstallazione di $1"],
    [/^Remove (.+) \(preview: nothing changed\)$/, function (m, what) { return "Rimuovi " + what + " (anteprima: nulla è cambiato)"; }],
    // The interface choices of the network scanner: "Wi-Fi · 192.168.1.0/24 · gateway 192.168.1.1 (active)".
    [/^(?=.*(?:\(active\)$| · no gateway| · connected to | · not connected| · off$))(.*)$/, function (m, all) {
      return all.replace(/ \(active\)$/, " (attiva)").replace(" · no gateway", " · senza gateway").replace(" · connected to a network", " · connessa a una rete")
        .replace(" · connected to ", " · connessa a ").replace(" · not connected", " · non connessa").replace(/ · off$/, " · spento");
    }],
    [/^(\d+) days ago$/, "$1 giorni fa"], [/^(\d+) months ago$/, "$1 mesi fa"], [/^(\d+) min ago$/, "$1 min fa"], [/^(\d+) h ago$/, "$1 h fa"],
    [/^(\d+) programs and (\d+) Store apps · scanned (.+)$/, "$1 programmi e $2 app dello Store · scansione $3"],
    [/^(\d+) Store apps · (.+) reported$/, "$1 app dello Store · $2 dichiarati"], [/^(\d+) browsers$/, "$1 browser"],
    [/^(\d+) unsafe programs?$/, "$1 programmi insicuri"], [/^(\d+) programs? not used for months$/, "$1 programmi non usati da mesi"],
    [/^(\d+) preinstalled Store apps?$/, "$1 app dello Store preinstallate"], [/^(\d+) leftover entr(?:y|ies)$/, "$1 voci rimaste"],
    [/^Oldest area scan: (.+)$/, function (m, when) { return "Scansione più vecchia: " + (translate(when) || when); }],
    [/^v([\d.]+) · (\d+) tools$/, "v$1 · $2 strumenti"],
    [/^Preview mode: the (uninstall|removal|cleanup|update) was simulated, nothing changed\.$/, function (m, what) {
      return "Modalità anteprima: " + { uninstall: "la disinstallazione", removal: "la rimozione", cleanup: "la pulizia", update: "l'aggiornamento" }[what] +
        " è stata simulata, nulla è cambiato.";
    }],
    [/^(Uninstall|Remove|Undo|Leftovers of) (.+)$/, function (m, verb, what) {
      return { Uninstall: "Disinstalla ", Remove: "Rimuovi ", Undo: "Annulla ", "Leftovers of": "Residui di " }[verb] + what;
    }],
    [/^Protected by restore point #(\d+): History › Undo brings the PC back to it\.$/, "Protetto dal punto di ripristino n. $1: Cronologia › Annulla riporta il PC a quel momento."], [/^Health: (\d+) warnings$/, "Salute: $1 avvisi"], [/^Health: (\d+) failed$/, "Salute: $1 non superati"],
    [/^Health: all checks passed$/, "Salute: tutti i controlli superati"],
    [/^Last scan (.+)$/, function (m, when) { return "Ultima scansione " + (translate(when) || when); }], [/^(\d+) improvement\(s\)$/, "$1 miglioramenti"],
    [/^(\d+)–(\d+) of (\d+)(.*)$/, function (m, a, b, c, rest) { return a + "–" + b + " di " + c + rest.replace("filtered from", "filtrati da"); }],
    // 2.9 accounts, users and roles, settings
    [/^Test (email|telegram|webhook)$/, "Prova $1"],
    [/^(.+): (Reports \(read-only\)|Safe fixes|Moderate fixes|High-risk fixes)$/, function (m, a, l) { return (translate(a) || a) + ": " + (translate(l) || l); }],
    [/^User name (\S+) · role (.+) · (\d+) permissions$/, function (m, u, r, n) { return "Nome utente " + u + " · ruolo " + (translate(r) || r) + " · " + n + " permessi"; }],
    [/^Changed (.+?)( · expires (.+))?$/, function (m, a, e, b) { return "Cambiata " + (a === "never" ? "mai" : translate(a) || a) + (e ? " · scade " + (translate(b) || b) : ""); }],
    [/^Channels set up: (.+)$/, function (m, a) { return "Canali configurati: " + (a === "none" ? "nessuno" : a); }],
    [/^(\d+) users · (\d+) pages · (\d+) tool permissions · (\d+) in all$/, "$1 utenti · $2 pagine · $3 permessi sugli strumenti · $4 in tutto"],
    [/^(\d+) selected$/, "$1 selezionati"], [/^(\d+) of (\d+) entries$/, "$1 voci su $2"], [/^(\d+) permissions of (\d+)$/, "$1 permessi su $2"],
    [/^Only (.+)$/, function (m, a) { return "Solo " + (translate(a) || a); }], [/^(\d+) permissions in common\.$/, "$1 permessi in comune."],
    [/^Temporary password of (.+)$/, "Password temporanea di $1"], [/^(.+) \(cannot be changed\)$/, function (m, a) { return (translate(a) || a) + " (non modificabile)"; }],
    [/^(Copy|Delete|Edit|Members of|Reset) (.+)$/, function (m, v, a) {
      var t = { "Copy": "Copia", "Delete": "Elimina", "Edit": "Modifica", "Members of": "Membri di", "Reset": "Ripristina" }[v];
      return t + " " + (translate(a) || a); }],
    [/^(\d+) users have this role: they move to$/, "$1 utenti hanno questo ruolo: passano a"],
    [/^(\d+) created, (\d+) skipped\.$/, "$1 creati, $2 saltati."], [/^(\d+) users · (\d+) roles$/, "$1 utenti · $2 ruoli"],
    [/^(\d+) active$/, "$1 attivi"], [/^(\d+) locked by wrong passwords$/, "$1 bloccati per password sbagliate"], [/^of (\d+) users$/, "su $1 utenti"],
    [/^last 24 hours · (\d+) open sessions$/, "ultime 24 ore · $1 sessioni aperte"],
    [/^(\d+) done(?:, (\d+) not changed: (.+)|\.)$/, function (m, n, k, e) { return n + " fatti" + (k ? ", " + k + " non modificati: " + (translate(e) || e) : "."); }],
    [/^Accounts are on: you are signed in as (.+)\.$/, "Account attivi: hai effettuato l'accesso come $1."], [/^Bot: (.+)$/, "Bot: $1"],
    [/^Not sent: quiet hours$/, "Non inviato: ore di silenzio"], [/^Restored: (.+)\.$/, "Ripristinato: $1."], [/^(\d+) other sessions signed out\.$/, "$1 altre sessioni chiuse."],
    [/^Your role does not allow this \((.+)\)\.$/, "Il tuo ruolo non lo consente ($1)."],
    [/^Your role does not allow running: (.+)\.$/, function (m, a) { return "Il tuo ruolo non consente di eseguire: " + a.split(", ").map(function (x) { return translate(x) || x; }).join(", ") + "."; }],
    [/^The (new )?password does not follow the rules: (.+)\.$/, function (m, n, a) {
      var parti = a.split(/, (?=at least|without|different)/).map(function (x) {
        return x.replace(/^at least (\d+) characters$/, "almeno $1 caratteri").replace(/^at least (\d+) of lowercase, uppercase, digits, symbols$/, "almeno $1 tra minuscole, maiuscole, cifre, simboli")
          .replace(/^without the user name$/, "senza il nome utente").replace(/^different from your last passwords$/, "diversa dalle ultime password");
      });
      return (n ? "La nuova password non rispetta le regole: " : "La password non rispetta le regole: ") + parti.join(", ") + ".";
    }],
    [/^Too many wrong passwords: try again after (\d\d:\d\d)\.$/, "Troppe password sbagliate: riprova dopo le $1."],
    [/^At least (\d+) characters and (\d+) of: lowercase, uppercase, digits, symbols\.$/, "Almeno $1 caratteri e $2 tra: minuscole, maiuscole, cifre, simboli."],
    [/^Type the name of this PC \((.+)\) to confirm$/, "Scrivi il nome di questo PC ($1) per confermare"],
    [/^Type the name of this PC \((.+)\) to confirm high-risk tools\.$/, "Scrivi il nome di questo PC ($1) per confermare gli strumenti ad alto rischio."],
    // 2.8 cards
    [/^(.+) \((report|fix)\)$/, function (m, a, k) { var t = translate(a); return t == null ? m : t + (k === "report" ? " (rapporto)" : " (correzione)"); }],
    [/^(\d+) blue screens, (\d+) in the last 30 days$/, "$1 schermate blu, $2 negli ultimi 30 giorni"],
    [/^Last ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) .+)$/, function (m, a) { return "Ultima " + (translate(a) || a); }],
    [/^(\d+) boots in (\d+) days$/, "$1 avvii in $2 giorni"],
    [/^(\d+) programs checked · (.+)$/, function (m, n, a) { return n + " programmi controllati · " + (translate(a) || a); }],
    [/^VirusTotal: (\d+) of (\d+) engines$/, "VirusTotal: $1 motori su $2"],
    [/^(\d+) unsigned programs installed in Program Files are not listed: common for small or older programs\.$/,
      "$1 programmi non firmati installati in Programmi non sono elencati: è normale per programmi piccoli o vecchi."],
    [/^Last sent (.+)$/, function (m, a) { return "Ultimo invio " + (translate(a) || a); }],
    [/^Last return: (.+) to (\S+), (\d+) changes( \(undone\))?$/, function (m, a, g, n, u) { return "Ultimo ritorno: " + (translate(a) || a) + " al " + g + ", " + n + " modifiche" + (u ? " (annullato)" : ""); }],
    [/^A pairing code is waiting until (.+)$/, function (m, a) { return "Un codice di abbinamento è valido fino a " + (translate(a) || a); }],
    [/^Reports read: (.+)$/, function (m, a) { return "Rapporti letti: " + a.split(", ").map(function (x) { return translate(x) || x; }).join(", "); }],
    [/^Back to (.+)$/, function (m, a) { return "Ritorno al " + (translate(a) || a); }],
    [/^(\d+) changes put back, (\d+) failed\.$/, "$1 modifiche ripristinate, $2 non riuscite."],
    [/^These changes bring the PC back to (.+)\. Untick what you want to keep\. A restore point is created first\.$/, function (m, a) {
      return "Queste modifiche riportano il PC al " + (translate(a) || a) + ". Togli la spunta a ciò che vuoi tenere. Prima viene creato un punto di ripristino."; }],
    [/^Remove the startup value (.+)$/, "Togli il valore di avvio $1"], [/^Put back the startup value (.+)$/, "Rimetti il valore di avvio $1"],
    [/^Move (.+) out of the startup folder \(to quarantine\)$/, "Sposta $1 fuori dalla cartella di avvio (in quarantena)"],
    [/^Disable the new service (.+)$/, "Disattiva il nuovo servizio $1"], [/^Disable the scheduled task (.+)$/, "Disattiva l'attività pianificata $1"],
    [/^Remove the hosts line (.+)$/, "Togli la riga del file hosts $1"], [/^Put back the hosts line (.+)$/, "Rimetti la riga del file hosts $1"],
    [/^Remove the antivirus exclusion (.+)$/, "Togli l'esclusione dell'antivirus $1"], [/^Put back the antivirus exclusion (.+)$/, "Rimetti l'esclusione dell'antivirus $1"],
    [/^Put back the start type of (.+) \((\w+)\)$/, "Rimetti il tipo di avvio di $1 ($2)"], [/^Put back the proxy setting (.+)$/, "Rimetti l'impostazione proxy $1"],
    [/^(.+) (\(HTTP \d+\))$/, function (m, a, code) { var t = translate(a); return t == null ? m : t + " " + code; }],  // api.js adds the code to an error
    [/^(\d+)\. (.+)$/, function (m, n, a) { var t = translate(a); return t == null ? m : n + ". " + t; }],
    // "Programs (90)", "Security (9)": translate the label, keep the count.
    [/^(.+?) \(([\d.,]+(?: [KMGT]?B)?)\)$/, function (m, label, n) { return IT[label] ? IT[label] + " (" + n + ")" : m; }],
    // "Last scan 5 days ago · 2 Nov": each part by itself, when nothing above knows the whole.
    [/^.+ · .+$/, function (m) {
      var known = false, out = m.split(" · ").map(function (p) { var t = translate(p); if (t != null) known = true; return t == null ? p : t; });
      return known ? out.join(" · ") : m;
    }],
    // "Label:" and "Label…": the same phrase with punctuation.
    [/^(.+?)([:…])$/, function (m, label, p) { return IT[label] ? IT[label] + p : m; }],
    [/^([^:]+): ([\d.,]+(?: [KMGT]?B| ms| GB)?(?: \([\d.,]+%\))?)$/, function (m, label, n) { return IT[label] ? IT[label] + ": " + n : m; }],  // bars and slices of a chart
    // Dates written by UI.formatDate ("Nov 03, 2026, 19:24").
    [/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2}), (\d{4})(.*)$/, function (m, mon, d, y, rest) { return d + " " + MONTHS[mon] + " " + y + rest; }]
  ];

  var SKIP = "pre, code, textarea, script, style, .cell-mono, .log, .notes-area, [data-no-i18n], .kbd";
  var ATTRS = ["title", "placeholder", "aria-label", "data-tip"];

  // 2.11: the browser check sets wmm.i18nAudit and reads I18N.misses(): the English text left untranslated on screen.
  var AUDIT = false, MISSES = {}, MADE = {};
  try { AUDIT = localStorage.getItem("wmm.i18nAudit") === "1"; } catch (e) { /* storage unavailable */ }
  function translate(text) {
    var core = text.trim();
    if (!core || core.length > 400 || !/[A-Za-z]/.test(core)) return null;
    var out = Object.prototype.hasOwnProperty.call(IT, core) ? IT[core] : null;
    for (var i = 0; out == null && i < RULES.length; i++) {
      if (!RULES[i][0].test(core)) continue;
      var t = core.replace(RULES[i][0], RULES[i][1]);
      if (t !== core) out = t;
    }
    if (AUDIT && out != null) MADE[out.trim()] = true;
    if (out == null && AUDIT && !MADE[core]) MISSES[core] = (MISSES[core] || 0) + 1;
    return out == null ? null : text.replace(core, out);
  }
  function skipped(el) { return !!(el && el.closest && el.closest(SKIP)); }
  function attrs(el) {
    ATTRS.forEach(function (a) {
      var v = el.getAttribute(a);
      var done = DONE.get(el);
      if (!v || done && done[a] === v) return;
      var t = translate(v);
      if (t != null && t !== v) { DONE.set(el, Object.assign(done || {}, { [a]: t })); el.setAttribute(a, t); }
    });
  }
  // Decimal comma, only for a number followed by its unit: versions, addresses and codes keep their dots.
  var DECIMAL = /(^|[^\d.,\w])([+-]?\d+)\.(\d{1,2})(?=\s?(?:%|°C|GB|MB|KB|TB|kB|ms|GHz|MHz|kWh|Mbps|Mb\/s|MB\/s|KB\/s|W|V|s|h)(?![\w])|\s(?:di|\/)\s\d)/g;
  function comma(s) { return lang !== "it" || s.indexOf(".") < 0 ? s : s.replace(DECIMAL, "$1$2,$3"); }
  // What was written here already: the observer sees that change too, and "Data" (from "Date") is an English word of its own.
  var DONE = new WeakMap();
  function text(node) {
    var before = node.nodeValue;
    if (DONE.get(node) === before) return;
    var t = translate(before);
    if (t == null) t = before;
    t = comma(t);
    if (t !== before) { if (AUDIT) MADE[t.trim()] = true; DONE.set(node, t); node.nodeValue = t; }
  }
  function translateNode(node) {
    if (node.nodeType === 3) { if (!skipped(node.parentNode)) text(node); return; }
    if (node.nodeType !== 1 || skipped(node)) return;
    attrs(node);
    var walker = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, null), n;
    while ((n = walker.nextNode())) {
      if (n.nodeType === 1) { if (!skipped(n)) attrs(n); } else if (!skipped(n.parentNode)) text(n);
    }
  }

  /* A whole HTML document (the customer report): same dictionary, same rules. */
  function translateHtml(html) {
    if (!active || !window.DOMParser) return html;
    var doc = new DOMParser().parseFromString(html, "text/html");
    translateNode(doc.body);
    var title = translate(doc.title || "");
    if (title) doc.title = title;
    doc.documentElement.setAttribute("lang", lang);
    return "<!doctype html>" + doc.documentElement.outerHTML;
  }

  /* 2.25: the simple names of the tools take the place of the technical ones (words225.js). In English there is nothing
     else to change: the table is only that, with the few phrases built around a name. */
  var simple = window.Words ? Words.table(lang) : {}, active = lang === "it" || Object.keys(simple).length > 0;
  if (lang === "it") Object.keys(simple).forEach(function (k) { Words.keep(k, IT[k]); IT[k] = simple[k]; });
  else {
    IT = simple;
    RULES = [[/^(Schedule|Select|Run playbook|Output|Last output): (.+)$/, function (m, what, name) { return what + ": " + (simple[name] || name); }],
      [/^(Select|Run|Schedule) (.+)$/, function (m, what, name) { return simple[name] ? what + " " + simple[name] : m; }]];
  }

  function start() {
    document.documentElement.setAttribute("lang", lang);
    if (!active) return;
    translateNode(document.body);
    new MutationObserver(function (list) {
      list.forEach(function (m) {
        if (m.type === "childList") m.addedNodes.forEach(translateNode); else translateNode(m.target);
      });
    }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  window.I18N = {
    lang: function () { return lang; },
    // 2.19: dates, times and numbers follow the language of the console, not the one of the browser.
    locale: function () {
      if (lang === "it") return "it-IT";
      var mine = (navigator.languages || [navigator.language || ""]).filter(function (l) { return /^en\b/i.test(l); })[0];
      return mine || "en-GB";
    },
    choice: function () { return pref || "auto"; },
    set: function (value) {
      try { localStorage.setItem("wmm.lang", JSON.stringify(value === "auto" ? null : value)); } catch (e) { /* storage unavailable */ }
      API.reload();
    },
    t: function (s) { return active ? (translate(s) || s) : s; },
    translateHtml: translateHtml,
    size: function () { return Object.keys(IT).length; },
    misses: function () { return Object.keys(MISSES); }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
