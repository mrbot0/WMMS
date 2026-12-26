/* 2.23, three tabs: Printers (Hardware), Time of use (Performance), Rescue drive (Disks & integrity). Each loads the first
   time it is shown. The names of documents, people and programs are never translated. */
(function () {
  "use strict";
  var esc = UI.esc, busy = Speed220.busy, fail = Speed220.fail;
  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function many(n, one, more) { return n + " " + (n === 1 ? one : more || one + "s"); }
  function start(url, body, risk) {
    return Auth.runExtras([{ risk: risk, kind: "fix" }], App.state.info).then(function (extra) { return API.post(url, Object.assign({ confirmed: true }, body, extra)); });
  }
  function hm(s) {
    var m = Math.round(s / 60);
    return m < 1 ? "< 1 min" : m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "");
  }

  /* ---------- printers ---------- */
  var TONE = { ok: "ok", busy: "info", warning: "warning", error: "error" };
  function queueTable(p, i, manage) {
    if (!p.jobs.length) return "";
    return UI.table([{ title: "Document" }, { title: "Pages", cls: "num" }, { title: "Printed at" }, { title: "Status" }, { title: "" }], p.jobs.map(function (j) {
      var data = function (action) { return 'data-job="' + action + '" data-p="' + i + '" data-id="' + j.id + '"'; };
      return ['<span class="cell-title">' + (j.title ? raw(j.title) : "Document") + "</span>" + (j.user ? '<div class="cell-sub">' + raw(j.user) + "</div>" : ""), j.pages ? (j.printed ? j.printed + " / " : "") + j.pages : "—", j.date ? esc(UI.formatDate(j.date)) : "—",
        '<span class="badge badge-status-' + (j.error ? "error" : j.paused ? "warning" : "info") + '">' + esc(j.state) + "</span>",
        manage ? '<span class="row-actions">' + UI.button(j.paused ? "Resume" : "Pause", data(j.paused ? "resume" : "pause"), "btn-sm btn-ghost") + (j.error ? UI.button("Print again", data("restart"), "btn-sm btn-ghost") : "") + UI.button("Cancel", data("cancel"), "btn-sm btn-ghost", "x") + "</span>" : ""];
    }));
  }
  function printerRow(p, i, manage, mine) {
    var data = function (action) { return 'data-printer="' + action + '" data-p="' + i + '"'; };
    return '<li class="hp-printer"><div class="hp-head">' + UI.icon("printer") + '<div class="grow"><strong>' + raw(p.name) + "</strong>" + (p.default ? ' <span class="badge badge-status-info">Default</span>' : "") + (p.network ? ' <span class="badge">On the network</span>' : "") +
      '<div class="cell-sub">' + raw(p.driver) + (p.place ? " · " + raw(p.place) : "") + "</div></div>" + '<span class="badge badge-status-' + TONE[p.state.tone] + '">' + esc(p.state.text) + "</span></div>" +
      (p.state.todo ? '<p class="modal-text">' + esc(p.state.todo) + "</p>" : "") + queueTable(p, i, manage) +
      (manage ? '<div class="page-actions">' + (p.default || !mine ? "" : UI.button("Use as default", data("default"), "btn-sm")) + (p.virtual ? "" : UI.button("Print a test page", data("test"), "btn-sm", "print")) +
        (p.paused ? UI.button("Resume", data("resume"), "btn-sm btn-primary", "play") : p.waiting ? UI.button("Pause", data("pause"), "btn-sm") : "") + (p.waiting ? UI.button("Empty the queue", data("purge"), "btn-sm") : "") +
        (can("run.services.high") ? UI.button("Remove", data("remove"), "btn-sm btn-ghost", "trash") : "") + "</div>" : "") + "</li>";
  }
  function printers(host) {
    host.innerHTML = UI.card("Printers", '<div data-list aria-live="polite">' + UI.loading() + "</div>", UI.button("Read again", "data-again", "btn-sm", "refresh"));
    var list = host.querySelector("[data-list]"), last = null, shown = "", asked = 0, open = false;
    function draw(d) {
      last = d;
      if (JSON.stringify(d) === shown) return;  // nothing new: the page does not move and a screen reader does not repeat it
      shown = JSON.stringify(d);
      var manage = can("run.services.moderate"), real = [], files = [];
      d.printers.forEach(function (p, i) { (p.virtual ? files : real).push(printerRow(p, i, manage, d.mine)); });
      list.innerHTML = (real.length ? '<ul class="hp-list">' + real.join("") + "</ul>" : note("info", "info", "<strong>No printer on this PC.</strong><br><span>To add one turn it on, then open Settings › Bluetooth and devices › Printers. If it was here before, turn it off and on.</span> <a href=\"ms-settings:printers\">Open the settings of the printers</a>")) +
        (files.length ? '<details class="hp-files"' + (open ? " open" : "") + "><summary>" + many(files.length, "printer that makes files", "printers that make files") + '</summary><ul class="hp-list">' + files.join("") + "</ul></details>" : "") +
        (manage ? '<p class="cell-sub">A document that never ends or never starts: cancel it, or empty the queue. If it stays there:</p>' + UI.button("Clear stuck print jobs", 'data-run="services.clear_print_queue"', "btn-sm btn-ghost", "services") : "");
      var det = list.querySelector(".hp-files");
      if (det) det.addEventListener("toggle", function () { open = det.open; });
    }
    function load() {
      var mine = ++asked;
      return API.get("/printers").then(function (d) { if (mine === asked) draw(d); return mine === asked && d.printers.some(function (p) { return p.waiting; }); }, function (e) { shown = ""; list.innerHTML = UI.errorBox(e); return false; });
    }
    function watch() { Speed220.follow(list, 4000, load); }  // goes on while something is printing
    function done(p) { return function (r) { Clarity.changed(r.preview ? "Preview mode: nothing was changed." : p, r, r.preview ? "info" : "ok"); watch(); }; }
    host.addEventListener("click", function (e) {
      if (e.target.closest("[data-again]")) { shown = ""; watch(); return; }
      var b = e.target.closest("[data-printer],[data-job]");
      if (!b) return;
      var p = last.printers[Number(b.getAttribute("data-p"))], job = b.getAttribute("data-job"), action = b.getAttribute("data-printer");
      function go(url, body, risk, text) { busy(b, true); start(url, body, risk).then(done(text), fail).then(function () { busy(b, false); }); }
      if (job) {
        go("/printers/job", { name: p.name, id: Number(b.getAttribute("data-id")), action: job }, "safe", { pause: "The document is paused.", resume: "The document goes on.", restart: "The document is printed again.", cancel: "The document was cancelled." }[job]);
        return;
      }
      var said = { default: "This is now the default printer.", pause: "The printer is paused.", resume: "The printer goes on.", purge: "The queue is empty.", test: "The test page is on its way.", remove: "The printer was removed." }[action];
      var ask = action === "purge" ? ["Empty the queue", "The documents that wait are not printed: whoever sent them must print them again.", "Empty it"]
        : action === "remove" ? ["Remove this printer", p.network ? "It disappears from every program. You can put it back with Undo." : "It disappears from every program, for everyone who uses this PC. To have it again you must add it from the settings of Windows.", "Remove"] : null;
      (ask ? UI.confirm(ask[0], ask[1], { ok: ask[2], danger: true }) : Promise.resolve(true)).then(function (ok) {
        if (ok) go("/printers/action", { name: p.name, action: action }, { purge: "moderate", remove: "high" }[action] || "safe", said);
      });
    });
    watch();
  }

  /* ---------- time of use ---------- */
  function bars(rows, total) {
    var top = rows.length ? rows[0].seconds : 1;
    return '<ul class="hp-bars">' + rows.map(function (r) {
      return "<li><span>" + raw(r.name) + '</span><span class="hp-bar" aria-hidden="true"><span style="width:' + Math.max(1, Math.round(100 * r.seconds / top)) + '%"></span></span><span class="num">' + hm(r.seconds) + (total ? ' <span class="cell-sub">' + Math.round(100 * r.seconds / total) + "%</span>" : "") + "</span></li>";
    }).join("") + "</ul>";
  }
  function dayName(day, short) { return new Date(day + "T12:00:00").toLocaleDateString(I18N.locale(), short ? { weekday: "short", day: "numeric" } : { weekday: "long", day: "numeric", month: "long" }); }
  function person(p, days) {
    var top = Math.max.apply(null, p.days.concat([1]));
    return '<section class="hp-person"><h3>' + UI.icon("users") + raw(p.name) + ' <span class="num">' + hm(p.seconds) + "</span></h3>" + (days.length > 1 ? '<div class="hp-days">' + days.map(function (d, i) {
      return '<span title="' + esc(dayName(d) + ": " + hm(p.days[i])) + '" data-no-i18n><span class="hp-col"><span style="height:' + (p.days[i] ? Math.max(3, Math.round(100 * p.days[i] / top)) : 0) + '%"></span></span>' + (days.length < 10 || i % 5 === 4 ? "<small>" + esc(dayName(d, true)) + "</small>" : "<small>&nbsp;</small>") + "</span>";
    }).join("") + "</div>" : "") + (p.programs.length ? bars(p.programs.slice(0, 12), p.seconds) : '<p class="cell-sub">The programs are counted only for who has the console open on their own desktop.</p>') + "</section>";
  }
  function usage(host) {
    if (!can("users.view")) { host.innerHTML = UI.card("Who uses the PC", note("info", "shield", "Your role does not show how long the other people use this PC.")); return; }
    var days = Components.store("usageDays") || 7;
    host.innerHTML = UI.card("Who uses the PC, and with what", '<div data-use aria-live="polite">' + UI.loading() + "</div>", '<label class="sp-switch"><span>Count the time</span><span class="switch"><input type="checkbox" data-on aria-label="Count the time"' + (can("settings.edit") ? "" : " disabled") + "><span></span></span></label>") +
      '<div class="grid grid-2">' + UI.card("What Windows counts by itself", "<div data-front>" + UI.loading("Reading the diary of Windows…") + "</div>") + UI.card("When the PC was on", "<div data-on-days>" + UI.loading() + "</div>") + "</div>";
    var box = host.querySelector("[data-use]"), on = host.querySelector("[data-on]"), front = host.querySelector("[data-front]"), diary = host.querySelector("[data-on-days]");
    function load() {
      return API.get("/usage?days=" + days).then(function (d) {
        on.checked = d.enabled;
        var some = d.people.length > 0;
        box.innerHTML = (d.enabled ? "" : note("info", "clock", (some ? "<strong>Not counting now.</strong> <span>What was counted before is below.</span>" : "<strong>Not counting.</strong> <span>Turn it on to know how long each person uses this PC and with which programs.</span>") +
          "<br><span>Only the name of the program in front is kept, for 90 days and only on this PC: never the title of a window, a web address or what is written. Tell the people who use this PC before you turn it on.</span>")) +
          (d.error ? note("warning", "alert", esc(d.error)) : "") + (d.enabled || some ? '<div class="hp-tools"><div class="segmented" role="radiogroup" aria-label="Period">' + [[1, "Today"], [7, "7 days"], [30, "30 days"]].map(function (x) {
            return '<button type="button" role="radio" aria-checked="' + (x[0] === days) + '" data-days="' + x[0] + '">' + x[1] + "</button>"; }).join("") + "</div>" + (some && can("settings.edit") ? UI.button("Delete what was counted", "data-erase", "btn-sm btn-ghost", "trash") : "") + "</div>" : "") +
          (some ? d.people.map(function (p) { return person(p, d.days); }).join("") + '<p class="cell-sub">After five minutes without mouse and keyboard it stops counting, unless a film or a game fills the screen.</p>'
            : d.enabled ? '<p class="empty">Counting has just begun: come back in a few minutes.</p>' : "") + (d.system && d.enabled ? '<p class="cell-sub">The console runs in the background: it counts the people, not the programs.</p>' : "");
      }, function (e) { box.innerHTML = UI.errorBox(e); });
    }
    on.addEventListener("change", function () {
      var want = on.checked;
      API.put("/usage", { enabled: want }).then(function () { UI.toast(want ? "From now on the time is counted." : "The time is no longer counted.", "ok"); load(); }, function (e) { on.checked = !want; fail(e); });
    });
    box.addEventListener("click", function (e) {
      var b = e.target.closest("[data-days]");
      if (b) { days = Number(b.getAttribute("data-days")); Components.store("usageDays", days); load().then(function () { var x = box.querySelector('[data-days="' + days + '"]'); if (x) x.focus(); }); return; }
      if (e.target.closest("[data-erase]")) UI.confirm("Delete what was counted", "The time of every person and program is deleted. Counting goes on from zero if it is on.", { ok: "Delete", danger: true }).then(function (ok) {
        if (ok) API.del("/usage").then(function () { UI.toast("Deleted.", "ok"); load(); }, fail);
      });
    });
    load();
    API.get("/usage/history").then(function (d) {
      front.innerHTML = '<p class="modal-text">The time each program was in front, for who is signed in now. Windows counts only the programs opened from Start or from the taskbar, and sometimes begins again from zero.</p>' + (d.programs.length ? bars(d.programs) : '<p class="empty">Windows has counted nothing yet.</p>');
      diary.innerHTML = d.error ? note("warning", "alert", esc(d.error)) : '<p class="modal-text">From the diary of Windows. Sleep does not count; a PC that is on is not always in use.</p><ul class="hp-diary">' + d.days.map(function (x) {
        var who = Object.keys(x.people), at = function (m) { return ("0" + Math.floor(m / 60)).slice(-2) + ":" + ("0" + m % 60).slice(-2); };
        return "<li><span data-no-i18n>" + esc(dayName(x.day, true)) + '</span><span class="hp-day" role="img" data-no-i18n aria-label="' + esc(x.spans.map(function (s) { return at(s[0]) + "–" + at(s[1]); }).join(", ") || "—") + '" title="' + esc(x.spans.map(function (s) { return at(s[0]) + "–" + at(s[1]); }).join(", ")) + '">' + x.spans.map(function (s) {
          return '<span style="left:' + (s[0] / 14.4).toFixed(2) + "%;width:" + Math.max(0.4, (s[1] - s[0]) / 14.4).toFixed(2) + '%"></span>'; }).join("") + '</span><span class="num">' + (x.seconds ? hm(x.seconds) : "Off") + (who.length > 1 ? '<div class="cell-sub">' + who.map(function (w) { return raw(w) + " " + hm(x.people[w]); }).join(" · ") + "</div>" : "") + "</span></li>";
      }).join("") + '</ul><div class="hp-hours" data-no-i18n aria-hidden="true"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>';
    }, function (e) { front.innerHTML = UI.errorBox(e); diary.innerHTML = ""; });
  }

  /* ---------- rescue drive ---------- */
  function rescue(host) {
    host.innerHTML = UI.card("A USB drive for the day the PC does not start", '<p class="modal-text">With it you can repair Windows, take away an update or save your files, also when the PC shows only a black screen. Make it now: when the PC does not start it is too late.</p><div data-steps>' + UI.loading() + "</div>");
    var box = host.querySelector("[data-steps]"), last = null, was = false;
    function load() {
      return API.get("/rescue").then(function (d) {
        last = d;
        var ready = d.drives.filter(function (x) { return x.starts; }), may = can("run.integrity.safe");
        box.innerHTML = (d.environment === false ? note("warning", "alert", "<strong>The recovery environment of Windows is off.</strong><br><span>Without it the drive cannot be made: turn it on first.</span><br><button class=\"btn btn-sm\" type=\"button\" data-run=\"integrity.recovery_enable\">Turn on the recovery environment</button>") : "") +
          '<ol class="hp-steps"><li class="' + (ready.length ? "done" : "") + '"><h3>Create the drive</h3><p>Connect an empty USB drive: 1 GB is enough, 32 GB if you also want to install Windows again from it. <strong>Everything on it is deleted.</strong> The program of Windows makes it and guides you.</p>' +
          (d.screen ? UI.button("Open the program of Windows", "data-wizard" + (may ? "" : " disabled"), ready.length ? "" : "btn-primary", "external") : '<p class="cell-sub">The console runs in the background and cannot open a window: look for "Create a recovery drive" in Start.</p>') + "</li>" +
          '<li class="' + (ready.some(function (x) { return x.tools; }) ? "done" : "") + '"><h3>Add the rescue menu</h3><p>A simple menu, with the drivers of the network and of the disks of this PC. Nothing else on the drive is touched.</p>' +
          (d.admin ? "" : note("info", "shield", "Start the console as administrator to add the menu.")) + (d.drives.length ? '<ul class="hp-list">' + d.drives.map(function (x) {
            return '<li class="hp-drive">' + UI.icon("usb") + '<div class="grow"><strong><span>USB drive</span> ' + raw(x.letter + ":" + (x.label ? " " + x.label : "")) + '</strong><div class="cell-sub"><span>' + esc(UI.formatBytes(x.bytes)) + "</span> · <span>" + (x.setup ? "Installs Windows, also good for repairs" : x.starts ? "Starts a PC" : "A PC does not start from this drive") + "</span>" + (x.tools ? " · <span>With the rescue menu</span>" : "") + "</div></div>" +
              (x.starts ? UI.button(x.tools ? "Write the menu again" : "Add the menu", 'data-tools="' + esc(x.letter) + '"' + (d.admin && may ? "" : " disabled"), x.tools ? "btn-sm" : "btn-sm btn-primary") : "") + "</li>"; }).join("") + "</ul>" : '<p class="cell-sub">No USB drive is connected.</p>') +
          UI.button("Look for the drives again", "data-again", "btn-sm btn-ghost", "refresh") + '<div data-job aria-live="polite"></div></li>' +
          '<li><h3>Try it once</h3><p>Hold Shift and choose Restart, then "Use a device" and the USB drive. When you see the menu of the repairs it works: choose "Continue" to go back to Windows. Then keep the drive in a safe place.</p>' +
          '<p>If the disk is encrypted the repairs ask for the recovery key, 48 digits.</p><a href="https://account.microsoft.com/devices/recoverykey" target="_blank" rel="noopener noreferrer">Find my recovery key</a></li></ol>';
        job(was);
      }, function (e) { box.innerHTML = UI.errorBox(e); });
    }
    function job(started) {
      var out = box.querySelector("[data-job]"), seen = !!started, shown = "";
      was = false;
      if (!can("view.updates")) return;
      Speed220.follow(out, 1500, function () {
        return API.get("/updates/job").then(function (s) {
          var mine = s.items.length && s.items[0].id === "integrity.rescue";
          if (!mine || JSON.stringify(s) === shown) return mine && s.active;
          shown = JSON.stringify(s);
          out.innerHTML = s.active ? UI.loading("Copying the menu and the drivers…") : "";
          if (seen && !s.active) { UI.toast(s.items[0].text || "Done.", s.items[0].state === "done" ? "ok" : "error"); load(); }
          seen = s.active;
          return s.active;
        });
      });
    }
    host.addEventListener("click", function (e) {
      if (e.target.closest("[data-again]")) { load(); return; }
      var b = e.target.closest("[data-wizard]");
      if (b) {
        busy(b, true);
        API.post("/rescue/wizard", {}).then(function (r) { UI.toast(r.preview ? "Preview mode: nothing was opened." : "The program of Windows is open on the desktop of this PC: come back here when it has finished.", "info"); }, fail).then(function () { busy(b, false); });
        return;
      }
      b = e.target.closest("[data-tools]");
      if (!b) return;
      busy(b, true);
      start("/rescue/tools", { drive: b.getAttribute("data-tools"), lang: I18N.lang() }, "safe").then(function (r) {
        busy(b, false);
        if (r.preview) { UI.toast("Preview mode: nothing was changed.", "info"); return; }
        was = true;
        job(true);
      }, function (err) { busy(b, false); fail(err); });
    });
    load();
  }

  function tab(id, label, icon, run) {
    return { TAB: { id: id, label: label, icon: icon }, html: '<div class="sp-tab" data-tab-group="' + id + '" data-help="' + id + '"></div>', render: function (el) {
      var host = el.querySelector('[data-help="' + id + '"]');
      Speed220.whenSeen(host, function () { run(host); });
    } };
  }
  window.Help223 = { printers: tab("printers", "Printers", "printer", printers), usage: tab("usage", "Time of use", "users", usage), rescue: tab("rescue", "Rescue drive", "usb", rescue), hm: hm };
})();
