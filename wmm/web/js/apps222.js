/* 2.22, Applications: several programs uninstalled together with what they leave behind; the tab New PC with the packs of
   programs to install and the file that brings programs, Wi-Fi and preferences from the old PC. The lists run in the agent:
   the page only asks where they are, so closing it stops nothing. */
(function () {
  "use strict";
  var esc = UI.esc, busy = Speed220.busy, fail = Speed220.fail;
  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function extras(risk) { return Auth.runExtras([{ risk: risk || "moderate", kind: "fix" }], App.state.info); }
  function many(n, one, more) { return n + " " + (n === 1 ? one : more || one + "s"); }
  function simulated(r) { if (r && r.preview) UI.toast("Preview mode: nothing was changed.", "info"); return !!(r && r.preview); }
  function checked(box, name) { return Array.prototype.map.call(box.querySelectorAll('input[name="' + name + '"]:checked'), function (i) { return i.value; }); }

  /* ---------- a list that goes on by itself ---------- */
  var TONE = { waiting: "skipped", running: "running", done: "ok", kept: "warning", failed: "error", skipped: "skipped" };
  var WORD = { waiting: "Waiting", running: "In progress", done: "Done", kept: "Still there", failed: "Not done", skipped: "Not started" };
  function queue(state, words) {  // `words`: the names are sentences of the console, not programs
    var n = state.items.filter(function (i) { return i.state !== "waiting" && i.state !== "running"; }).length, all = state.items.length;
    return (all > 1 ? '<div class="big-progress" role="progressbar" aria-valuemin="0" aria-valuemax="' + all + '" aria-valuenow="' + n + '" aria-label="Progress"><div style="width:' + Math.round(100 * n / all) + '%"></div></div>' : "") +
      '<ol class="care-queue">' + state.items.map(function (i) {
        return '<li class="' + i.state + '">' + (i.state === "running" ? '<span class="spinner" aria-hidden="true"></span>' : UI.statusIcon(TONE[i.state])) + '<div><strong' + (words ? "" : " data-no-i18n") + '>' + esc(i.name) + "</strong>" +
          (i.text ? '<span class="cell-sub">' + esc(i.text) + "</span>" : "") + '</div><span class="cell-sub">' + WORD[i.state] + "</span></li>";
      }).join("") + "</ol>";
  }
  function outcome(state, verb) {
    var ok = state.items.filter(function (i) { return i.state === "done"; }).length;
    UI.toast(ok + " of " + many(state.items.length, "program") + " " + verb + ".", ok === state.items.length ? "ok" : "warning");
  }

  /* ---------- uninstall several programs ---------- */
  var chosenKinds = { runtime: 1, system: 1, antivirus: 1 };
  function uninstall(list, panel, rescan) {
    var ready = list.filter(function (a) { return a.uninstall && !a.broken; }), left = list.length - ready.length;
    if (!ready.length) { UI.toast("These programs have no uninstaller.", "warning"); return Promise.resolve(false); }
    var delicate = ready.filter(function (a) { return chosenKinds[a.category]; }), ask = ready.filter(function (a) { return !a.quiet; }).length;
    var body = '<p class="modal-text">They are removed one after the other, then the console looks for what they left behind.</p><ul class="care-names">' + ready.map(function (a) { return "<li>" + raw(a.name) + "</li>"; }).join("") + "</ul>" +
      (ask ? note("info", "info", "<span>" + (ask === 1 ? "1 of them opens its own window" : ask + " of them open their own window") + ": answer there to go on.</span>") : "") +
      (delicate.length ? note("warning", "alert", "<span>Other programs or devices may need these:</span> " + delicate.map(function (a) { return raw(a.name); }).join(", ")) : "") +
      (left ? '<p class="cell-sub">' + left + " without an uninstaller " + (left === 1 ? "stays" : "stay") + " out.</p>" : "");
    return UI.modal("Uninstall " + many(ready.length, "program"), body, [{ label: "Cancel", cls: "btn-ghost" }, { label: "Uninstall", cls: "btn-danger", value: function () { return true; } }]).then(function (ok) {
      if (!ok) return false;
      return extras().then(function (extra) {
        return UI.withRestorePoint("/apps/bulk", Object.assign({ confirmed: true, ids: ready.map(function (a) { return a.id; }) }, extra));
      }).then(function (r) { if (!simulated(r)) follow(panel, rescan, true); return true; }, function (e) { if (e.cancelled) UI.toast(e.message, "info"); else fail(e); return false; });
    });
  }
  function leftovers(d) {
    if (!d.leftovers.length) return "";
    return '<h3>What was left behind</h3><div class="leftover-list">' + d.leftovers.map(function (l) {
      var keep = l.kind === "folder" && /\\AppData\\/i.test(l.path);  // settings: they matter if the program comes back
      return '<label class="check"><input type="checkbox" name="left" value="' + esc(l.id) + '"' + (keep ? "" : " checked") + '> <span><span class="badge">' + (l.kind === "folder" ? "Folder" : "Registry key") + '</span> <span class="cell-mono" data-no-i18n>' + esc(l.path) + "</span>" +
        ' <span class="cell-sub">' + raw(l.program) + (l.size_mb ? " · " + esc(UI.formatBytes(l.size_mb * 1048576)) : "") + "</span>" + (keep ? ' <span class="cell-sub">(settings)</span>' : "") + "</span></label>";
    }).join("") + '</div><p class="cell-sub">Folders go to the Recycle Bin; registry keys are deleted with a backup (Registry › Backups).</p>';
  }
  function follow(panel, rescan, started) {
    var was = started || null, shown = "";
    function close() { API.post("/apps/bulk/stop").then(rescan, rescan); }  // the list is over: the agent forgets it
    Speed220.follow(panel, 1500, function () {
      return API.get("/apps/bulk").then(function (d) {
        if (!d.items.length || (was === null && !d.active && !d.leftovers.length)) { panel.innerHTML = ""; return false; }
        if (JSON.stringify(d) === shown) return d.active;  // nothing new: do not touch what the person is reading
        shown = JSON.stringify(d);
        panel.innerHTML = UI.card(d.active ? "Uninstalling" : "Uninstalled", queue(d) + (d.active ? "" : leftovers(d)) + '<div class="page-actions">' + (d.active ?
          UI.button("Go on with the next one", "data-bulk-skip", "btn-sm") + UI.button(d.stopping ? "Stopping after this one" : "Stop after this one", "data-bulk-stop" + (d.stopping ? " disabled" : ""), "btn-sm btn-ghost") :
          (d.leftovers.length ? UI.button("Remove the selected", "data-bulk-clean", "btn-sm btn-primary", "trash") : "") + UI.button("Close", "data-bulk-close", "btn-sm btn-ghost")) + "</div>");
        if (was && !d.active) { outcome(d, "uninstalled"); }
        was = d.active;
        return d.active;
      });
    });
    panel.onclick = function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-bulk-skip")) { busy(b, true); API.post("/apps/bulk/skip").catch(fail); }
      else if (b.hasAttribute("data-bulk-stop")) { busy(b, true); API.post("/apps/bulk/stop").catch(fail); }
      else if (b.hasAttribute("data-bulk-close")) close();
      else if (b.hasAttribute("data-bulk-clean")) {
        var ids = checked(panel, "left");
        if (!ids.length) { UI.toast("Select at least one leftover.", "info"); return; }
        busy(b, true);
        API.post("/apps/bulk/leftovers", { ids: ids }).then(function (r) {
          if (!simulated(r)) UI.toast(r.removed.length + " leftover(s) removed" + (r.errors.length ? ", " + r.errors.length + " could not be removed (in use?)" : "") + ".", r.errors.length ? "warning" : "ok");
          close();
        }, function (err) { busy(b, false); fail(err); });
      }
    };
  }

  /* ---------- packs ---------- */
  function present(name, names) {
    var word = new RegExp("(^|[^\\w])" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "($|[^\\w])", "i");
    return names.some(function (n) { return word.test(n); });
  }
  function packs(host, d, rescan) {
    var names = d.apps.concat(d.store).map(function (a) { return a.name; }), mine = can("apps.manage");
    return API.get("/apps/packs").then(function (p) {
      host.innerHTML = '<p class="modal-text">Tick the programs you want: they are downloaded from their makers with winget and installed one after the other, without advertising and without questions.</p>' +
        '<form data-packs><div class="care-packs">' + p.packs.map(function (k) {
          var free = k.programs.filter(function (x) { return !present(x.name, names); });
          return '<fieldset><legend>' + esc(k.name) + '</legend><p class="cell-sub">' + esc(k.about) + "</p>" + k.programs.map(function (x) {
            var here = present(x.name, names);
            return '<label class="check"><input type="checkbox" name="program" value="' + esc(x.id) + '"' + (here || !mine ? " disabled" : "") + "> " + raw(x.name) + (here ? ' <span class="cell-sub">already installed</span>' : "") + "</label>";
          }).join("") + (free.length > 1 && mine ? UI.button("Select all", "data-pack-all", "btn-sm btn-ghost") : "") + "</fieldset>";
        }).join("") + '</div><div class="sp-ask"><label class="grow">Another program, with its winget identifier<input name="other" placeholder="Maker.Program" autocomplete="off" spellcheck="false" pattern="[A-Za-z0-9][\\w+\\-]*(\\.[\\w+\\-]+)+"></label>' +
        '<button class="btn btn-primary" type="submit"' + (mine ? "" : " disabled") + ">" + UI.icon("download") + "<span data-packs-count>Install</span></button></div></form><div data-packs-state aria-live=\"polite\"></div>";
      var form = host.querySelector("form"), out = host.querySelector("[data-packs-state]"), label = form.querySelector("[data-packs-count]");
      function count() { var n = checked(form, "program").length + (form.other.value.trim() ? 1 : 0); label.textContent = n ? "Install " + many(n, "program") : "Install"; }
      form.addEventListener("input", count);
      form.addEventListener("click", function (e) {
        var b = e.target.closest("[data-pack-all]");
        if (!b) return;
        b.closest("fieldset").querySelectorAll("input:not(:disabled)").forEach(function (i) { i.checked = true; });
        count();
      });
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var ids = checked(form, "program").concat(form.other.value.trim() ? [form.other.value.trim()] : []), b = form.querySelector("[type=submit]");
        if (!ids.length) { UI.toast("Tick at least one program.", "info"); return; }
        UI.confirm("Install " + many(ids.length, "program"), "Each program is downloaded and installed with the settings its maker suggests, accepting its licence. You can go on using the PC.", { ok: "Install" }).then(function (ok) {
          if (!ok) return;
          busy(b, true);
          extras().then(function (extra) { return API.post("/apps/packs", Object.assign({ confirmed: true, ids: ids }, extra)); })
            .then(function (r) { busy(b, false); if (!simulated(r)) installs(out, rescan); }, function (err) { busy(b, false); fail(err); });
        });
      });
      if (p.state.active) installs(out, rescan);
    }, function (e) { host.innerHTML = UI.errorBox(e); });
  }
  function installs(out, rescan) {
    out.onclick = function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-packs-stop")) { busy(b, true); API.post("/apps/packs/stop").catch(fail); } else rescan();
    };
    var shown = "";
    Speed220.follow(out, 1500, function () {
      return API.get("/apps/packs").then(function (p) {
        var s = p.state;
        if (!s.items.length) return false;
        if (JSON.stringify(s) === shown) return s.active;
        shown = JSON.stringify(s);
        out.innerHTML = "<h3>" + (s.active ? "Installing" : "Installation finished") + "</h3>" + queue(s) + '<div class="page-actions">' +
          (s.active ? UI.button(s.stopping ? "Stopping after this one" : "Stop after this one", "data-packs-stop" + (s.stopping ? " disabled" : ""), "btn-sm btn-ghost") : UI.button("Read the programs again", "data-packs-done", "btn-sm", "refresh")) + "</div>";
        if (!s.active) outcome(s, "installed");
        return s.active;
      });
    });
  }

  /* ---------- from the old PC ---------- */
  var PARTS = [["programs", "Programs", "the list, to install them again"], ["wifi", "Wi-Fi networks", "with their passwords"], ["printers", "Printers of the network", "those shared by another PC"],
    ["drives", "Folders of the network", "the ones with a letter, like Z:"], ["preferences", "Preferences of Windows", "Explorer, taskbar, colors"], ["console", "Settings of this console", "without passwords and accounts"]];
  function read(file) {
    return new Promise(function (ok, ko) {
      var r = new FileReader();
      r.onload = function () { ok(String(r.result).split(",")[1] || ""); };
      r.onerror = function () { ko(new Error("The file cannot be read.")); };
      r.readAsDataURL(file);
    });
  }
  function save(name, b64) {
    var bytes = Uint8Array.from(atob(b64), function (c) { return c.charCodeAt(0); }), a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
    a.download = name;
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }
  function move(host, rescan, showInstalls) {
    if (!["apps.manage", "settings.edit", "run.network.moderate"].every(can)) { host.innerHTML = note("info", "shield", "<span>Your role does not allow this: the file holds the passwords of the Wi-Fi.</span>"); return; }
    host.innerHTML = '<p class="modal-text">On the old PC make the file, take it to the new one on a USB drive, open it there. Documents and photos are not inside: copy them with a backup or with OneDrive.</p><div class="net-two"><section><h3>1. On the old PC</h3><form data-move-out>' +
      PARTS.filter(function (p) { return p[0] !== "console" || can("data.backup"); }).map(function (p) { return '<label class="check"><input type="checkbox" name="part" value="' + p[0] + '" checked> <span><strong>' + p[1] + '</strong> <span class="cell-sub">' + p[2] + "</span></span></label>"; }).join("") +
      '<div class="sp-ask"><label class="grow">Password of the file, at least 12 characters<input name="password" type="password" minlength="12" required autocomplete="new-password"></label><button class="btn btn-primary" type="submit">' + UI.icon("download") + "Create the file</button></div></form><div data-move-made aria-live=\"polite\"></div></section>" +
      '<section><h3>2. On the new PC</h3><form data-move-in><div class="sp-ask"><label class="grow">File made on the old PC<input name="file" type="file" accept=".wmmpc" required></label><label class="grow">Password of the file<input name="password" type="password" required autocomplete="off"></label>' +
      '<button class="btn btn-primary" type="submit">' + UI.icon("folder") + "Open the file</button></div></form><div data-move-what aria-live=\"polite\"></div></section></div>";
    var made = host.querySelector("[data-move-made]"), what = host.querySelector("[data-move-what]"), opened = null;
    function group(title, name, rows) {
      return rows.length ? '<fieldset class="care-group"><legend>' + title + "</legend>" + rows.map(function (r) { return '<label class="check"><input type="checkbox" name="' + name + '" value="' + esc(r[0]) + '" checked> <span>' + r[1] + "</span></label>"; }).join("") + "</fieldset>" : "";
    }
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target, b = f.querySelector("[type=submit]");
      if (f.hasAttribute("data-move-out")) {
        var parts = checked(f, "part");
        if (!parts.length) { UI.toast("Choose what to take to the new PC.", "info"); return; }
        busy(b, true);
        made.innerHTML = UI.loading("Reading this PC: about half a minute…");
        API.post("/pc-move/export", { parts: parts, password: f.password.value }).then(function (r) {
          busy(b, false);
          f.password.value = "";
          save(r.name, r.file);
          var s = r.summary;
          made.innerHTML = note("info", "check", "<strong>" + raw(r.name) + "</strong><br><span>" + many(s.programs.length, "program") + "</span> · <span>" + many(s.wifi.length, "Wi-Fi network") + "</span> · <span>" + many(s.printers.length, "printer") + "</span> · <span>" + many(s.drives.length, "folder") + "</span> · <span>" + many(s.preferences.length, "preference") + "</span>" +
            "<br><span>Without the password nobody can open it, not even you: write it down.</span>") + (r.missing.length ? note("warning", "alert", r.missing.map(function (m) { return "<div>" + esc(m) + "</div>"; }).join("")) : "");
        }, function (err) { busy(b, false); made.innerHTML = UI.errorBox(err); });
      } else if (f.hasAttribute("data-move-in")) {
        busy(b, true);
        read(f.file.files[0]).then(function (file) {
          opened = { file: file, password: f.password.value };
          return API.post("/pc-move/inspect", opened);
        }).then(function (s) {
          busy(b, false);
          what.innerHTML = '<form data-move-do><p class="modal-text"><span>File of</span> <strong data-no-i18n>' + esc(s.pc || "?") + "</strong> · " + esc(UI.formatDate(s.date)) + "</p>" +
            group("Programs", "programs", s.programs.map(function (p) { return [p, raw(p)]; })) + group("Wi-Fi networks", "wifi", s.wifi.map(function (w) { return [w.ssid, raw(w.ssid)]; })) +
            group("Printers of the network", "printers", s.printers.map(function (p) { return [p, raw(p)]; })) + group("Folders of the network", "drives", s.drives.map(function (x) { return [x.letter, raw(x.letter + ": " + x.path)]; })) +
            group("Preferences of Windows", "preferences", s.preferences.map(function (p) { return [p.id, esc(p.name)]; })) + (s.console && can("data.backup") ? '<label class="check"><input type="checkbox" name="console" checked> <span>Settings of this console</span></label>' : "") +
            '<div class="page-actions"><button class="btn btn-primary" type="submit">' + UI.icon("check") + "Bring to this PC</button></div></form>";
        }, function (err) { busy(b, false); what.innerHTML = UI.errorBox(err); });
      } else {
        var choices = { console: !!(f.console && f.console.checked) };
        ["programs", "wifi", "printers", "drives", "preferences"].forEach(function (k) { choices[k] = checked(f, k); });
        busy(b, true);
        extras().then(function (extra) { return API.post("/pc-move/apply", Object.assign({ confirmed: true, choices: choices }, opened, extra)); }).then(function (r) {
          busy(b, false);
          opened = null;
          if (r.preview || (r.installs && r.installs.preview)) { what.innerHTML = ""; UI.toast("Preview mode: nothing was changed.", "info"); return; }
          Clarity.changed(many(r.done, "setting") + " brought to this PC.", r, r.errors.length ? "warning" : "ok");
          what.innerHTML = (r.done ? note("info", "check", "<span>" + many(r.done, "setting") + " brought to this PC.</span> <span>Some show after the next sign-in.</span>") : "") + (r.errors.length ? note("warning", "alert", r.errors.map(function (x) { return "<div data-no-i18n>" + esc(x) + "</div>"; }).join("")) : "");
          if (r.installs) showInstalls();
        }, function (err) { busy(b, false); fail(err); });
      }
    });
  }

  window.Apps222 = {
    TAB: { id: "newpc", label: "New PC", icon: "sparkle" },
    html: '<div class="sp-tab" data-tab-group="programs" data-plus-host></div><div class="sp-tab" data-tab-group="newpc" data-newpc></div>',
    queue: queue, uninstall: uninstall, follow: follow,
    render: function (root, d, rescan) {
      var host = root.querySelector("[data-newpc]");
      Speed220.whenSeen(host, function () {
        host.innerHTML = UI.card("Programs to install together", "<div data-packs-box>" + UI.loading() + "</div>") + UI.card("Move to a new PC", "<div data-move-box></div>");
        packs(host.querySelector("[data-packs-box]"), d, rescan);
        move(host.querySelector("[data-move-box]"), rescan, function () {
          var out = host.querySelector("[data-packs-state]");
          if (out) { installs(out, rescan); out.scrollIntoView({ block: "center" }); }
        });
      });
    }
  };
})();
