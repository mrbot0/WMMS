/* 2.20: two tabs of Storage. Find files: any file by name, who keeps it locked, its earlier versions. Move to another
   disk: heavy games and folders go to a disk with more room and keep working from where they were. */
(function () {
  "use strict";
  var esc = UI.esc, busy = Speed220.busy, fail = Speed220.fail;
  function can(p) { return !window.Auth || Auth.can(p); }
  function path(p) { return '<span class="cell-mono" data-no-i18n>' + esc(p) + "</span>"; }
  // The rules of Settings › Runs (reason, name of the PC, high-risk changes blocked) hold for these changes too.
  function send(url, risk, body) {
    return Auth.runExtras([{ risk: risk, kind: "fix" }], App.state.info).then(function (extra) { return API.post(url, Object.assign({ confirmed: true }, body, extra)); });
  }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }

  /* ---------- find ---------- */
  var KINDS = [["", "Everything"], ["documents", "Documents"], ["pictures", "Pictures"], ["videos", "Videos"], ["music", "Music"], ["archives", "Archives"], ["programs", "Programs"], ["folders", "Folders"]];
  function find(host) {
    host.innerHTML = UI.card("Find a file", '<form class="sp-ask" data-find role="search"><label class="grow">Name, or a part of it<input name="q" type="search" minlength="2" maxlength="120" required autocomplete="off" placeholder="budget 2026, *.pdf"></label>' +
      '<label>Kind<select name="kind">' + KINDS.map(function (k) { return '<option value="' + k[0] + '">' + k[1] + "</option>"; }).join("") + '</select></label><button class="btn btn-primary" type="submit">' + UI.icon("search") + 'Find</button></form><div data-found aria-live="polite"></div>') +
      '<div class="grid grid-2">' + UI.card("Who is using this file?", '<p class="modal-text">Windows says a file or a folder is in use: here is which program keeps it.</p><form class="sp-ask" data-lock><label class="grow">File or folder<input name="path" required placeholder="C:\\…" autocomplete="off" spellcheck="false"></label>' +
        '<button class="btn" type="submit">Look</button></form><div data-locked aria-live="polite"></div>') +
      UI.card("Earlier versions of a file", '<p class="modal-text">A file changed or deleted by mistake is often still in the restore points. For a folder, the files that are no longer there.</p><form class="sp-ask" data-old><label class="grow">File or folder<input name="path" required placeholder="C:\\…" autocomplete="off" spellcheck="false"></label>' +
        '<button class="btn" type="submit">Look</button></form><div data-versions aria-live="polite"></div>') + "</div>";
    var out = host.querySelector("[data-found]"), locked = host.querySelector("[data-locked]"), old = host.querySelector("[data-versions]");

    function search(q, kind) {
      out.innerHTML = UI.loading();
      return API.post("/files/search", { q: q, kind: kind }).then(function (d) {
        out.innerHTML = '<p class="muted small">' + (d.source === "disk" ? esc(d.files.toLocaleString(I18N.locale()) + " files looked at in " + (d.ms < 1000 ? d.ms + " ms" : (d.ms / 1000).toFixed(1) + " s")) :
          "From the index of Windows Search: some folders are not in it. As administrator the console looks at the whole disk.") + (d.more ? " · <span>only the first 200 are shown</span>" : "") + '</p><div data-list></div>';
        Components.dataTable(out.querySelector("[data-list]"), {
          rows: d.results, exportName: "wmm-found-files", placeholder: "Filter…", pageSize: 10, empty: "No file with this name.",
          columns: [
            { key: "name", title: "File", render: function (r) { return (r.dir ? UI.icon("folder") + " " : "") + '<span class="cell-title" data-no-i18n>' + esc(r.name) + "</span>"; } },
            { key: "folder", title: "Folder", render: function (r) { return path(r.folder); } },
            { key: "size", title: "Size", cls: "num", render: function (r) { return r.size == null ? "—" : esc(UI.formatBytes(r.size)); } },
            { key: "modified", title: "Changed", render: function (r) { return r.modified ? esc(UI.formatDate(r.modified)) : "—"; } },
            { key: "path", title: "", sortable: false, render: function (r) {
              return '<div class="row-actions">' + UI.button("Show", 'data-show="' + esc(r.path) + '" title="Show in its folder"', "btn-sm", "folder") + UI.button("Who uses it", 'data-who="' + esc(r.path) + '"', "btn-sm btn-ghost") +
                UI.button("Versions", 'data-ver="' + esc(r.path) + '"', "btn-sm btn-ghost") + "</div>"; } }
          ]
        });
      }, function (e) { out.innerHTML = UI.errorBox(e); });
    }
    function who(p) {
      host.querySelector("[data-lock]").path.value = p;
      locked.innerHTML = UI.loading();
      return API.post("/files/locks", { path: p }).then(function (d) {
        locked.innerHTML = (d.programs.length ? UI.table([{ title: "Program" }, { title: "" }], d.programs.map(function (x) {
          return ['<span class="cell-title" data-no-i18n>' + esc(x.name) + '</span><div class="cell-sub" data-no-i18n>' + esc(x.exe + " · " + x.pid) + "</div>", x.own ? "<span>This console</span>" : x.critical || !can("processes.control") ? "<span>" +
            (x.critical ? "Part of Windows: it is not closed" : "") + "</span>" : UI.button("Close the program", 'data-end="' + x.pid + '" data-exe="' + esc(x.exe) + '"', "btn-sm", "x")];
        })) : note("info", "check", "<strong>No program is using it.</strong>" + (d.partial ? "<br><span>Only the first 3000 files of the folder were looked at.</span>" : ""))) +
          (d.running.length ? note("", "info", "<span>Programs running from this folder:</span> <span data-no-i18n>" + esc(d.running.join(", ")) + "</span>") : "") +
          (!d.folder && can("run.storage.high") ? '<p class="page-actions">' + UI.button("Delete it at the next restart", 'data-later="' + esc(d.path) + '"', "btn-sm btn-ghost", "trash") + "</p>" : "");
      }, function (e) { locked.innerHTML = UI.errorBox(e); });
    }
    function versions(p) {
      host.querySelector("[data-old]").path.value = p;
      old.innerHTML = UI.loading();
      return API.post("/files/versions", { path: p }).then(function (d) {
        var copy = function (file, when) { return UI.button("Copy here", 'data-copy="' + esc(when) + '" data-file="' + esc(file) + '" title="Next to the original, with another name"', "btn-sm", "copy"); };
        if (!d.copies) { old.innerHTML = note("", "info", "This disk has no restore points: turn on System Protection to have them from now on."); return; }
        old.innerHTML = d.folder ? UI.table([{ title: "File no longer there" }, { title: "Changed" }, { title: "Size", cls: "num" }, { title: "" }], d.missing.map(function (f) {
          return ['<span data-no-i18n>' + esc(f.name) + "</span>", esc(UI.formatDate(f.modified)), esc(UI.formatBytes(f.size)), copy(f.path, f.copy)];
        }), "No file is missing from this folder.") : UI.table([{ title: "Changed" }, { title: "Size", cls: "num" }, { title: "Seen on" }, { title: "" }], d.versions.map(function (v) {
          return [esc(UI.formatDate(v.modified)), esc(UI.formatBytes(v.size)), esc(UI.formatDate(v.copy)), v.same ? "<span>The one you have now</span>" : copy(d.path, v.copy)];
        }), "No earlier version of this file.");
      }, function (e) { old.innerHTML = UI.errorBox(e); });
    }
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target;
      if (f.hasAttribute("data-find")) search(f.q.value.trim(), f.kind.value);
      else if (f.hasAttribute("data-lock")) who(f.path.value.trim());
      else versions(f.path.value.trim());
    });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-show],[data-who],[data-ver],[data-end],[data-later],[data-copy]");
      if (!b) return;
      if (b.hasAttribute("data-show")) return API.post("/files/reveal", { path: b.getAttribute("data-show") }).then(null, fail);
      if (b.hasAttribute("data-who")) return who(b.getAttribute("data-who")).then(function () { locked.closest(".card").scrollIntoView({ block: "center" }); });
      if (b.hasAttribute("data-ver")) return versions(b.getAttribute("data-ver")).then(function () { old.closest(".card").scrollIntoView({ block: "center" }); });
      if (b.hasAttribute("data-end")) {
        var exe = b.getAttribute("data-exe"), target = host.querySelector("[data-lock]").path.value;
        return UI.confirm("Close " + exe, "What is not saved in this program is lost. Close it from its own window if you can.", { ok: "Close the program", danger: true }).then(function (ok) {
          if (ok) API.post("/processes/" + b.getAttribute("data-end") + "/end", { name: exe }).then(function (r) { UI.toast(r.preview ? "Preview mode: nothing was changed." : "Program closed.", "ok"); setTimeout(function () { who(target); }, 600); }, fail);
        });
      }
      if (b.hasAttribute("data-later")) {
        return UI.confirm("Delete at the next restart", b.getAttribute("data-later") + " is deleted by Windows when the PC restarts. It does not go to the Recycle Bin and cannot be undone.", { ok: "Delete at the restart", danger: true }).then(function (ok) {
          if (ok) send("/files/delete-later", "high", { path: b.getAttribute("data-later") }).then(function (r) { UI.toast(r.preview ? "Preview mode: nothing was changed." : "The file goes away at the next restart.", "ok"); }, fail);
        });
      }
      busy(b, true);
      send("/files/restore", "moderate", { path: b.getAttribute("data-file"), copy: b.getAttribute("data-copy") }).then(function (r) {
        busy(b, false);
        UI.toast(r.preview ? "Preview mode: nothing was changed." : "Copied next to the original, with its date in the name.", "ok", r.path ? { label: "Show", run: function () { API.post("/files/reveal", { path: r.path }).then(null, fail); } } : null);
      }, function (err) { busy(b, false); fail(err); });
    });
  }

  /* ---------- move ---------- */
  var STEP = { copy: "Copying the files", check: "Comparing the copy with the original", link: "Putting the link in its place", clean: "Freeing the space of the original", done: "Done" };
  function move(host) {
    var view = null, found = null;
    function others() { return view.disks.filter(function (d) { return d.ok; }); }
    function progress(s) {
      if (!s.path) return "";
      if (!s.active) {
        return s.error ? note("error", "alert", "<strong>The folder was not moved</strong><br>" + esc(s.error)) :
          note("info", "check", "<strong>" + (s.back ? "Moved back." : "Moved: it works from where it was.") + "</strong><br>" + path(s.back ? s.target : s.path) +
            (s.left_behind.length ? "<br><span>Some files were in use and stayed in the old folder: delete them after a restart.</span>" : ""));
      }
      return '<div class="sp-moving"><strong>' + STEP[s.step] + "</strong> " + path(s.path) + '<div class="progress big-progress"><div style="width:' + (s.percent || (s.step === "copy" ? 2 : 99)) + '%"></div></div><p class="cell-sub">' +
        esc(UI.formatBytes(s.bytes)) + (s.percent != null ? " · " + s.percent + "%" : "") + (s.left != null ? " · <span>" + esc(s.left < 90 ? "less than two minutes left" : "about " + Math.round(s.left / 60) + " minutes left") + "</span>" : "") + "</p>" +
        (s.step === "copy" ? UI.button("Stop", "data-move-stop", "btn-sm", "x") : "") + "</div>";
    }
    function list() {
      if (!found) return '<p class="modal-text">Looks at the games of Steam, Epic and other launchers and at your heavy folders. It takes up to half a minute.</p>' + UI.button("Look for heavy games and folders", "data-move-find", "btn-primary", "search");
      return UI.table([{ title: "Folder" }, { title: "Size", cls: "num" }, { title: "" }], found.map(function (f, i) {
        return ['<span class="cell-title" data-no-i18n>' + esc(f.name) + '</span><div class="cell-sub"><span>' + esc(f.kind) + "</span> · " + path(f.path) + "</div>" + (f.problem ? '<div class="cell-sub text-error">' + esc(f.problem) + "</div>" : ""),
          f.partial ? "—" : esc(UI.formatBytes(f.bytes)), f.problem || f.partial || !can("run.storage.high") ? "" : UI.button("Move…", 'data-move="' + i + '"', "btn-sm", "storage")];
      }), "Nothing larger than 1 GB was found.");
    }
    function draw() {
      var s = view.state, room = others();
      host.innerHTML = (s.path ? UI.card("Move in progress", progress(s)) : "") +
        (room.length < 2 ? note("warning", "info", "<strong>This PC has only one disk.</strong><br><span>To move games and folders you need a second disk inside the PC, formatted NTFS. A USB disk is not enough: unplugged, the folder would disappear.</span>") : "") +
        UI.card("Move games and folders to another disk", '<p class="modal-text">The folder goes to the other disk and a link stays in its place: games, shortcuts and programs find it where it was. The original is deleted only after the copy has been compared.</p>' +
          (room.length > 1 ? '<div class="sp-disks">' + room.map(function (d) {
            var used = Math.round(100 * (1 - d.free / d.total));
            return '<div><strong data-no-i18n>' + d.letter + ':</strong><div class="bar-inline"><div style="width:' + used + "%;background:" + (used > 90 ? "var(--error)" : used > 80 ? "var(--warning)" : "var(--accent)") + '"></div></div><span class="cell-sub">' + esc(UI.formatBytes(d.free) + " free") + "</span></div>";
          }).join("") + "</div>" : "") + '<div data-move-list>' + list() + "</div>" +
          (room.length > 1 && can("run.storage.high") ? '<form class="sp-ask" data-move-other><label class="grow">Another folder<input name="path" required placeholder="C:\\…" autocomplete="off" spellcheck="false"></label><button class="btn" type="submit">Move…</button></form>' : "")) +
        (view.moved.length ? UI.card("Moved folders", UI.table([{ title: "Folder" }, { title: "Is on" }, { title: "Size", cls: "num" }, { title: "Moved" }, { title: "" }], view.moved.map(function (m) {
          return [path(m.from), path(m.to), esc(UI.formatBytes(m.bytes)), esc(UI.formatDate(m.date)), m.linked ? can("run.storage.high") ? UI.button("Move back", 'data-move-back="' + m.id + '"', "btn-sm") : "" : '<span class="text-error">The link is no longer there</span>'];
        }))) : "");
    }
    function load() { return API.get("/move").then(function (d) { view = d; draw(); return d; }, function (e) { host.innerHTML = UI.errorBox(e); }); }
    function watch() { Speed220.follow(host, 1500, function () { return load().then(function (d) { if (d && !d.state.active) found = null; return d && d.state.active; }); }); }
    function start(p) {
      var room = others().filter(function (d) { return d.letter !== p.charAt(0).toUpperCase(); });
      if (!room.length) { UI.toast("This PC has only one disk.", "warning"); return; }
      UI.modal("Move the folder", '<div class="form"><p class="modal-text">' + path(p) + "</p><label>Disk<select id=\"mv-disk\">" + room.map(function (d) { return '<option value="' + d.letter + '">' + d.letter + ": · " + esc(UI.formatBytes(d.free)) + "</option>"; }).join("") + "</select></label></div>",
        [{ label: "Cancel", cls: "btn-ghost" }, { label: "Next", cls: "btn-primary", value: function () { return document.getElementById("mv-disk").value; } }]).then(function (disk) {
        if (!disk) return;
        UI.toast("Measuring the folder…", "info");
        API.post("/move/check", { path: p, disk: disk }).then(function (c) {
          if (c.running.length) { UI.modal("Close these programs first", '<p class="modal-text">They run from this folder:</p><p data-no-i18n>' + esc(c.running.join(", ")) + "</p>", [{ label: "Close", cls: "btn-primary" }]); return; }
          UI.confirm("Move the folder", UI.formatBytes(c.bytes) + " go to " + c.target + ". Do not open it until the end. You can move it back from here.", { ok: "Move" }).then(function (ok) {
            if (ok) send("/move", "high", { path: p, disk: disk }).then(function (r) { if (r.preview) UI.toast("Preview mode: nothing was changed.", "info"); watch(); }, fail);
          });
        }, fail);
      });
    }
    host.addEventListener("submit", function (e) { e.preventDefault(); start(e.target.path.value.trim()); });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-move-find],[data-move],[data-move-back],[data-move-stop]");
      if (!b) return;
      if (b.hasAttribute("data-move-find")) { busy(b, true); return API.post("/move/candidates").then(function (d) { found = d.folders; draw(); }, function (err) { busy(b, false); fail(err); }); }
      if (b.hasAttribute("data-move")) return start(found[+b.getAttribute("data-move")].path);
      if (b.hasAttribute("data-move-stop")) { busy(b, true); return API.post("/move/stop").then(null, fail); }
      UI.confirm("Move the folder back", "The files return to where they were and the link goes away.", { ok: "Move back" }).then(function (ok) {
        if (ok) send("/move/" + b.getAttribute("data-move-back") + "/back", "high").then(function (r) { if (r.preview) UI.toast("Preview mode: nothing was changed.", "info"); watch(); }, fail);
      });
    });
    host.innerHTML = UI.loading();
    load().then(function (d) { if (d && d.state.active) watch(); });
  }

  window.Files220 = {
    TABS: [{ id: "files", label: "Find files", icon: "search" }, { id: "move", label: "Move to another disk", icon: "folder" }],
    html: '<div class="sp-tab" data-tab-group="files" data-sp="files"></div><div class="sp-tab" data-tab-group="move" data-sp="move"></div>',
    render: function (el) {
      [["files", find], ["move", move]].forEach(function (t) {
        var host = el.querySelector('[data-sp="' + t[0] + '"]');
        Speed220.whenSeen(host, function () { t[1](host); });
      });
    }
  };
})();
