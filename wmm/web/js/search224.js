/* 2.24: one search for everything (Ctrl K, /): pages and their tabs, tools, each setting, programs of this PC, answers of the
   guide and technical words. It searches in the language of the console, forgives one wrong letter, and puts first what is
   closest to the words typed. The tabs and the settings come from search_index.js, which the browser test keeps true. */
(function () {
  "use strict";
  var esc = UI.esc, store = Components.store, INDEX = window.SEARCH_INDEX || { tabs: [], options: [] };
  var KINDS = [["all", "All"], ["pages", "Pages"], ["tools", "Tools"], ["settings", "Settings"], ["programs", "Programs"], ["guides", "Guides"]];
  var KIND = { "Pages": "pages", "Categories": "pages", "Recent pages": "pages", "Tabs": "pages", "Run an action": "tools", "Schedule an action": "tools", "Playbooks": "tools", "Favorite actions": "tools",
    "Settings": "settings", "Windows settings": "settings", "Preferences": "settings", "Programs": "programs", "Help": "guides", "Questions": "guides", "Page guides": "guides", "Words": "guides" };
  // What comes first when two results fit the same way.
  var WEIGHT = { "Pages": 14, "Commands": 10, "Tabs": 9, "Categories": 2, "Settings": 6, "Help": 4, "Programs": 4, "Run an action": 3, "Playbooks": 3, "Questions": 2, "Page guides": 1, "Schedule an action": -30, "Recent runs": -10 };
  // Words of every day, next to the ones the console uses: [what people type, what it means here], for each language.
  var SAME = {
    en: { slow: "speed performance", laggy: "slow speed", hot: "temperature", noisy: "fan quiet", virus: "malware defender scan", hack: "security password", spy: "privacy webcam", delete: "remove uninstall", junk: "cleanup temporary",
      wifi: "wi-fi wireless", internet: "network connection", update: "updates", battery: "power", boot: "startup start", crash: "error bsod reliability", backup: "copy", broken: "repair", restart: "reboot", sound: "audio speakers" },
    it: { lento: "slow speed lentezza prestazioni", lenta: "slow speed lentezza prestazioni", rallenta: "slow speed prestazioni", blocca: "freeze slow blocchi", bloccato: "freeze slow", caldo: "temperature temperatura", scotta: "temperature temperatura",
      rumore: "fan quiet silenzioso ventole", rumoroso: "fan quiet silenzioso", virus: "malware defender antivirus", spia: "privacy webcam", spiano: "privacy webcam", spazio: "space disk pulizia", pieno: "space disk pulizia", pulire: "cleanup pulizia",
      cancella: "delete remove elimina", togliere: "remove uninstall disinstalla rimuovi", eliminare: "delete remove elimina", disinstallare: "uninstall disinstalla", installare: "install installa", wifi: "wi-fi wireless", internet: "network rete connessione",
      aggiornare: "update aggiornamenti", batteria: "power battery energia", accensione: "startup avvio", accende: "startup boot avvio", avvio: "startup boot start", schermata: "bsod screen", errore: "error errori", riparare: "repair ripara", rotto: "repair problem",
      stampare: "printer stampante stampanti", stampa: "print printer stampanti", carta: "paper printer", suono: "audio speakers", volume: "audio speakers", microfono: "microphone", telecamera: "webcam camera", tastiera: "keyboard", schermo: "screen display monitor",
      copia: "backup copy", salvare: "backup save", ripristinare: "restore ripristino", password: "password credential", figli: "time of use usage", bambini: "time of use usage", giochi: "game games gaming", gioco: "game gaming", telefono: "phone", chiavetta: "usb", spegnere: "shut down shutdown timer arresto" }
  };
  var SMALL = "il lo la i gli le un uno una di a da in con su per tra del della dei delle che non mi mio mia e o si fa ha ho perche pc computer the an of to on for my is it and or how come why does do".split(" ");
  var spoken = {}, asked = null;

  function norm(s) { return String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[’'`]/g, " "); }
  function t(s) { if (!s) return ""; if (!(s in spoken)) spoken[s] = I18N.t(s); return spoken[s]; }
  function go(href) { return function () { if (location.hash === href) App.render(); else location.hash = href; }; }

  /* ---------- everything that can be found ---------- */
  function gather() {
    var list = App.commands(), page = function (p) { return Auth.canSee(p); };
    INDEX.tabs.forEach(function (x) {
      if (page(x[0])) list.push({ group: "Tabs", title: x[2], sub: App.pageTitle(x[0]), icon: x[3] || x[0], href: "#/" + x[0] + "?tab=" + x[1], run: go("#/" + x[0] + "?tab=" + x[1]) });
    });
    var names = {};
    if (page("settings")) window.Pages.settings.all().forEach(function (s) { names[s[0]] = s; });
    INDEX.options.forEach(function (x) {
      var s = names[x[0]];
      if (s) list.push({ group: "Settings", title: x[1], sub: s[1], icon: s[2], run: function () { point(x[1]); go("#/settings?s=" + x[0])(); } });
    });
    (window.Pages.support && page("support") ? window.Pages.support.faq : []).forEach(function (f) {
      list.push({ group: "Questions", title: f[0], desc: f[1], icon: "support", run: function () { UI.modal(f[0], '<p class="modal-text">' + esc(f[1]) + "</p>", [{ label: "Close", cls: "btn-primary" }]); } });
    });
    Object.keys(Guides.GUIDES).forEach(function (p) {
      var g = Guides.GUIDES[p];
      if (!window.Pages[p] || !page(p)) return;
      g.steps.concat(g.tips || []).forEach(function (text) { list.push({ group: "Page guides", title: text, sub: App.pageTitle(p), icon: p, long: true, run: function () { Guides.open(p); } }); });
    });
    Clarity.words().forEach(function (w) {
      list.push({ group: "Words", title: w.word, desc: w.text, icon: "info", spoken: true, run: function () { UI.modal(w.word, '<p class="modal-text" data-no-i18n>' + esc(w.text) + "</p>", [{ label: "Close", cls: "btn-primary" }]); } });
    });
    return list.filter(function (x) { return x.title; }).map(function (x) {
      x.shown = x.spoken ? x.title : t(x.title);
      x.below = t(x.sub);
      x.head = norm(x.shown);
      x.heads = x.head === norm(x.title) ? x.head : x.head + " | " + norm(x.title);
      x.more = norm([x.below, x.sub, x.keywords].join(" "));
      x.text = norm(x.desc ? x.desc + " " + (x.spoken ? "" : t(x.desc)) : "");
      return x;
    });
  }

  /* ---------- how close it is ---------- */
  function near(word, text) {  // one letter wrong, missing or too many, or two swapped
    return text.split(/[^a-z0-9]+/).some(function (w) {
      if (Math.abs(w.length - word.length) > 1 || w[0] !== word[0]) return false;
      var i = 0;
      while (i < w.length && w[i] === word[i]) i++;
      var a = word.slice(i), b = w.slice(i);
      return a.slice(1) === b.slice(1) || a.slice(1) === b || a === b.slice(1) || (a[0] === b[1] && a[1] === b[0] && a.slice(2) === b.slice(2));
    });
  }
  function starts(text, w) { return (" " + text).search(new RegExp("[^a-z0-9]" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))) >= 0; }
  // "stampante" must find "stampanti" and "printers" "printer": the last letter of a long word counts less.
  function stem(w) { return w.length > 4 && (I18N.lang() === "it" ? /[aeio]$/ : /s$/).test(w) ? w.slice(0, -1) : w; }
  function word(x, w, loose) {
    var s = exact(x, w, loose), root = stem(w);
    return s || root === w ? s : Math.round(exact(x, root, false) * 0.85);
  }
  function exact(x, w, loose) {
    if (x.head.indexOf(w) === 0) return 60;
    if (starts(x.heads, w)) return 45;
    if (w.length > 2 && x.heads.indexOf(w) >= 0) return 25;
    if (starts(x.more, w)) return 18;
    if (starts(x.text, w)) return 9;
    var same = (SAME[I18N.lang()] || SAME.en)[w];
    if (same && same.split(" ").some(function (s) { return starts(x.heads, norm(s)); })) return 16;
    if (same && same.split(" ").some(function (s) { return starts(x.more, norm(s)); })) return 10;
    if (loose && w.length > 3 && near(w, x.heads)) return 14;
    return 0;
  }
  function find(list, query) {
    var words = norm(query).split(/\s+/).filter(Boolean), few = words.filter(function (w) { return SMALL.indexOf(w) < 0; }), whole = words.join(" ");
    if (few.length) words = few;
    var pass = function (loose, some) {
      return list.map(function (x) {
        var sum = 0, hits = 0;
        for (var i = 0; i < words.length; i++) { var s = word(x, words[i], loose); if (s) hits++; else if (!some) return null; sum += s; }
        if (!hits || hits * 2 < words.length) return null;
        sum = sum / words.length + (WEIGHT[x.group] || 0) + (x.head === whole ? 60 : 0) - Math.min(8, x.head.length / 12) - (x.long ? 12 : 0);
        return { x: x, score: sum };
      }).filter(Boolean).sort(function (a, b) { return b.score - a.score; });
    };
    var found = pass(false);
    if (!found.length) found = pass(true);
    return found.length || words.length < 2 ? found : pass(true, true);  // a whole sentence: half of its words are enough
  }

  /* ---------- a setting chosen from the search: the page opens on it ---------- */
  function point(label) {
    var stop = Date.now() + 9000, mine = asked = {};
    (function look() {
      if (asked !== mine || Date.now() > stop) return;
      var said = I18N.t(label), el = Array.prototype.filter.call(document.querySelectorAll("#content label, #content legend, #content .form-label"), function (l) {
        var own = l.querySelector(".check-text") || l;
        var text = Array.prototype.filter.call(own.childNodes, function (n) { return n.nodeType === 3; }).map(function (n) { return n.nodeValue; }).join("").trim();
        return (text === said || text === label) && l.offsetParent;
      })[0];
      if (!el || document.querySelector(".page-stale, #content .skeleton")) { setTimeout(look, 120); return; }
      el.scrollIntoView({ block: "center" });
      el.classList.add("found-flash");
      setTimeout(function () { if (!el.isConnected) look(); }, 500);  // the page was drawn once more
      var field = el.querySelector("input, select, textarea") || (el.htmlFor && document.getElementById(el.htmlFor));
      if (field) field.focus({ preventScroll: true });
      setTimeout(function () { el.classList.remove("found-flash"); }, 2600);
    })();
  }

  /* ---------- the window ---------- */
  function mark(text, words) {  // the letters typed, in bold; accents and capitals do not matter
    var plain = norm(text), cuts = [];
    if (plain.length !== text.length) return esc(text);
    words.forEach(function (w) { var i = plain.indexOf(w); if (i >= 0) cuts.push([i, i + w.length]); });
    cuts.sort(function (a, b) { return a[0] - b[0]; });
    var out = "", at = 0;
    cuts.forEach(function (c) { if (c[0] < at) return; out += esc(text.slice(at, c[0])) + "<mark>" + esc(text.slice(c[0], c[1])) + "</mark>"; at = c[1]; });
    return out + esc(text.slice(at));
  }
  function first(list) {  // nothing typed yet: what was used last, then the pages
    var recent = (store("recentCommands") || []).map(function (title) {
      var x = list.filter(function (i) { return i.title === title; })[0];
      return x ? Object.assign({}, x, { group: "Recent commands" }) : null;
    }).filter(Boolean);
    var order = ["Recent pages", "Favorite actions", "Pages", "Commands"];
    return recent.concat(order.reduce(function (all, g) { return all.concat(list.filter(function (x) { return x.group === g; })); }, []));
  }
  function open(query) {
    if (document.querySelector(".palette")) return;
    var opener = document.activeElement, back = document.createElement("div"), box = document.createElement("div");
    back.className = "modal-backdrop";
    box.className = "palette";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Search");
    box.innerHTML = '<input type="text" role="combobox" aria-expanded="true" aria-controls="palette-list" aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="What are you looking for?" aria-label="Search pages, tools, settings, programs and guides">' +
      '<div class="palette-kinds" role="group" aria-label="Where to search">' + KINDS.map(function (k) { return '<button type="button" data-kind="' + k[0] + '" aria-pressed="' + (k[0] === "all") + '">' + k[1] + "</button>"; }).join("") + "</div>" +
      '<ul role="listbox" id="palette-list" aria-label="Results" data-no-i18n></ul><p class="sr-only" role="status" data-count></p>' +
      '<div class="palette-foot"><span><span class="kbd">↑</span> <span class="kbd">↓</span> navigate</span><span><span class="kbd">Enter</span> open</span>' +
      (window.Nav224 && Nav224.room() ? '<span><span class="kbd">Ctrl Enter</span> open beside</span>' : "") + '<span><span class="kbd">Esc</span> close</span></div>';
    document.body.appendChild(back);
    document.body.appendChild(box);
    var input = box.querySelector("input"), ul = box.querySelector("ul"), list = gather(), kind = "all", active = 0, shown = [];
    function close(stay) { back.remove(); box.remove(); if (!stay && opener && opener.focus) opener.focus(); }
    function pick() {
      var q = input.value.trim(), all = q ? find(list, q) : first(list).map(function (x) { return { x: x, score: 0 }; });
      var here = all.filter(function (r) { return kind === "all" || KIND[r.x.group] === kind; });
      if (!q) {
        if (kind !== "all") here = list.filter(function (x) { return KIND[x.group] === kind && x.group !== "Recent pages" && x.group !== "Schedule an action"; }).map(function (x) { return { x: x, score: 0 }; });
        return here.slice(0, 60).map(function (r) { return r.x; });
      }
      // The groups follow their best result; in "All" each one shows a few, so that none hides the others.
      var groups = [], byName = {};
      here.forEach(function (r) { var g = byName[r.x.group]; if (!g) { g = byName[r.x.group] = { name: r.x.group, items: [] }; groups.push(g); } g.items.push(r.x); });
      var most = kind === "all" ? 5 : 50;
      return groups.reduce(function (out, g) { return out.concat(g.items.slice(0, most)); }, []).slice(0, kind === "all" ? 45 : 80);
    }
    function render() {
      shown = pick();
      active = Math.max(0, Math.min(active, shown.length - 1));
      var words = norm(input.value).split(/\s+/).filter(Boolean), group = "", html = "";
      shown.forEach(function (x, i) {
        if (x.group !== group) { group = x.group; html += '<li class="palette-group" role="presentation">' + esc(t(group)) + "</li>"; }
        var below = x.below || (x.desc && words.length ? (x.spoken ? x.desc : t(x.desc)).slice(0, 110) : "");
        html += '<li role="option" id="palette-' + i + '" data-i="' + i + '"' + (i === active ? ' class="active" aria-selected="true"' : ' aria-selected="false"') + ">" + UI.icon(x.icon || "play") +
          '<span class="grow">' + mark(x.shown, words) + (below ? ' <span class="kind">· ' + esc(below) + "</span>" : "") + "</span>" + (x.badge ? x.badge.replace(/>([^<]+)</, function (m, a) { return ">" + esc(t(a)) + "<"; }) : "") + "</li>";
      });
      ul.innerHTML = html || '<li class="empty" role="presentation">' + esc(t("Nothing found. Try another word, or one word only.")) + "</li>";
      box.querySelector("[data-count]").textContent = shown.length ? shown.length + " results" : "Nothing found. Try another word, or one word only.";
      if (shown.length) input.setAttribute("aria-activedescendant", "palette-" + active); else input.removeAttribute("aria-activedescendant");
      var el = ul.querySelector(".active");
      if (el) el.scrollIntoView({ block: "nearest" });
    }
    function run(i, beside) {
      var x = shown[i];
      if (!x) return;
      if (KIND[x.group] !== "pages") store("recentCommands", [x.title].concat((store("recentCommands") || []).filter(function (r) { return r !== x.title; })).slice(0, 5));
      if (beside && x.href) { close(); Nav224.split(x.href); return; }
      close(!!x.href);
      x.run();
    }
    function only(k) {
      kind = k;
      active = 0;
      box.querySelectorAll("[data-kind]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-kind") === k)); });
      render();
    }
    input.addEventListener("input", function () { active = 0; render(); });
    box.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key === "Tab") {  // the keyboard stays in the window while it is open
        var stops = [input].concat(Array.prototype.slice.call(box.querySelectorAll("[data-kind]"))), at = stops.indexOf(document.activeElement);
        e.preventDefault();
        stops[(at + (e.shiftKey ? -1 : 1) + stops.length) % stops.length].focus();
        return;
      }
      if (document.activeElement !== input) return;
      if (e.key === "ArrowDown") { active = Math.min(shown.length - 1, active + 1); render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(0, active - 1); render(); e.preventDefault(); }
      else if (e.key === "Enter") { run(active, e.ctrlKey); e.preventDefault(); }
    });
    box.querySelector(".palette-kinds").addEventListener("click", function (e) { var b = e.target.closest("[data-kind]"); if (b) { only(b.getAttribute("data-kind")); input.focus(); } });
    ul.addEventListener("click", function (e) { var li = e.target.closest("[data-i]"); if (li) run(Number(li.getAttribute("data-i")), e.ctrlKey); });
    back.addEventListener("click", function () { close(); });
    input.value = typeof query === "string" ? query : "";
    render();
    input.focus();
  }

  window.Search224 = { open: open, all: gather, find: function (q) { return find(gather(), q).map(function (r) { return r.x; }); }, point: point };
})();
