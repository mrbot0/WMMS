/* 2.19 clarity: the outcome of a run in one sentence, "To do now" and "Since your last visit" on the dashboard, and the
   glossary: technical words are underlined with dots, resting on one explains it in plain words. The glossary never
   touches the text of the page: it finds the word under the pointer and draws the underline as a CSS highlight. */
(function () {
  "use strict";
  var esc = UI.esc;
  function it() { return window.I18N && I18N.lang() === "it"; }

  /* ---------- the outcome of a run in one sentence ---------- */
  var GOOD = { fixed: "fixed", applied: "applied", changed: "changed" };
  var ONE = {
    fixed: "Done: the problem is fixed.", applied: "Done: the change is in place.", changed: "Done: the setting changed.",
    already_ok: "Nothing to fix: it was already fine.", already_set: "Nothing to change: it was already set.", unchanged: "It ran, but nothing changed.",
    not_fixed: "It ran, but the problem is still there.", worse: "It made things worse.", nothing_freed: "There was nothing to free."
  };
  function sentence(r) {
    if (r.undone) return "Undone: the PC is back as before.";
    if (r.status === "preview") return "Preview: nothing was changed.";
    if (r.status === "skipped") return "Not needed on this PC.";
    if (r.status === "error") return "It did not work.";
    if (r.status === "warning") return "Finished, with something to check.";
    var v = r.verify && r.verify.verdict;
    if (r.bytes_freed > 1048576) return "Done: " + UI.formatBytes(r.bytes_freed) + " freed.";
    return ONE[v] || (r.status === "ok" ? "Done." : "");
  }
  function outcome(results) {
    if (results.length === 1) return sentence(results[0]);
    var n = { failed: 0, still: 0, fixed: 0, fine: 0, done: 0 }, freed = 0;
    results.forEach(function (r) {
      var v = r.verify && r.verify.verdict;
      freed += r.bytes_freed || 0;
      if (r.status === "error") n.failed++;
      else if (v === "not_fixed" || v === "worse") n.still++;
      else if (GOOD[v]) n.fixed++;
      else if (v === "already_ok" || v === "already_set" || v === "nothing_freed" || r.status === "skipped") n.fine++;
      else n.done++;
    });
    var parts = [];
    if (n.failed) parts.push(n.failed + " failed");
    if (n.still) parts.push(n.still + " did not solve the problem");
    if (n.fixed) parts.push(n.fixed + " fixed");
    if (n.done) parts.push(n.done + " completed");
    if (n.fine) parts.push(n.fine + " already fine");
    if (freed > 1048576) parts.push(UI.formatBytes(freed) + " freed");
    return (n.failed || n.still ? "Not everything worked: " : "All done: ") + parts.join(", ") + ".";
  }
  function good(results) { return !results.some(function (r) { return r.status === "error" || (r.verify && (r.verify.verdict === "not_fixed" || r.verify.verdict === "worse")); }); }

  /* ---------- undo from the message ---------- */
  function undoRuns(ids) {
    var left = ids.slice().reverse(), back = 0, errors = 0;
    return left.reduce(function (p, id) {
      return p.then(function () {
        return API.post("/history/runs/" + id + "/undo").then(function (r) { back += r.restored || 0; errors += (r.errors || []).length; }, function () { errors++; });
      });
    }, Promise.resolve()).then(function () {
      UI.toast(errors && !back ? "It could not be undone. See History." : errors ? "Undone in part. See History." : "Undone: the PC is back as before.", errors ? "warning" : "ok");
      if (window.App) App.render();
    });
  }
  /* The message after a change, with Undo when the agent can put back exactly what it changed. */
  function changed(message, r, tone) {
    var ids = r && r.undo_count && r.run_id ? [r.run_id] : [];
    UI.toast(message, tone || "ok", ids.length ? { label: "Undo", run: function () { return undoRuns(ids); } } : null);
  }
  function runToast(results) {
    var ids = results.filter(function (r) { return r.run_id && r.undo_count && !r.undone; }).map(function (r) { return r.run_id; });
    UI.toast(outcome(results), good(results) ? "ok" : results.some(function (r) { return r.status === "error"; }) ? "error" : "warning",
      ids.length ? { label: ids.length > 1 ? "Undo all" : "Undo", run: function () { return undoRuns(ids); } } : null);
  }

  /* ---------- to do now ---------- */
  function snoozed() {
    var s = Components.store("nextSnooze") || {}, now = Date.now(), out = {};
    Object.keys(s).forEach(function (k) { if (s[k] > now) out[k] = s[k]; });
    return out;
  }
  function nextCard(steps, partial) {  // partial: a role that sees only some areas cannot be told that the whole PC is in order
    var off = snoozed(), left = (steps || []).filter(function (s) { return !off[s.id]; }), s = left[0];
    if (!s) {
      return '<section class="card next-card next-ok" data-card="dashboard|To do now" aria-label="To do now"><span class="next-icon">' + UI.icon("check") + '</span><div class="grow"><small>To do now</small>' +
        "<h2>" + (partial ? "Nothing in the areas you see" : "Nothing: this PC is in order") + "</h2><p>The console looks again by itself and tells you here.</p></div></section>";
    }
    return '<section class="card next-card next-' + esc(s.tone) + '" data-card="dashboard|To do now" aria-label="To do now" data-next="' + esc(s.id) + '"><span class="next-icon">' + UI.icon(s.kind === "restart" ? "power" : s.kind === "scan" ? "refresh" : s.tone === "info" ? "sparkle" : "alert") +
      '</span><div class="grow"><small>To do now</small><h2>' + esc(s.title) + "</h2><p>" + esc(s.text) + '</p><div class="next-actions">' +
      '<button type="button" class="btn btn-primary" data-next-go>' + esc(s.button) + '</button><button type="button" class="btn btn-ghost" data-next-later title="Hide it until tomorrow">Later</button>' +
      (left.length > 1 ? '<a class="muted small" href="#/recommendations">' + esc("then " + (left.length - 1) + " more") + "</a>" : "") + "</div></div></section>";
  }
  function bindNext(box, steps, App, partial) {
    if (!box) return;
    box.addEventListener("click", function (e) {
      var card = e.target.closest("[data-next]");
      if (!card) return;
      var s = steps.filter(function (x) { return x.id === card.getAttribute("data-next"); })[0];
      if (e.target.closest("[data-next-later]")) {
        var off = snoozed();
        off[s.id] = Date.now() + 20 * 3600e3;
        Components.store("nextSnooze", off);
        box.innerHTML = nextCard(steps, partial);
        return;
      }
      if (!e.target.closest("[data-next-go]")) return;
      if (s.kind === "page") location.hash = "#/" + s.target;
      else if (s.kind === "scan") App.scanAll();
      else if (s.kind === "action") App.runActions([s.target]);
      else if (s.kind === "restart") {
        UI.confirm("Restart the PC", "The PC restarts in 5 minutes: save your work and close the programs. You can stop it from the message that appears.", { ok: "Restart in 5 minutes" }).then(function (ok) {
          if (!ok) return null;
          return API.post("/shutdown-timer", { action: "restart", minutes: 5 }).then(function (r) {
            if (r.preview) { UI.toast("Preview mode: no timer was set (recorded in History).", "info"); return; }
            UI.toast("The PC restarts in 5 minutes: save your work.", "warning", { label: "Stop it", keep: 60000, run: function () {
              return API.post("/shutdown-timer/cancel").then(function () { UI.toast("Planned shutdown cancelled.", "ok"); });
            } });
          });
        }).catch(function (err) { UI.toast(err.message, "error"); });
      }
    });
  }

  /* ---------- since your last visit ---------- */
  // "Seen" is refreshed while the page is on screen; a gap of an hour starts a new visit, which keeps its starting point.
  var since = null;
  try { since = sessionStorage.getItem("wmm.since"); } catch (e) { /* storage unavailable */ }
  (function () {
    var seen = Components.store("seenAt");
    if (seen && Date.now() - seen > 3600e3) since = String(seen);
    try { if (since) sessionStorage.setItem("wmm.since", since); } catch (e) { /* storage unavailable */ }
    function mark() { if (!document.hidden) Components.store("seenAt", Date.now()); }
    mark();
    setInterval(mark, 60000);
  })();
  function localIso(ms) { var d = new Date(ms); return new Date(ms - d.getTimezoneOffset() * 60000).toISOString().slice(0, 19); }
  function news(zone, App) {
    if (!since) return Promise.resolve(false);
    return API.get("/plus/changes?since=" + encodeURIComponent(localIso(Number(since)))).then(function (d) {
      var rows = [], name = function (id) { var a = App.action(id); return a ? a.title : id; };
      if (d.runs) rows.push(["ok", d.runs + " tools ran" + (d.scheduled ? ", " + d.scheduled + " by themselves" : ""), "#/history"]);
      if (d.freed > 1048576) rows.push(["ok", UI.formatBytes(d.freed) + " freed", "#/history"]);
      d.failed.forEach(function (f) { rows.push(["error", "Failed: " + name(f.action_id), "#/history"]); });
      (d.programs || []).slice(0, 6).forEach(function (p) { rows.push(["info", "Installed or updated: " + p, "#/apps"]); });
      d.areas.forEach(function (a) {
        rows.push([a.delta < 0 ? "warning" : "ok", UI.AREA_LABEL[a.area] + ": " + a.before + " → " + a.now, "#/" + a.area]);
        a.new.slice(0, 2).forEach(function (n) { rows.push(["warning", "New: " + n, "#/recommendations?area=" + a.area]); });
      });
      if (!rows.length) return false;
      var box = document.createElement("div");
      zone.insertBefore(box, zone.firstChild);
      box.innerHTML = UI.card("Since your last visit", '<p class="cell-sub">' + esc("You were here " + UI.relative(new Date(Number(since)).toISOString()) + ".") + '</p><ul class="news-list">' +
        rows.slice(0, 12).map(function (r) { return "<li>" + UI.statusIcon(r[0] === "info" ? "skipped" : r[0]) + '<a href="' + esc(r[2]) + '">' + esc(r[1]) + "</a></li>"; }).join("") + "</ul>",
        '<button type="button" class="btn btn-sm btn-ghost" data-news-ok>' + UI.icon("check") + "Seen</button>");
      box.querySelector("[data-news-ok]").addEventListener("click", function () {
        since = null;
        try { sessionStorage.removeItem("wmm.since"); } catch (e) { /* storage unavailable */ }
        box.remove();
      });
      return true;
    }, function () { return false; });
  }

  /* ---------- glossary ---------- */
  // [words to find, [English], [Italian]]: the first word is the title. Capital letters matter for acronyms only.
  var TERMS = [
    [["TRIM"], "Tells an SSD which data was deleted, so it stays fast. Windows sends it by itself every week.", "Dice all'SSD quali dati sono stati eliminati, così resta veloce. Windows lo fa da solo ogni settimana."],
    [["DNS"], "The phone book of the Internet: turns a name like google.com into the address of the server.", "La rubrica di Internet: trasforma un nome come google.com nell'indirizzo del server."],
    [["DNS over HTTPS", "DoH"], "The same phone book of the Internet, but encrypted: nobody on the network reads which sites you open.", "La stessa rubrica di Internet, ma cifrata: nessuno sulla rete legge quali siti apri."],
    [["DHCP"], "The router gives this PC its network address by itself.", "Il router assegna da solo l'indirizzo di rete a questo PC."],
    [["IPv6"], "The newer kind of Internet address. It lives together with the old one.", "Il tipo più nuovo di indirizzo Internet. Convive con quello vecchio."],
    [["UPnP"], "Lets programs and devices open doors in the router by themselves: handy, but also for malware.", "Permette a programmi e dispositivi di aprire da soli porte nel router: comodo, ma anche per i malware."],
    [["SMBv1", "SMB1"], "The old way to share files between PCs. Several viruses used its holes: better off.", "Il vecchio modo di condividere file tra PC. Diversi virus ne hanno usato le falle: meglio spento."],
    [["SMB"], "How Windows shares files and printers between PCs.", "Il modo in cui Windows condivide file e stampanti tra PC."],
    [["RDP", "Remote Desktop", "Desktop remoto"], "Controls this PC from another one. If you do not use it, keep it off.", "Comanda questo PC da un altro. Se non lo usi, tienilo spento."],
    [["VPN"], "An encrypted tunnel to another network, such as the one of the office.", "Un tunnel cifrato verso un'altra rete, per esempio quella dell'ufficio."],
    [["proxy", "Proxy"], "A computer in between: the web pages pass through it before they reach you.", "Un computer di mezzo: le pagine web ci passano prima di arrivare a te."],
    [["firewall", "Firewall"], "Decides which programs may be reached from the network, and which may not.", "Decide quali programmi si possono raggiungere dalla rete e quali no."],
    [["BitLocker"], "Encrypts the disk: without the key, whoever takes the PC reads nothing.", "Cifra il disco: senza la chiave, chi prende il PC non legge nulla."],
    [["TPM"], "A chip that keeps the keys of the PC safe. Windows 11 needs it.", "Un chip che custodisce le chiavi del PC. Windows 11 lo richiede."],
    [["Secure Boot"], "At start-up lets only signed systems run, so a virus cannot start before Windows.", "All'avvio fa partire solo sistemi firmati, così un virus non può partire prima di Windows."],
    [["UAC"], "The window that asks for permission before a program changes the PC.", "La finestra che chiede il permesso prima che un programma modifichi il PC."],
    [["SmartScreen"], "Warns when a file or a site is unknown or dangerous.", "Avvisa quando un file o un sito è sconosciuto o pericoloso."],
    [["Defender"], "The antivirus that comes with Windows.", "L'antivirus incluso in Windows."],
    [["ransomware"], "Malware that encrypts your files and asks for money to give them back.", "Un malware che cifra i tuoi file e chiede soldi per restituirli."],
    [["DISM"], "The Windows tool that repairs the copy of the system files kept on the disk.", "Lo strumento di Windows che ripara la copia dei file di sistema tenuta sul disco."],
    [["SFC"], "Checks the system files one by one and replaces the damaged ones.", "Controlla uno per uno i file di sistema e sostituisce quelli danneggiati."],
    [["CHKDSK"], "Checks the file system of a disk and repairs its errors.", "Controlla il file system di un disco e ne ripara gli errori."],
    [["WinSxS", "component store", "archivio componenti"], "The folder where Windows keeps its own parts, old versions included.", "La cartella in cui Windows tiene i propri componenti, versioni vecchie comprese."],
    [["registry", "registro di sistema"], "The database where Windows and the programs keep their settings.", "Il database in cui Windows e i programmi tengono le impostazioni."],
    [["restore point", "punto di ripristino"], "A copy of the system settings: if something goes wrong Windows goes back to it. Your files are not touched.", "Una copia delle impostazioni di sistema: se qualcosa va storto Windows torna lì. I tuoi file non vengono toccati."],
    [["standby memory", "memoria in standby"], "Memory full of data that may be useful again. Windows frees it by itself when a program needs it.", "Memoria piena di dati che potrebbero servire ancora. Windows la libera da solo quando serve a un programma."],
    [["pagefile", "pagefile.sys", "paging file", "file di paging"], "Space on the disk used when the memory is full. It is slower than memory.", "Spazio sul disco usato quando la memoria è piena. È più lento della memoria."],
    [["hiberfil.sys", "hibernation", "ibernazione"], "Saves the memory to disk and turns the PC off; at the next start everything is as before.", "Salva la memoria sul disco e spegne il PC; al riavvio ritrovi tutto com'era."],
    [["Modern Standby"], "Sleep like a phone: the PC stays connected and may use some battery.", "Sospensione come in un telefono: il PC resta collegato e può consumare un po' di batteria."],
    [["SSD"], "A disk without moving parts, much faster than a classic hard disk.", "Un disco senza parti in movimento, molto più veloce di un disco fisso classico."],
    [["NVMe"], "The fastest kind of SSD, connected straight to the processor.", "Il tipo più veloce di SSD, collegato direttamente al processore."],
    [["S.M.A.R.T.", "SMART"], "What a disk says about its own health: errors, wear, temperature.", "Quello che un disco dice della propria salute: errori, usura, temperatura."],
    [["WHEA"], "Hardware errors recorded by Windows: processor, memory or board. Many of them mean a part is failing.", "Errori hardware registrati da Windows: processore, memoria o scheda. Se sono tanti, un componente sta cedendo."],
    [["BIOS", "UEFI", "firmware", "Firmware"], "The small program inside the hardware that starts before Windows.", "Il piccolo programma dentro l'hardware che parte prima di Windows."],
    [["driver", "drivers", "Driver"], "The program that makes Windows work with one piece of hardware.", "Il programma che permette a Windows di usare un componente hardware."],
    [["ping", "latency", "latenza", "Latenza"], "How long a message takes to reach a server and come back. Under 50 ms is good.", "Quanto impiega un messaggio ad arrivare a un server e tornare. Sotto 50 ms va bene."],
    [["gateway"], "The router: the way out from your network to the Internet.", "Il router: l'uscita dalla tua rete verso Internet."],
    [["MAC"], "The number that identifies a network card, the same for its whole life.", "Il numero che identifica una scheda di rete, sempre lo stesso."],
    [["MTU"], "The size of the largest packet on the network. A wrong value makes some sites hang.", "La dimensione del pacchetto più grande in rete. Un valore sbagliato blocca alcuni siti."],
    [["winget"], "The Windows tool that installs and updates programs.", "Lo strumento di Windows che installa e aggiorna i programmi."],
    [["bloatware"], "Programs already on the PC when you buy it, that you never asked for.", "Programmi già presenti sul PC quando lo compri, che non hai chiesto."],
    [["telemetry", "telemetria"], "Usage data a program sends to its maker.", "I dati d'uso che un programma manda al suo produttore."],
    [["Delivery Optimization", "Ottimizzazione recapito"], "Windows takes updates from other PCs too, and gives them to others.", "Windows prende gli aggiornamenti anche da altri PC e li passa ad altri."],
    [["thread", "threads"], "A line of work of the processor: more of them, more things at once.", "Una linea di lavoro del processore: più ne ha, più cose fa insieme."],
    [["VirusTotal"], "A site that checks a file with about 70 antivirus programs.", "Un sito che controlla un file con circa 70 antivirus."],
    [["shadow copies", "copie shadow"], "Earlier versions of files kept by Windows on the same disk.", "Versioni precedenti dei file tenute da Windows sullo stesso disco."]
  ];
  var INDEX = {}, FIND = (function () {
    var words = [];
    TERMS.forEach(function (t) { t[0].forEach(function (w) { INDEX[w.toLowerCase()] = t; words.push(w); }); });
    words.sort(function (a, b) { return b.length - a.length; });
    // An acronym must match as written (SMART is not "smart"); other words in any case.
    var parts = words.map(function (w) {
      var safe = w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      return /[A-Z]{2}/.test(w) ? safe : safe.replace(/^[a-zA-Z]/, function (c) { return "[" + c.toLowerCase() + c.toUpperCase() + "]"; });
    });
    return new RegExp("(^|[^\\w-])(" + parts.join("|") + ")(?![\\w-])", "g");
  })();
  function explain(word) { var t = INDEX[String(word).toLowerCase()]; return t ? { title: word, text: it() ? t[2] : t[1] } : null; }
  function matches(text) {
    var out = [], m;
    FIND.lastIndex = 0;
    while ((m = FIND.exec(text))) {
      out.push({ start: m.index + m[1].length, end: m.index + m[0].length, word: m[2] });
      FIND.lastIndex = m.index + m[0].length;
    }
    return out;
  }
  function wanted() { return Components.store("noGlossary") !== true; }
  var AREA = "#content, .modal-body, .drawer-body", NOT = "button, input, select, textarea, pre, code, .log, .cell-mono, [data-tip], h1, .tabs, .crumbs, .page-pager, [data-no-i18n]";
  function wordAt(x, y) {
    var node, at, p;
    if (document.caretPositionFromPoint) { p = document.caretPositionFromPoint(x, y); node = p && p.offsetNode; at = p && p.offset; }
    else if (document.caretRangeFromPoint) { p = document.caretRangeFromPoint(x, y); node = p && p.startContainer; at = p && p.startOffset; }
    if (!node || node.nodeType !== 3 || !node.parentElement || !node.parentElement.closest(AREA) || node.parentElement.closest(NOT)) return null;
    var hit = matches(node.nodeValue).filter(function (m) { return at >= m.start && at <= m.end; })[0];
    if (!hit) return null;
    var r = document.createRange();
    r.setStart(node, hit.start);
    r.setEnd(node, hit.end);
    var box = Array.prototype.filter.call(r.getClientRects(), function (c) { return x >= c.left - 1 && x <= c.right + 1 && y >= c.top - 1 && y <= c.bottom + 1; })[0];
    return box ? { word: hit.word, box: box } : null;
  }
  var tip = null, timer = null;
  function hide() { clearTimeout(timer); if (tip) tip.hidden = true; }
  function show(hit) { var x = explain(hit.word); if (x) note(hit.box, x.title, x.text); }
  function note(box, title, text) {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "gloss-tip";
      tip.setAttribute("role", "tooltip");
      tip.setAttribute("data-no-i18n", "");
      document.body.appendChild(tip);
    }
    tip.innerHTML = "<strong>" + esc(title) + "</strong>" + esc(text);
    tip.hidden = false;
    var w = tip.offsetWidth, h = tip.offsetHeight, above = box.top - h - 8;
    tip.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, box.left + box.width / 2 - w / 2)) + "px";
    tip.style.top = (above > 8 ? above : box.bottom + 8) + "px";
  }
  document.addEventListener("mousemove", function (e) {
    hide();
    if (!wanted() || e.buttons || !e.target.closest || !e.target.closest(AREA)) return;
    timer = setTimeout(function () { var hit = wordAt(e.clientX, e.clientY); if (hit) show(hit); }, 220);
  }, { passive: true });
  // A tap on a phone or tablet: the same explanation, until the next touch.
  document.addEventListener("pointerup", function (e) {
    if (e.pointerType !== "touch" || !wanted()) return;
    var hit = wordAt(e.clientX, e.clientY);
    if (hit) setTimeout(function () { show(hit); }, 0); else hide();
  });
  document.addEventListener("scroll", hide, true);
  document.addEventListener("keydown", hide);
  window.addEventListener("hashchange", hide);

  /* The dotted underline: the first time each word appears on the page, nothing more. */
  function underline() {
    if (!window.CSS || !CSS.highlights || typeof Highlight === "undefined") return;
    var root = document.getElementById("content");
    if (!root || !wanted()) { CSS.highlights.delete("glossary"); return; }
    var seen = {}, ranges = [], walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null), n, left = 6000;
    while ((n = walker.nextNode()) && left-- > 0) {
      if (n.nodeValue.length < 3 || !n.parentElement || n.parentElement.closest(NOT + ", a, h2, h3, th, .badge")) continue;
      matches(n.nodeValue).forEach(function (m) {
        var t = INDEX[m.word.toLowerCase()];
        if (!t || seen[t[0][0]]) return;
        seen[t[0][0]] = true;
        var r = document.createRange();
        r.setStart(n, m.start);
        r.setEnd(n, m.end);
        ranges.push(r);
      });
    }
    var h = new Highlight();
    ranges.forEach(function (r) { h.add(r); });
    CSS.highlights.set("glossary", h);
  }
  var wait = null;
  new MutationObserver(function () { clearTimeout(wait); wait = setTimeout(underline, 700); })
    .observe(document.getElementById("scroller"), { childList: true, subtree: true });

  /* All the words in one window: for the keyboard and for screen readers. */
  function words() {
    return TERMS.map(function (t) { return { word: t[0].slice().sort(function (a, b) { return (it() ? 1 : -1) * (t[0].indexOf(b) - t[0].indexOf(a)); })[0], text: it() ? t[2] : t[1] }; })
      .sort(function (a, b) { return a.word.toLowerCase() < b.word.toLowerCase() ? -1 : 1; });
  }
  function glossary() {
    var rows = words();
    var shown = UI.modal("Glossary", '<label class="gloss-find">Find a word<input type="search" data-gloss-find autocomplete="off"></label><dl class="gloss-list" data-no-i18n tabindex="0">' +
      rows.map(function (r) { return "<div><dt>" + esc(r.word) + "</dt><dd>" + esc(r.text) + "</dd></div>"; }).join("") + "</dl>", [{ label: "Close", cls: "btn-primary" }]);
    var box = document.querySelector("#modal-root .modal-backdrop:last-child"), find = box && box.querySelector("[data-gloss-find]");
    if (find) {
      find.addEventListener("input", function () {
        var q = find.value.trim().toLowerCase();
        box.querySelectorAll(".gloss-list > div").forEach(function (d) { d.hidden = q && d.textContent.toLowerCase().indexOf(q) < 0; });
      });
      find.focus();
    }
    return shown;
  }
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-glossary]")) { e.preventDefault(); glossary(); } });

  window.Clarity = { sentence: sentence, outcome: outcome, changed: changed, runToast: runToast, undoRuns: undoRuns, nextCard: nextCard, bindNext: bindNext, news: news,
    glossary: glossary, words: words, explain: explain, underline: underline, terms: TERMS.length, tip: note, hideTip: hide };
})();
