/* 2.22, Updates: the tab Installed updates (take one away, pause the next ones) and the tab Copy of the drivers. Both jobs take
   minutes and run in the agent one at a time: the page asks where they are. */
(function () {
  "use strict";
  var esc = UI.esc, busy = Speed220.busy, fail = Speed220.fail;
  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function start(url, body, risk, point) {
    return Auth.runExtras([{ risk: risk, kind: "fix" }], App.state.info).then(function (extra) {
      var all = Object.assign({ confirmed: true }, body, extra);
      return point ? UI.withRestorePoint(url, all) : API.post(url, all);
    });
  }
  function stopped(e) { if (e.cancelled) UI.toast(e.message, "info"); else fail(e); }
  /* Where the job is; `after` runs when it ends while the page is open. `started`: just now by this page, so its end is told
     also when it was over before the first question. */
  function job(box, after, started) {
    var was = !!started, shown = "";
    Speed220.follow(box, 2000, function () {
      return API.get("/updates/job").then(function (s) {
        if (JSON.stringify(s) === shown) return s.active;  // nothing new: a screen reader does not repeat it
        shown = JSON.stringify(s);
        box.innerHTML = s.items.length && (s.active || was) ? Apps222.queue(s, true) + (s.active ? '<p class="cell-sub">It can take several minutes. You can use the PC, but do not turn it off.</p>' : "") : "";
        if (was && !s.active) after(s.items[0]);
        was = s.active;
        return s.active;
      });
    });
  }

  /* ---------- installed updates ---------- */
  var KIND = { "Update": "Update of Windows", "Security Update": "Security update of Windows", "Hotfix": "Correction of Windows" };
  function installed(host) {
    host.innerHTML = UI.card("Installed updates", '<p class="modal-text">If something stopped working after an update, you can take that update away. Then pause the next ones, or Windows installs it again.</p><div data-job aria-live="polite"></div><div data-list>' + UI.loading("Windows is listing its updates…") + "</div>") +
      UI.card("Pause the updates", '<p class="modal-text">The pause ends by itself. Use it only to wait for a better update: without updates the PC is less safe.</p><div class="page-actions">' + [7, 14, 35].map(function (n) { return UI.button(n + " days", 'data-pause="' + n + '"' + (can("run.updates.moderate") ? "" : " disabled"), "btn-sm"); }).join("") + "</div>");
    var list = host.querySelector("[data-list]"), box = host.querySelector("[data-job]");
    function load() {
      API.get("/updates/installed").then(function (d) {
        list.innerHTML = (d.admin ? "" : note("info", "shield", "<span>Start the console as administrator to remove an update.</span>")) + UI.table([{ title: "Installed update" }, { title: "Installed" }, { title: "" }], d.updates.map(function (u) {
          return ['<span class="cell-title"' + (u.title || !KIND[u.kind] ? " data-no-i18n" : "") + ">" + esc(u.title || KIND[u.kind] || u.kind || u.kb || u.package.split("~")[0]) + '</span><div class="cell-sub">' + (u.kb ? '<a class="cell-mono" href="https://support.microsoft.com/help/' + esc(u.kb.slice(2)) + '" target="_blank" rel="noopener noreferrer" data-no-i18n>' + esc(u.kb) + "</a>" : "") + "</div>",
            u.date ? esc(UI.formatDate(u.date, false)) : "—", u.package && can("run.updates.high") ? UI.button("Remove", 'data-remove="' + esc(u.package) + '" data-kb="' + esc(u.kb) + '"', "btn-sm", "trash") : ""];
        }), "No update can be read.") + '<p class="cell-sub">Some updates are part of Windows for good: Windows itself refuses to remove them.</p>';
      }, function (e) { list.innerHTML = UI.errorBox(e); });
    }
    function done(item) {
      if (item.state === "done") UI.toast(item.text || "The update was removed.", "ok"); else UI.toast(item.text, "error");
      load();
    }
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-remove],[data-pause]");
      if (!b) return;
      if (b.hasAttribute("data-pause")) {
        var n = Number(b.getAttribute("data-pause"));
        UI.confirm("Pause the updates for " + n + " days", "Windows installs nothing until then. You can end the pause before in Settings › Windows Update.", { ok: "Pause them" }).then(function (ok) {
          if (!ok) return;
          busy(b, true);
          start("/updates/pause", { days: n }, "moderate").then(function (r) { busy(b, false); Clarity.changed(r.preview ? "Preview mode: nothing was changed." : "The updates are paused.", r, r.preview ? "info" : "ok"); }, function (err) { busy(b, false); fail(err); });
        });
        return;
      }
      var kb = b.getAttribute("data-kb");
      UI.confirm("Remove the update " + kb, "What the update repaired is open again, its security holes included. It takes several minutes and almost always asks for a restart. A restore point is made first.", { ok: "Remove", danger: true }).then(function (ok) {
        if (!ok) return;
        busy(b, true);
        start("/updates/remove", { package: b.getAttribute("data-remove"), kb: kb }, "high", true).then(function (r) { busy(b, false); if (r.preview) UI.toast("Preview mode: nothing was changed.", "info"); else job(box, done, true); }, function (err) { busy(b, false); stopped(err); });
      });
    });
    load();
    job(box, done);
  }

  /* ---------- drivers ---------- */
  function drivers(host) {
    host.innerHTML = UI.card("Copy of the drivers", '<p class="modal-text">Keeps the drivers that did not come with Windows: useful before installing Windows again, or to go back when a new driver works worse.</p><div data-job aria-live="polite"></div><div data-make></div>') + UI.card("Copies found", "<div data-list>" + UI.loading() + "</div>");
    var box = host.querySelector("[data-job]"), make = host.querySelector("[data-make]"), list = host.querySelector("[data-list]"), last = null;
    function load() {
      API.get("/drivers/backups").then(function (d) {
        last = d;
        make.innerHTML = (d.admin ? "" : note("info", "shield", "<span>Start the console as administrator to copy the drivers or put them back.</span>")) + '<form class="sp-ask"><label class="grow">Where to keep the copy<select name="place">' + d.places.map(function (p) {
          return '<option value="' + esc(p.id) + '">' + (p.id === "here" ? "This PC" : "Disk " + esc(p.id) + ":") + " · " + esc(UI.formatBytes(p.free)) + " free</option>";
        }).join("") + '</select></label><button class="btn btn-primary" type="submit"' + (d.admin && can("run.updates.safe") ? "" : " disabled") + ">" + UI.icon("download") + "Copy the drivers</button></form>" +
          (d.places.length < 2 ? '<p class="cell-sub">Connect a USB drive to keep the copy also when Windows is installed again.</p>' : "");
        list.innerHTML = UI.table([{ title: "Copy" }, { title: "Drivers", cls: "num" }, { title: "Size", cls: "num" }, { title: "" }], d.backups.map(function (b) {
          return ['<span class="cell-title">' + esc(UI.formatDate(b.date)) + '</span><div class="cell-sub cell-mono" data-no-i18n>' + esc(b.path) + "</div>", String(b.drivers.length), esc(UI.formatBytes(b.bytes)), d.admin ? '<span class="row-actions">' +
            (can("run.updates.high") ? UI.button("Put back", 'data-back="' + esc(b.id) + '"', "btn-sm") : "") + (can("run.updates.moderate") ? UI.button("Delete", 'data-del="' + esc(b.id) + '"', "btn-sm btn-ghost", "trash") : "") + "</span>" : ""];
        }), "No copy yet.");
      }, function (e) { list.innerHTML = UI.errorBox(e); });
    }
    function done(item) { UI.toast(item.text || "Done.", item.state === "done" ? "ok" : "error"); load(); }
    function go(url, body, risk, point, b) {
      busy(b, true);
      start(url, body, risk, point).then(function (r) { busy(b, false); if (r.preview) UI.toast("Preview mode: nothing was changed.", "info"); else job(box, done, true); }, function (err) { busy(b, false); stopped(err); });
    }
    host.addEventListener("submit", function (e) { e.preventDefault(); go("/drivers/backups", { place: e.target.place.value }, "safe", false, e.target.querySelector("[type=submit]")); });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-back],[data-del]");
      if (!b) return;
      if (b.hasAttribute("data-del")) {
        UI.confirm("Delete this copy", "The drivers in use stay as they are; only this copy is deleted.", { ok: "Delete", danger: true }).then(function (ok) {
          if (ok) start("/drivers/delete", { id: b.getAttribute("data-del") }, "moderate").then(function (r) { UI.toast(r.preview ? "Preview mode: nothing was changed." : "The copy was deleted.", r.preview ? "info" : "ok"); load(); }, fail);
        });
        return;
      }
      var copy = last.backups.filter(function (x) { return x.id === b.getAttribute("data-back"); })[0], kinds = {};
      copy.drivers.forEach(function (x) { (kinds[x.kind || "Other"] = kinds[x.kind || "Other"] || []).push(x); });
      UI.modal("Put the drivers back", '<p class="modal-text">Choose which ones. Windows checks the signature of each driver and uses it only for the devices it is for. The screen can go black for a moment.</p><div class="care-drivers">' + Object.keys(kinds).sort().map(function (k) {
        return "<fieldset class=\"care-group\"><legend>" + esc(k) + "</legend>" + kinds[k].map(function (x) { return '<label class="check"><input type="checkbox" value="' + esc(x.id) + '"> <span data-no-i18n>' + esc(x.maker + " " + x.name) + ' <span class="cell-sub">' + esc([x.version, x.date].filter(Boolean).join(" · ")) + "</span></span></label>"; }).join("") + "</fieldset>";
      }).join("") + "</div>", [{ label: "Cancel", cls: "btn-ghost" }, { label: "Put back the selected", cls: "btn-primary", value: function (w) { return Array.prototype.map.call(w.querySelectorAll("input:checked"), function (i) { return i.value; }); } }]).then(function (ids) {
        if (!ids) return;
        if (!ids.length) { UI.toast("Choose at least one driver of this copy.", "info"); return; }
        go("/drivers/restore", { id: copy.id, drivers: ids }, "high", true, b);
      });
    });
    load();
    job(box, done);
  }

  window.Updates222 = {
    TABS: [{ id: "installed", label: "Installed updates", icon: "history" }, { id: "drivers", label: "Copy of the drivers", icon: "download" }],
    html: '<div class="sp-tab" data-tab-group="overview" data-plus-host></div><div class="sp-tab" data-tab-group="installed" data-upd="installed"></div><div class="sp-tab" data-tab-group="drivers" data-upd="drivers"></div>',
    render: function (el) {
      [["installed", installed], ["drivers", drivers]].forEach(function (t) {
        var host = el.querySelector('[data-upd="' + t[0] + '"]');
        Speed220.whenSeen(host, function () { t[1](host); });
      });
    }
  };
})();
