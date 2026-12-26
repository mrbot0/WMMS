/* 2.22, Security: the tab Privacy (who used webcam, microphone and location; what the Store apps may do; whether a password
   was stolen from some site) and the quarantine under Suspicious programs. The password typed here never leaves the page:
   only the first five characters of its fingerprint do. */
(function () {
  "use strict";
  var esc = UI.esc, busy = Speed220.busy, fail = Speed220.fail;
  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function send(url, body) {
    return Auth.runExtras([{ risk: "moderate", kind: "fix" }], App.state.info).then(function (extra) { return API.post(url, Object.assign({ confirmed: true }, body, extra)); });
  }
  function told(text, r) { Clarity.changed(r.preview ? "Preview mode: nothing was changed." : text, r, r.preview ? "info" : "ok"); }

  /* ---------- who used it ---------- */
  var USE = { webcam: ["Webcam", "camera"], microphone: ["Microphone", "mic"], location: ["Location", "pin"] };
  function long(s) { return s < 60 ? s + " s" : s < 3600 ? Math.round(s / 60) + " min" : Math.floor(s / 3600) + " h " + Math.round(s % 3600 / 60) + " min"; }
  function uses(host) {
    var what = "all", d = null;
    host.innerHTML = '<div class="segmented" role="radiogroup" aria-label="What was used">' + [["all", "Everything"], ["webcam", "Webcam"], ["microphone", "Microphone"], ["location", "Location"]].map(function (x) {
      return '<button type="button" role="radio" data-use="' + x[0] + '" aria-checked="' + (x[0] === what) + '">' + x[1] + "</button>";
    }).join("") + '</div><div data-uses>' + UI.loading() + "</div>";
    var box = host.querySelector("[data-uses]");
    function draw() {
      var rows = d.rows.filter(function (r) { return (what === "all" || r.capability === what) && !r.system; }), now = d.rows.filter(function (r) { return r.now; });
      box.innerHTML = (now.length ? note("warning", "alert", "<strong>In use now</strong><br>" + now.map(function (r) { return "<span>" + USE[r.capability][0] + "</span>: " + raw(r.name); }).join("<br>")) : note("info", "check", "<span>Nothing is using the webcam, the microphone or the location now.</span>")) +
        (d.source === "admin" ? note("info", "shield", "<span>This list may be old: recent versions of Windows write the last uses where only an administrator can read. Start the console as administrator to see the last 30 days.</span>") : "") +
        (d.source === "huge" ? note("warning", "alert", "<strong>The history of Windows is too large to be read</strong> (" + esc(UI.formatBytes(d.bytes)) + ")<br><span>It is a known fault of Windows 11 that makes this file grow without end. Install the updates of Windows.</span>") : "") +
        UI.table([{ title: "Program" }, { title: "Used" }, { title: "Last time" }, { title: "In 30 days", cls: "num" }], rows.slice(0, box.all ? 300 : 15).map(function (r) {
          return ['<span class="cell-title" data-no-i18n>' + esc(r.name) + "</span>" + (r.desktop ? '<div class="cell-sub cell-mono" data-no-i18n>' + esc(r.app) + "</div>" : ""), '<span class="care-use">' + UI.icon(USE[r.capability][1]) + "<span>" + USE[r.capability][0] + "</span></span>",
            r.now ? '<span class="badge badge-status-warning">Now</span>' : r.last ? '<span title="' + esc(UI.formatDate(r.last)) + '">' + esc(UI.relative(r.last)) + "</span>" : r.refused ? "<span>Refused by Windows</span>" : "—",
            r.times ? "<span>" + r.times + (r.times === 1 ? " time" : " times") + "</span>" + (r.seconds ? '<div class="cell-sub">' + long(r.seconds) + "</div>" : "") : "—"];
        }), "No program used it.") + (rows.length > 15 && !box.all ? '<p class="page-actions">' + UI.button("Show all " + rows.length, "data-all", "btn-sm btn-ghost") + "</p>" : "") +
        '<p class="cell-sub">A program that you do not know, or that used the microphone while you were not calling anyone, deserves a look: take the permission away below or in Settings.</p>';
    }
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-use],[data-all]");
      if (!b) return;
      if (b.hasAttribute("data-all")) box.all = true;
      else {
        what = b.getAttribute("data-use");
        host.querySelectorAll("[data-use]").forEach(function (x) { x.setAttribute("aria-checked", String(x === b)); });
      }
      if (d) draw();
    });
    Speed220.follow(box, 15000, function () {
      if (d && (document.hidden || !box.offsetParent)) return Promise.resolve(true);
      return API.get("/privacy/uses").then(function (r) { d = r; draw(); return true; }, function (e) { if (!d) box.innerHTML = UI.errorBox(e); return false; });
    });
  }

  /* ---------- permissions of the Store apps ---------- */
  var STATE = { allow: ["ok", "Allowed"], forced: ["warning", "Allowed by the administrator"], deny: ["skipped", "Not allowed"], ask: ["skipped", "Asks first"], blocked: ["error", "Blocked for everyone"] };
  function permissions(host) {
    var d = null;
    function name(id) { return d.permissions.filter(function (p) { return p.id === id; })[0]; }
    function draw() {
      host.innerHTML = '<p class="modal-text">What each app of the Store may use. Choose an app to block something for everyone on this PC.</p>' + UI.table([{ title: "App" }, { title: "May use" }, { title: "" }], d.apps.map(function (a) {
        var on = Object.keys(a.can).filter(function (k) { return a.can[k] === "allow" || a.can[k] === "forced"; }), off = Object.keys(a.can).filter(function (k) { return a.can[k] === "blocked"; });
        return ['<span class="cell-title" data-no-i18n>' + esc(a.name) + "</span>", '<span class="care-chips">' + (on.map(function (k) { return '<span class="badge">' + esc(name(k).name) + "</span>"; }).join("") || '<span class="cell-sub">Nothing</span>') +
          off.map(function (k) { return '<span class="badge badge-status-error"><span>' + esc(name(k).name) + "</span>: <span>blocked</span></span>"; }).join("") + "</span>", UI.button("Permissions", 'data-perm="' + esc(a.id) + '"', "btn-sm")];
      }), "No app of the Store asked for a permission.") + '<p class="cell-sub">Programs that do not come from the Store share one switch for each permission, in Settings.</p><div class="page-actions">' +
        ["webcam", "microphone", "location"].map(function (k) { return UI.button(USE[k][0] + " in Settings", 'data-settings="' + k + '"', "btn-sm btn-ghost", USE[k][1]); }).join("") + "</div>";
    }
    function load() { return API.get("/privacy/permissions").then(function (r) { d = r; draw(); }, function (e) { host.innerHTML = UI.errorBox(e); }); }
    function open(id) {
      var a = d.apps.filter(function (x) { return x.id === id; })[0], pick = null;
      var body = '<ul class="check-list">' + Object.keys(a.can).map(function (k) {
        var s = STATE[a.can[k]], p = name(k), blocked = a.can[k] === "blocked";
        return "<li>" + UI.statusIcon(s[0]) + '<span class="grow"><span class="cell-title">' + esc(p.name) + '</span><br><span class="cell-sub">' + s[1] + "</span></span>" +
          (p.policy && a.can[k] !== "forced" && can("run.security.moderate") ? UI.button(blocked ? "Let the person decide" : "Block", 'data-pick="' + (blocked ? "off" : "on") + ":" + k + '"', "btn-sm" + (blocked ? "" : " btn-ghost")) : UI.button("Settings", 'data-pick="set:' + k + '"', "btn-sm btn-ghost")) + "</li>";
      }).join("") + "</ul>";
      var p = UI.modal(a.name, body, [{ label: "Close", cls: "btn-ghost", value: function () { return pick; } }]), all = document.querySelectorAll(".modal-backdrop"), w = all[all.length - 1];
      w.querySelectorAll("[data-pick]").forEach(function (b) { b.addEventListener("click", function () { pick = b.getAttribute("data-pick").split(":"); w.querySelector(".modal-foot button").click(); }); });
      p.then(function (v) {
        if (!v) return;
        if (v[0] === "set") { settings(v[1]); return; }
        send("/privacy/block", { app: a.id, permission: v[1], on: v[0] === "on" }).then(function (r) { told(v[0] === "on" ? "Blocked for everyone. The app notices it when it is opened again." : "Every person decides again.", r); load(); }, fail);
      });
    }
    function settings(k) { API.post("/privacy/settings", { permission: k }).then(function () { UI.toast("Settings opened on the PC.", "ok"); }, fail); }
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-perm],[data-settings]");
      if (!b) return;
      if (b.hasAttribute("data-perm")) open(b.getAttribute("data-perm")); else settings(b.getAttribute("data-settings"));
    });
    return load();
  }

  /* ---------- stolen passwords ---------- */
  function fingerprint(text) {
    return crypto.subtle.digest("SHA-1", new TextEncoder().encode(text)).then(function (b) {
      return Array.prototype.map.call(new Uint8Array(b), function (x) { return ("0" + x.toString(16)).slice(-2); }).join("").toUpperCase();
    });
  }
  function password(host) {
    if (!window.crypto || !crypto.subtle) { host.innerHTML = note("info", "lock", "<span>Open the console on the PC itself to check a password: from another device the browser cannot protect it.</span>"); return; }
    host.innerHTML = '<p class="modal-text">Millions of passwords were stolen from sites and are now tried everywhere by thieves. Type one of yours to know if it is among them.</p>' +
      '<form class="sp-ask"><label class="grow">Password to check<input name="p" type="password" required autocomplete="off" spellcheck="false"></label><button class="btn btn-primary" type="submit">' + UI.icon("search") + "Check</button></form><div data-answer aria-live=\"polite\"></div>" +
      '<p class="cell-sub">The password stays in this page. The service Have I Been Pwned receives only five characters of its fingerprint, the same for about a thousand other passwords, and cannot tell which one is yours.</p>';
    var out = host.querySelector("[data-answer]");
    host.querySelector("form").addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target, b = f.querySelector("[type=submit]");
      busy(b, true);
      fingerprint(f.p.value).then(function (h) {
        return API.post("/privacy/password", { start: h.slice(0, 5) }).then(function (r) {
          var n = r.found[h.slice(5)] || 0;
          out.innerHTML = n ? note("error", "alert", "<strong>This password was stolen</strong><br><span>It appears " + n.toLocaleString(I18N.locale()) + (n === 1 ? " time" : " times") + " in the lists of the thieves. Change it on every site where you use it, with a different one for each site.</span>") :
            note("info", "check", "<strong>This password is not among the stolen ones</strong><br><span>It is not in the known lists. It does not mean that it is strong: long and different for each site is what counts.</span>");
          f.p.value = "";
        });
      }).catch(function (err) { out.innerHTML = UI.errorBox(err); }).then(function () { busy(b, false); });
    });
  }

  /* ---------- quarantine ---------- */
  function quarantine(host) {
    if (!host) return;
    API.get("/security/quarantine").then(function (d) {
      host.innerHTML = d.files.length ? "<h3>Quarantine</h3>" + UI.table([{ title: "Program" }, { title: "Since" }, { title: "" }], d.files.map(function (f) {
        return ['<strong data-no-i18n>' + esc(f.name) + '</strong><div class="cell-sub cell-mono" data-no-i18n>' + esc(f.path) + "</div>", esc(UI.formatDate(f.date)), can("run.security.moderate") ?
          '<span class="row-actions">' + UI.button("Put back", 'data-q-back="' + esc(f.id) + '"', "btn-sm") + UI.button("Delete", 'data-q-del="' + esc(f.id) + '"', "btn-sm btn-ghost", "trash") + "</span>" : ""];
      })) + '<p class="cell-sub">These files are scrambled in a closed folder: they cannot start.</p>' : "";
      host.onclick = function (e) {
        var b = e.target.closest("[data-q-back],[data-q-del]");
        if (!b) return;
        var back = b.hasAttribute("data-q-back"), id = b.getAttribute(back ? "data-q-back" : "data-q-del"), f = d.files.filter(function (x) { return x.id === id; })[0];
        UI.confirm(back ? "Put back " + f.name : "Delete " + f.name, back ? "The program goes back to its folder and can start again. Do it only if you are sure that it is good." : "The program is deleted for good and cannot be put back.", { ok: back ? "Put back" : "Delete", danger: true }).then(function (ok) {
          if (ok) send("/security/quarantine/" + (back ? "restore" : "delete"), { id: id }).then(function (r) { told(back ? "The program is back in its folder." : "The program was deleted.", r); quarantine(host); }, fail);
        });
      };
    }, function () { host.innerHTML = ""; });
  }
  function isolate(path, name, redraw) {
    UI.confirm("Put " + name + " in quarantine", "The program is closed and its file is moved to a closed folder where it cannot start. If it was a good program you can put it back.", { ok: "Put in quarantine", danger: true }).then(function (ok) {
      if (ok) send("/security/quarantine", { path: path }).then(function (r) { told("The program is in quarantine.", r); redraw(); }, fail);
    });
  }

  window.Privacy222 = {
    TABS: [{ id: "privacy", label: "Privacy", icon: "lock" }],
    html: '<div class="sp-tab" data-tab-group="overview" data-plus-host></div><div class="sp-tab" data-tab-group="privacy" data-privacy></div>',  // the first one is for the cards of 2.12 (plus212.js)
    quarantine: quarantine, isolate: isolate,
    canIsolate: function (path) { return !!path && /^[a-z]:\\/i.test(path) && !/^[a-z]:\\windows\\(?!temp\\)/i.test(path) && can("run.security.moderate"); },
    render: function (el) {
      var host = el.querySelector("[data-privacy]");
      Speed220.whenSeen(host, function () {
        host.innerHTML = UI.card("Who used the webcam, the microphone and the location", "<div data-a></div>") + UI.card("What the apps may do", "<div data-b>" + UI.loading() + "</div>") + UI.card("Was my password stolen?", "<div data-c></div>");
        uses(host.querySelector("[data-a]"));
        permissions(host.querySelector("[data-b]"));
        password(host.querySelector("[data-c]"));
      });
    }
  };
})();
