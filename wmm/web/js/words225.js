/* 2.25: simple words first. Every tool with a technical name has a plain one, in English and in Italian; i18n.js shows it
   wherever the technical name would be (pages, search, history, report). The technical name is one step away: with the
   pointer on the name, in the details of the tool, in the search, which finds both, and everywhere with
   Settings › Appearance › Show technical names. Keyed by the title in wmm/agent/actions.py; checked by tests/test_v225.py. */
(function () {
  "use strict";
  var PLAIN = {
    // cleanup
    "Obsolete Windows components": ["Remove old copies of Windows files", "Rimuovi le vecchie copie dei file di Windows"],
    "Delete crash dumps": ["Delete the files Windows saved after a crash", "Elimina i file salvati dopo un blocco di Windows"],
    "Clear GPU shader caches": ["Clear the temporary files of the graphics card", "Svuota i file temporanei della scheda grafica"],
    "Delete application crash dumps": ["Delete the files programs left after a crash", "Elimina i file lasciati dai programmi bloccati"],
    "Clear developer package caches": ["Clear the downloads of the programming tools", "Svuota i download degli strumenti di programmazione"],
    "Rebuild the font cache": ["Fix fonts that show wrong", "Correggi i caratteri che si vedono male"],
    "Windows Installer cache size": ["Space kept for repairing programs", "Spazio tenuto per riparare i programmi"],
    "Deep component cleanup (ResetBase)": ["Remove old copies of Windows files for good", "Rimuovi per sempre le vecchie copie dei file di Windows"],

    // integrity
    "Online disk check (C:)": ["Look for errors on the disk (C:)", "Cerca errori sul disco (C:)"],
    "SSD TRIM (C:)": ["Keep the SSD fast (C:)", "Mantieni veloce l'SSD (C:)"],
    "Repair Windows image (DISM)": ["Repair Windows from a good copy", "Ripara Windows da una copia sana"],
    "Repair system files (SFC)": ["Repair damaged Windows files", "Ripara i file di Windows danneggiati"],
    "Verify the WMI repository": ["Check the archive of the system information", "Controlla l'archivio delle informazioni di sistema"],
    "Repair the WMI repository": ["Repair the archive of the system information", "Ripara l'archivio delle informazioni di sistema"],
    "Reset Windows Update components": ["Fix updates that do not install", "Correggi gli aggiornamenti che non si installano"],
    "Check the Windows image (DISM scan)": ["Check whether Windows is damaged", "Controlla se Windows è danneggiato"],
    "Rebuild the icon cache": ["Fix icons that show wrong", "Correggi le icone che si vedono male"],
    "Online check of all drives": ["Look for errors on every disk", "Cerca errori su tutti i dischi"],
    "Verify system files (no repair)": ["Check the Windows files without repairing", "Controlla i file di Windows senza riparare"],
    "Analyze the component store": ["Space used by the copies of Windows files", "Spazio occupato dalle copie dei file di Windows"],
    "Boot configuration report": ["How this PC starts", "Come si avvia questo PC"],
    "Unsigned drivers": ["Drivers without a verified maker", "Driver senza un produttore verificato"],
    "Recovery environment status": ["Can this PC repair itself if it does not start?", "Il PC può ripararsi se non si avvia?"],
    "Turn on the recovery environment": ["Turn on the repair tools for a PC that does not start", "Attiva gli strumenti di riparazione per quando il PC non si avvia"],
    "Write small crash dumps": ["Save only a small file after a crash", "Salva solo un piccolo file dopo un blocco"],
    "Disk errors in the event log": ["Disk errors recorded by Windows", "Errori del disco registrati da Windows"],
    "Hardware errors (WHEA)": ["Hardware faults recorded by Windows", "Guasti dell'hardware registrati da Windows"],
    "Turn off Driver Verifier": ["Turn off the test mode of the drivers", "Disattiva la modalità di prova dei driver"],
    "Driver Verifier status": ["Is the test mode of the drivers on?", "La modalità di prova dei driver è attiva?"],
    "Event log sizes": ["Size of the Windows logs", "Dimensione dei registri di Windows"],
    "Reset local Group Policy": ["Remove the rules imposed on this PC", "Rimuovi le regole imposte a questo PC"],
    "Repair Windows Installer": ["Fix programs that do not install or uninstall", "Correggi i programmi che non si installano o disinstallano"],
    "Repair restore points and backups (VSS)": ["Fix restore points and backups that fail", "Correggi punti di ripristino e backup che falliscono"],

    // services
    "Restart the print spooler": ["Restart the printing service", "Riavvia il servizio di stampa"],
    "Set Windows Search indexing to manual": ["Prepare the file search only when needed", "Prepara la ricerca dei file solo quando serve"],
    "Stopped automatic services": ["Services that should be running and are not", "Servizi che dovrebbero essere attivi e non lo sono"],
    "Restart Windows Time": ["Restart the clock service", "Riavvia il servizio dell'orologio"],
    "Set SysMain (Superfetch) to manual": ["Do not load programs in advance", "Non caricare i programmi in anticipo"],
    "Restart Network Location Awareness": ["Let Windows recognize the network again", "Fai riconoscere di nuovo la rete a Windows"],
    "Restart Cryptographic Services": ["Restart the check of digital signatures", "Riavvia il controllo delle firme digitali"],
    "Delayed-start services": ["Services that start a little later", "Servizi che partono un po' dopo l'accensione"],
    "Rebuild the search index": ["Fix the file search", "Correggi la ricerca dei file"],
    "Restart Windows Hello": ["Restart the sign-in with face and fingerprint", "Riavvia l'accesso con volto e impronta"],

    // performance
    "High performance power plan": ["Prefer speed to saving energy", "Preferisci la velocità al risparmio di energia"],
    "Balanced power plan": ["Balance speed and energy", "Bilancia velocità ed energia"],
    "Ultimate Performance power plan": ["Maximum speed, highest use of energy", "Velocità massima, consumo più alto"],
    "Visual effects: best performance": ["Fewer visual effects, faster windows", "Meno effetti grafici, finestre più veloci"],
    "Visual effects: Windows default": ["Visual effects as Windows had them", "Effetti grafici come in origine"],
    "Turn off Fast Startup": ["Shut down completely every time", "Spegni il PC del tutto ogni volta"],
    "Turn on Fast Startup": ["Start faster after a shutdown", "Avvio più veloce dopo lo spegnimento"],
    "Free standby memory": ["Free the memory of programs already closed", "Libera la memoria dei programmi già chiusi"],
    "Restart Windows Explorer": ["Restart the desktop and the taskbar", "Riavvia il desktop e la barra delle applicazioni"],
    "Turn off USB selective suspend": ["Keep the USB devices always powered", "Tieni sempre alimentati i dispositivi USB"],
    "Handle and memory leaks": ["Programs that take more and more memory", "Programmi che occupano sempre più memoria"],
    "Page file usage": ["Disk space used as extra memory", "Spazio su disco usato come memoria aggiuntiva"],
    "Disk latency report": ["How quickly the disks answer", "Quanto sono pronti i dischi"],
    "Power plans report": ["Energy settings of this PC", "Impostazioni di energia di questo PC"],
    "Keep every CPU core awake": ["Keep the whole processor ready", "Tieni pronto tutto il processore"],
    "Keep the CPU at full clock (on AC)": ["Processor always at full speed (plugged in)", "Processore sempre alla massima velocità (con alimentatore)"],
    "Let the CPU slow down when idle": ["Let the processor rest when idle", "Lascia riposare il processore quando non serve"],
    "Aggressive turbo boost (on AC)": ["Processor faster under load (plugged in)", "Processore più veloce sotto sforzo (con alimentatore)"],
    "Turn off PCI Express power saving": ["Graphics card and fast disks at full power", "Scheda grafica e dischi veloci sempre a piena potenza"],
    "Turn on hardware-accelerated GPU scheduling": ["Let the graphics card organize its own work", "Lascia alla scheda grafica l'organizzazione del suo lavoro"],
    "Turn off network throttling": ["Do not slow the network while music plays", "Non rallentare la rete mentre suona la musica"],
    "Favor the app in the foreground": ["Give priority to the window you are using", "Dai la precedenza alla finestra che stai usando"],
    "Turn off search highlights": ["No pictures and news in the search box", "Niente immagini e notizie nella casella di ricerca"],
    "Restore prefetching": ["Get often used programs ready", "Prepara i programmi che usi spesso"],
    "Larger file system cache": ["Use more memory to open files faster", "Usa più memoria per aprire i file più in fretta"],
    "Turn off wake timers": ["Do not let programs wake the PC", "Impedisci ai programmi di svegliare il PC"],
    "Sleep study (laptops)": ["How the laptop rests when closed", "Come riposa il portatile quando è chiuso"],
    "Uptime and fast startup": ["How long the PC has been on", "Da quanto è acceso il PC"],
    "Rebuild performance counters": ["Fix wrong figures of processor and memory", "Correggi i valori sbagliati di processore e memoria"],
    "Reset power plans": ["Energy settings as Windows had them", "Impostazioni di energia come in origine"],
    "Fix screen flicker (MPO off)": ["Fix a flickering screen", "Correggi lo schermo che sfarfalla"],
    "Screen overlays back to default": ["Undo the fix of the flickering screen", "Annulla la correzione dello sfarfallio"],

    // storage
    "Clear Delivery Optimization cache": ["Delete the updates kept for other PCs", "Elimina gli aggiornamenti tenuti per altri PC"],
    "Reset the thumbnail cache": ["Fix the previews of pictures and videos", "Correggi le anteprime di foto e video"],
    "Turn on Storage Sense": ["Let Windows free space by itself", "Fai liberare spazio a Windows da solo"],
    "Storage Sense settings": ["What Windows cleans by itself", "Che cosa pulisce Windows da solo"],
    "Compress Windows (CompactOS)": ["Make Windows take less space", "Fai occupare meno spazio a Windows"],
    "Clear Internet Explorer / WinINet cache": ["Clear the old files of Internet Explorer", "Svuota i vecchi file di Internet Explorer"],
    "SMART failure prediction": ["Is a disk about to fail?", "Un disco sta per rompersi?"],
    "Volume report": ["Space on every drive", "Spazio su ogni unità"],
    "Check the dirty bit of every drive": ["Drives that ask for a check", "Unità che chiedono un controllo"],
    "Restore point storage report": ["Space used by the restore points", "Spazio occupato dai punti di ripristino"],
    "Rescan disks": ["Look for disks just connected", "Cerca i dischi appena collegati"],
    "TRIM every SSD": ["Keep every SSD fast", "Mantieni veloci tutti gli SSD"],
    "Defragment hard disks": ["Put the files of the hard disks in order", "Riordina i file sui dischi rigidi"],
    "Bring offline disks online": ["Show the disks Windows keeps hidden", "Mostra i dischi che Windows tiene nascosti"],
    "Turn off reserved storage": ["Take back the space kept for the updates", "Recupera lo spazio tenuto per gli aggiornamenti"],
    "Turn on reserved storage": ["Keep some space for the updates", "Tieni uno spazio per gli aggiornamenti"],
    "Let Windows manage the page file": ["Let Windows choose the extra memory on disk", "Lascia scegliere a Windows la memoria aggiuntiva su disco"],
    "Stop last-access time updates": ["Do not record when every file is opened", "Non registrare quando viene aperto ogni file"],
    "Page, swap and hibernation files": ["Large files Windows keeps for itself", "File grandi che Windows tiene per sé"],
    "TRIM status": ["Is the SSD kept fast?", "L'SSD viene mantenuto veloce?"],
    "Turn on TRIM": ["Let Windows keep the SSD fast", "Fai mantenere veloce l'SSD a Windows"],
    "Delete Windows.old": ["Delete the previous version of Windows", "Elimina la versione precedente di Windows"],

    // network
    "Public IP address": ["Address of your connection on the Internet", "Indirizzo della tua connessione su Internet"],
    "Flush DNS and ARP caches": ["Fix sites that do not open", "Correggi i siti che non si aprono"],
    "Optimize TCP settings": ["Improve the settings of the connection", "Migliora le impostazioni della connessione"],
    "Use Cloudflare DNS": ["Find the sites through Cloudflare", "Trova i siti tramite Cloudflare"],
    "Use Google DNS": ["Find the sites through Google", "Trova i siti tramite Google"],
    "Use Quad9 DNS": ["Find the sites through Quad9 (blocks dangerous ones)", "Trova i siti tramite Quad9 (blocca quelli pericolosi)"],
    "Use AdGuard DNS": ["Find the sites through AdGuard (blocks ads)", "Trova i siti tramite AdGuard (blocca la pubblicità)"],
    "Automatic DNS (DHCP)": ["Let the router choose how to find the sites", "Lascia scegliere al router come trovare i siti"],
    "Renew IP address": ["Ask the router for a new address", "Chiedi un nuovo indirizzo al router"],
    "Reset WinHTTP proxy": ["Connect without an intermediary", "Collegati senza intermediari"],
    "Restore the default hosts file": ["Remove the list of redirected sites", "Rimuovi l'elenco dei siti dirottati"],
    "Purge the NetBIOS name cache": ["Forget the old names of the PCs of the network", "Dimentica i vecchi nomi dei PC della rete"],
    "Full IP configuration": ["All the network settings", "Tutte le impostazioni di rete"],
    "Listening ports": ["Programs that accept connections", "Programmi che accettano collegamenti"],
    "Neighbour devices (ARP)": ["Devices seen on the network", "Dispositivi visti nella rete"],
    "Routing table": ["Which way the data takes", "Quale strada prendono i dati"],
    "DNS cache contents": ["Sites this PC looked for recently", "Siti cercati di recente da questo PC"],
    "Reset Winsock only": ["Repair the connections of the programs", "Ripara i collegamenti dei programmi"],
    "Proxy settings": ["Is there an intermediary on the connection?", "C'è un intermediario nella connessione?"],
    "Hosts file entries": ["Sites redirected on this PC", "Siti dirottati su questo PC"],
    "TCP settings": ["Settings of the connection", "Impostazioni della connessione"],
    "Restore TCP auto-tuning": ["Let Windows adjust the speed of the downloads", "Lascia regolare a Windows la velocità dei download"],
    "Clear the ARP cache": ["Forget the devices seen on the network", "Dimentica i dispositivi visti nella rete"],
    "Network profiles": ["Networks this PC knows", "Reti conosciute da questo PC"],
    "Mapped network drives": ["Folders of other PCs with a drive letter", "Cartelle di altri PC con una lettera di unità"],
    "Reset the TCP/IP stack": ["Network settings as Windows had them", "Impostazioni di rete come in origine"],
    "Prefer IPv4 over IPv6": ["Use the classic addresses first", "Usa prima gli indirizzi classici"],
    "IPv6 back to default": ["Undo the preference for the classic addresses", "Annulla la preferenza per gli indirizzi classici"],
    "DNS speed test": ["Which service finds the sites faster", "Quale servizio trova prima i siti"],
    "Addresses and DHCP lease": ["Address received from the router", "Indirizzo ricevuto dal router"],
    "Ports the router opened (UPnP)": ["What the router opened to the internet", "Che cosa ha aperto il router verso Internet"],
    "Network devices with known exploited vulnerabilities": ["Network devices that can be attacked", "Dispositivi di rete che possono essere attaccati"],

    // startup
    "Third-party scheduled tasks": ["Programs that start by themselves at a set time", "Programmi che partono da soli a orari fissi"],
    "Third-party automatic services": ["Services of other programs that start with Windows", "Servizi di altri programmi che partono con Windows"],
    "Stop Edge preloading": ["Do not load Edge before you open it", "Non caricare Edge prima che tu lo apra"],
    "Run keys report": ["Programs at the start: the list in the registry", "Programmi all'avvio: l'elenco nel registro"],
    "Startup folders report": ["Programs at the start: the folders", "Programmi all'avvio: le cartelle"],
    "Sign-in shell check": ["Did something take the place of the desktop?", "Qualcosa ha preso il posto del desktop?"],
    "WMI persistence check": ["Hidden programs that start by themselves", "Programmi nascosti che partono da soli"],
    "Program hijack check (IFEO)": ["Programs that open in place of others", "Programmi che si aprono al posto di altri"],

    // security
    "Microsoft Defender quick scan": ["Look for viruses (quick)", "Cerca virus (veloce)"],
    "Microsoft Defender full scan": ["Look for viruses in every file", "Cerca virus in tutti i file"],
    "Microsoft Defender offline scan": ["Look for viruses before Windows starts", "Cerca virus prima che parta Windows"],
    "Update antivirus signatures": ["Update the list of known viruses", "Aggiorna l'elenco dei virus conosciuti"],
    "Defender cloud protection": ["Recognize new viruses online", "Riconosci online i virus nuovi"],
    "Disable SMBv1": ["Turn off the old and unsafe file sharing", "Disattiva la vecchia condivisione dei file non sicura"],
    "Turn on SmartScreen": ["Warn before opening unknown programs", "Avvisa prima di aprire programmi sconosciuti"],
    "Disable AutoRun": ["Do not open USB drives by themselves", "Non aprire da sole le chiavette USB"],
    "Turn on User Account Control": ["Ask before a program changes the PC", "Chiedi conferma prima che un programma modifichi il PC"],
    "User Account Control level": ["When Windows asks before a change", "Quando Windows chiede conferma"],
    "Block potentially unwanted apps": ["Block programs with unwanted extras", "Blocca i programmi con aggiunte indesiderate"],
    "Block insecure guest file sharing": ["Block shared folders without a password", "Blocca le cartelle condivise senza password"],
    "Protect LSA credentials": ["Protect the passwords kept in memory", "Proteggi le password tenute in memoria"],
    "Disable LLMNR": ["Turn off an unsafe search for PCs on the network", "Disattiva una ricerca non sicura dei PC in rete"],
    "Reduce diagnostic data": ["Send less information to Microsoft", "Invia meno informazioni a Microsoft"],
    "Turn off the advertising ID": ["No personalized ads in the apps", "Niente pubblicità su misura nelle app"],
    "BitLocker status": ["Is the disk encrypted?", "Il disco è cifrato?"],
    "TPM status": ["Is the security chip working?", "Il chip di sicurezza funziona?"],
    "Secure Boot status": ["Is the start of the PC protected?", "L'avvio del PC è protetto?"],
    "Secure Boot certificates 2023": ["Is the protection of the start up to date?", "La protezione dell'avvio è aggiornata?"],
    "Local administrators": ["Who can change everything on this PC", "Chi può modificare tutto su questo PC"],
    "Turn on network protection": ["Block dangerous sites in every program", "Blocca i siti pericolosi in ogni programma"],
    "Controlled folder access (audit)": ["Record which programs change your folders", "Registra quali programmi modificano le tue cartelle"],
    "Automatic sign-in check": ["Does the PC open without a password?", "Il PC si apre senza password?"],
    "Log PowerShell scripts": ["Record the commands of the scripts", "Registra i comandi degli script"],
    "File sharing security (SMB)": ["Is file sharing safe?", "La condivisione dei file è sicura?"],
    "Core isolation (VBS, memory integrity)": ["Is the heart of Windows isolated?", "Il cuore di Windows è isolato?"],
    "Require NLA for Remote Desktop": ["Ask for the password before Remote Desktop opens", "Chiedi la password prima di aprire Desktop remoto"],
    "Safe PowerShell policy": ["Block downloaded scripts without a signature", "Blocca gli script scaricati senza firma"],
    "PowerShell execution policy": ["Which scripts can run", "Quali script possono partire"],
    "Unquoted service paths": ["Services an intruder could replace", "Servizi che un intruso potrebbe sostituire"],
    "Browser hijack check (policies)": ["Settings forced on the browsers", "Impostazioni imposte ai browser"],

    // updates
    "Update installed apps (winget)": ["Update the installed programs", "Aggiorna i programmi installati"],
    "Available app updates (winget)": ["Programs that can be updated", "Programmi che si possono aggiornare"],
    "Update programs with winget (with exceptions)": ["Update the programs, except the ones you exclude", "Aggiorna i programmi, tranne quelli che escludi"],
    "Repair winget": ["Fix the update of the programs", "Correggi l'aggiornamento dei programmi"],
    "Scan for hardware changes": ["Look for devices just connected", "Cerca i dispositivi appena collegati"],
    "Third-party drivers": ["Drivers not made by Microsoft", "Driver non di Microsoft"],
    ".NET and Visual C++ runtimes": ["Parts that other programs need", "Componenti che servono ad altri programmi"],
    "Update sharing (Delivery Optimization)": ["Does this PC share its updates with others?", "Il PC condivide gli aggiornamenti con altri?"],
    "Update pause and policies": ["Are the updates paused?", "Gli aggiornamenti sono in pausa?"],
    "BIOS age": ["Is the software of the motherboard old?", "Il software della scheda madre è vecchio?"],
    "Repair background downloads (BITS)": ["Fix downloads that stay stuck", "Correggi i download che restano fermi"],
    "Windows Update compliance": ["Are the updates in order?", "Gli aggiornamenti sono in regola?"]
  };
  /* What the pages say of themselves and the titles of the improvements (wmm/agent/advisor.py), in plain words too. */
  var PAGES = {
    "Delete old crash dumps": ["Delete what the old crashes left", "Elimina ciò che hanno lasciato i vecchi blocchi"],
    "Clean up obsolete Windows components": ["Delete old copies of Windows files", "Elimina le vecchie copie dei file di Windows"],
    "Consider a BIOS/UEFI update": ["The software of the motherboard may need an update", "Il software della scheda madre può avere bisogno di un aggiornamento"],
    "Repair the Windows image": ["Repair Windows with a good copy", "Ripara Windows con una copia sana"],
    "Verify system files": ["Check the files of Windows", "Controlla i file di Windows"],
    "Run SSD TRIM": ["Keep the SSD fast", "Mantieni veloce l'SSD"],
    "Virtual memory nearly exhausted": ["The memory is about to run out", "La memoria sta per finire"],
    "Leave the power saver plan": ["Do not save energy at the cost of speed", "Non risparmiare energia a scapito della velocità"],
    "Use the High performance power plan": ["Put speed before saving energy", "Metti la velocità prima del risparmio di energia"],
    "Enable a page file": ["Let Windows use some disk as extra memory", "Fai usare a Windows un po' di disco come memoria aggiuntiva"],
    "Review restore point storage": ["Look at the space of the restore points", "Guarda lo spazio dei punti di ripristino"],
    "High internet latency": ["Internet answers slowly", "Internet risponde lentamente"],
    "Name resolution fails": ["This PC does not find the sites", "Questo PC non trova i siti"],
    "Use a faster DNS server": ["Use a faster service to find the sites", "Usa un servizio più veloce per trovare i siti"],
    "A proxy server is configured": ["The connection goes through an intermediary", "La connessione passa da un intermediario"],
    "Review the hosts file": ["Some sites are redirected on this PC", "Alcuni siti sono dirottati su questo PC"],
    "Review third-party scheduled tasks": ["Look at the programs that start by themselves", "Guarda i programmi che partono da soli"],
    "Enable Secure Boot": ["Protect the start of the PC", "Proteggi l'avvio del PC"],
    "No TPM detected": ["The security chip is not on", "Il chip di sicurezza non è attivo"],
    "Encrypt the system drive": ["Encrypt the disk of Windows", "Cifra il disco di Windows"],
    "DISM, SFC, disk checks, crashes, reliability and the event log.": ["Repair Windows, check the disks, see the crashes and the errors.", "Ripara Windows, controlla i dischi, guarda i blocchi e gli errori."],
    "Defender, firewall, BitLocker, TPM, Secure Boot and hardening.": ["Antivirus, firewall, encrypted disk, protected start and safer settings.", "Antivirus, firewall, disco cifrato, avvio protetto e impostazioni più sicure."],
    "Adapters, latency, DNS, Wi-Fi and network repairs.": ["The connection: how it is, how fast it is, the Wi-Fi and the repairs.", "La connessione: come sta, quanto è veloce, il Wi-Fi e le riparazioni."],
    "Temporary files, caches, crash dumps and obsolete Windows components.": ["Temporary files, what the crashes left and old copies of Windows files.", "File temporanei, ciò che hanno lasciato i blocchi e vecchie copie dei file di Windows."],
    "Where the space goes, disk health, SMART and 30+ disk tools.": ["Where the space goes, how the disks are and 30+ tools for them.", "Dove va lo spazio, come stanno i dischi e oltre 30 strumenti per loro."],
    "Memory, CPU, power plans, visual effects and 80+ speed tools.": ["Memory, processor, energy, visual effects and 80+ tools for speed.", "Memoria, processore, energia, effetti grafici e oltre 80 strumenti per la velocità."],
    "Every component with its hardware IDs, driver search, live temperatures and fans.": ["Every part of the PC with its drivers, the temperatures and the fans.", "Ogni parte del PC con i suoi driver, le temperature e le ventole."]
  };

  var on = true, back = null, before = {};
  try { on = localStorage.getItem("wmm.techWords") !== "true"; } catch (e) { /* storage unavailable: simple words */ }
  function lang() { return window.I18N ? I18N.lang() : "en"; }
  function italian(title) { return before[title] || (window.I18N_TOOLS || {})[title] || title; }
  function technical(title) { return lang() === "it" ? italian(title) : title; }
  /* From what is on screen to the technical name, when the two differ. */
  function behind(text) {
    if (!on) return "";
    if (!back) {
      back = {};
      [PAGES, PLAIN].forEach(function (t) { Object.keys(t).forEach(function (k) { back[t[k][lang() === "it" ? 1 : 0]] = k; }); });
    }
    return Object.prototype.hasOwnProperty.call(back, text) ? technical(back[text]) : "";
  }

  window.Words = {
    plain: PLAIN, pages: PAGES,
    on: function () { return on; },
    /* What i18n.js adds to its dictionary: { technical title: plain name }, empty with the technical names. */
    table: function (language) {
      var out = {};
      if (on) [PLAIN, PAGES].forEach(function (t) { Object.keys(t).forEach(function (k) { out[k] = t[k][language === "it" ? 1 : 0]; }); });
      return out;
    },
    set: function (simple) {
      try { localStorage.setItem("wmm.techWords", JSON.stringify(!simple)); } catch (e) { /* storage unavailable */ }
      API.reload();
    },
    /* The Italian text a plain name takes the place of: kept by i18n.js, for the technical name on request. */
    keep: function (title, text) { if (text) before[title] = text; },
    /* The technical name behind the title of a tool, or "" when it is the one shown. */
    behind: function (title) { return on && Object.prototype.hasOwnProperty.call(PLAIN, title) ? technical(title) : ""; },
    /* Every name of a tool, for the searches. */
    all: function (title) { return [title, italian(title)].concat(Object.prototype.hasOwnProperty.call(PLAIN, title) ? PLAIN[title] : []).join(" "); }
  };

  /* The technical name, with the pointer on the plain one, with the keyboard on its button, or with a tap. */
  if (!on || !document.addEventListener) return;
  function named(el) {
    for (var i = 0; el && el.nodeType === 1 && i < 3; i++, el = el.parentElement) {
      var text = el.childElementCount > 3 ? "" : el.textContent.trim(), tech = text && text.length < 90 ? behind(text) : "";
      if (tech) return { el: el, tech: tech };
    }
    return null;
  }
  var timer = null;
  function offer(target, wait) {
    clearTimeout(timer);
    var hit = window.Clarity && target && target.closest && !target.closest(".gloss-tip") ? named(target) : null;
    if (hit) timer = setTimeout(function () { if (hit.el.isConnected) Clarity.tip(hit.el.getBoundingClientRect(), I18N.t("Technical name"), hit.tech); }, wait);
  }
  document.addEventListener("mousemove", function (e) { if (!e.buttons) offer(e.target, 350); else clearTimeout(timer); }, { passive: true });
  document.addEventListener("focusin", function (e) { if (e.target.matches && e.target.matches(":focus-visible")) offer(e.target, 350); });
  document.addEventListener("focusout", function () { clearTimeout(timer); if (window.Clarity) Clarity.hideTip(); });
})();
