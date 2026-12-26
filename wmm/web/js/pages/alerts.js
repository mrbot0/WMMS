/* Settings › Notifications › Email and Telegram alerts: channels, events and a test message.
   Secrets are never shown again: an empty field keeps the saved password or token. */
(function () {
  "use strict";
  var esc = UI.esc;

  function field(name, label, value, attrs, hint) {
    return "<label>" + esc(label) + '<input name="' + name + '" value="' + esc(value || "") + '" ' + (attrs || "") + ">" +
      (hint ? '<span class="hint">' + esc(hint) + "</span>" : "") + "</label>";
  }

  function draw(box, s) {
    var secret = function (has) { return 'type="password" autocomplete="new-password" placeholder="' + (has ? "Saved: leave empty to keep it" : "") + '"'; };
    box.innerHTML = '<form class="form" data-alerts onsubmit="return false">' +
      '<p class="muted" style="margin-top:0">Alerts reach you even when the console is closed: a scheduled run that failed, drive C: almost full, ' +
      "new unsafe programs. The same alert is sent at most once a day.</p>" +
      "<h3>Telegram</h3>" +
      field("telegram_token", "Bot token", "", secret(s.has_telegram_token), "From @BotFather on Telegram. Stored encrypted on this PC.") +
      field("telegram_chat", "Chat ID", s.telegram_chat, 'placeholder="123456789"', "Your chat with the bot, or a group or @channel where the bot can write.") +
      "<h3>Email</h3>" +
      '<div class="form-row">' + field("smtp_host", "SMTP server", s.smtp_host, 'placeholder="smtp.gmail.com"') +
      field("smtp_port", "Port", s.smtp_port, 'placeholder="587" inputmode="numeric" style="max-width:90px"') + "</div>" +
      '<div class="form-row">' + field("smtp_user", "User", s.smtp_user, 'autocomplete="off"') +
      field("smtp_password", "Password", "", secret(s.has_smtp_password), "For Gmail and Outlook use an app password.") + "</div>" +
      field("smtp_from", "Sender (optional)", s.smtp_from, 'placeholder="the user above"') +
      field("email_to", "Send to", s.email_to, 'placeholder="you@example.com, colleague@example.com"') +
      "<h3>When</h3>" + Object.keys(s.event_titles).map(function (k) {
        return '<label class="check"><input type="checkbox" data-event="' + esc(k) + '"' + (s.events.indexOf(k) >= 0 ? " checked" : "") + "> " + esc(s.event_titles[k]) + "</label>";
      }).join("") +
      '<div class="page-actions" style="justify-content:flex-start">' + UI.button("Save", "data-alerts-save", "btn-primary", "check") +
      UI.button("Send a test", "data-alerts-test", "", "bell") +
      ((s.has_telegram_token || s.has_smtp_password) ? UI.button("Forget the saved secrets", "data-alerts-forget", "btn-ghost", "trash") : "") + "</div>" +
      '<p class="cell-sub" data-alerts-state>' + esc(s.channels.length ? "Active: " + s.channels.join(" and ") + "." : "No channel is set up yet.") + "</p></form>";
  }

  function values(form) {
    var v = {};
    form.querySelectorAll("input[name]").forEach(function (i) { v[i.name] = i.value; });
    v.events = Array.prototype.filter.call(form.querySelectorAll("[data-event]"), function (c) { return c.checked; }).map(function (c) { return c.getAttribute("data-event"); });
    return v;
  }

  function mount(box) {
    if (!box) return;
    box.innerHTML = UI.loading("Reading the alert settings…");
    API.get("/notifications").then(function (s) {
      draw(box, s);
      box.addEventListener("click", function (e) {
        var b = e.target.closest("button");
        if (!b) return;
        var form = box.querySelector("[data-alerts]");
        var save = function (extra) { return API.put("/notifications", Object.assign(values(form), extra || {})); };
        if (b.hasAttribute("data-alerts-save")) {
          save().then(function (r) { draw(box, r); UI.toast("Alert settings saved.", "ok"); }, function (err) { UI.toast(err.message, "error"); });
        } else if (b.hasAttribute("data-alerts-test")) {
          b.disabled = true;
          save().then(function (r) { draw(box, r); return API.post("/notifications/test"); }).then(function (r) {
            var parti = Object.keys(r.results).map(function (k) { return k + ": " + r.results[k]; });
            UI.toast((r.ok ? "Test sent. " : "Test not delivered. ") + parti.join(" · "), r.ok ? "ok" : "warning");
          }, function (err) { UI.toast(err.message, "error"); }).then(function () { var t = box.querySelector("[data-alerts-test]"); if (t) t.disabled = false; });
        } else if (b.hasAttribute("data-alerts-forget")) {
          UI.confirm("Forget the saved secrets", "The bot token and the email password are deleted from this PC. Alerts stop until you type them again.", { ok: "Forget them", danger: true })
            .then(function (ok) { if (ok) save({ clear_secrets: true }).then(function (r) { draw(box, r); UI.toast("Secrets deleted.", "ok"); }, function (err) { UI.toast(err.message, "error"); }); });
        }
      });
    }, function (e) { box.innerHTML = UI.errorBox(e); });
  }

  window.AlertsPanel = { mount: mount, waitForVersion: waitForVersion };

  /* Settings › This agent › Program updates: the latest GitHub release, installed by the agent, which restarts by itself. */
  function notesHtml(text) {
    // The notes of a release are Markdown: enough of it to read them, with everything escaped first.
    var bold = function (t) { return esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`(.+?)`/g, "<code>$1</code>"); };
    var out = [], list = false;
    String(text || "").split("\n").forEach(function (line) {
      var item = /^\s*[-*]\s+(.*)/.exec(line);
      if (item) { if (!list) out.push("<ul>"); list = true; out.push("<li>" + bold(item[1]) + "</li>"); return; }
      if (list && /^\s{2,}\S/.test(line)) { out[out.length - 1] = out[out.length - 1].replace(/<\/li>$/, " " + bold(line.trim()) + "</li>"); return; }
      if (list) { out.push("</ul>"); list = false; }
      var head = /^#+\s+(.*)/.exec(line);
      if (head) out.push("<h4>" + bold(head[1]) + "</h4>"); else if (line.trim() && !/^\|/.test(line)) out.push("<p>" + bold(line.trim()) + "</p>");
    });
    if (list) out.push("</ul>");
    return out.join("");
  }

  /* The console is replaced and restarted: the page waits for the new one, then loads it. Never silent about a return to the old version. */
  function waitForVersion(target, key) {
    API.hold();
    var cover = document.createElement("div"), started = Date.now();
    cover.className = "offline updating";
    cover.innerHTML = '<section class="card" role="status"><span class="spinner" style="width:28px;height:28px"></span><h2 style="margin:14px 0 6px">' + esc("Installing version " + target) + "</h2>" +
      '<p class="muted">The console closes, the files are replaced and the new version starts. If it does not start, the previous one comes back by itself. It takes about a minute.</p></section>';
    document.body.appendChild(cover);
    var timer = setInterval(function () {
      // With a key, only the console that proves to know it. Without one (MSI, background agent, a version before 2.18)
      // nothing is sent and nothing is kept: the page connects again as the first time.
      var ready = key ? API.proves(key).then(function (ok) {
        if (!ok) return Promise.reject(new Error("not yet"));
        API.release(key);
        return API.get("/update/status").then(function (s) {
          if (!s.last) { API.hold(); return Promise.reject(new Error("not yet")); }
          return s.last;
        });
      }) : fetch("/api/v1/agent/info", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (i) {
        return i.version === target ? { status: "done", to: i.version } : Promise.reject(new Error("not yet"));
      });
      ready.then(function (last) {
        clearInterval(timer);
        try { sessionStorage.setItem("wmm.updated", JSON.stringify(last)); } catch (e) { /* shown in Settings anyway */ }
        API.reload();
      }).catch(function () {
        if (Date.now() - started < 300000) return;
        clearInterval(timer);
        cover.querySelector(".card").innerHTML = "<h2>The console did not come back</h2><p class=\"muted\">Start it again from the Start menu or with start_wmm.bat: your data is safe, and Settings › This agent says what happened.</p>";
      });
    }, 3000);
  }
  // After the restart: what happened, once.
  setTimeout(function () {
    var raw = null;
    try { raw = JSON.parse(sessionStorage.getItem("wmm.updated")); sessionStorage.removeItem("wmm.updated"); } catch (e) { /* nothing to show */ }
    if (!raw) return;
    if (raw.status === "done") UI.toast("Updated to version " + raw.to + ".", "ok");
    else UI.modal("The update was undone", '<p class="modal-text">' + esc("Version " + raw.from + " is back, with your data as it was.") + "</p><p>" + esc(raw.reason || "") + "</p>", [{ label: "Close", cls: "btn-primary" }]);
  }, 800);

  function mountUpdates(box) {
    if (!box) return;
    function show(r, s) {
      var latest = r.latest ? "Latest release: <strong>" + esc(r.latest) + "</strong>" + (r.published ? " (" + esc(UI.formatDate(r.published, false)) + ")" : "") : esc(r.reason || "");
      var last = s && s.last, prev = s && s.previous;
      box.innerHTML = '<p class="muted" style="margin-top:0">Installed: <strong>' + esc(r.current) + "</strong>. " + latest + "</p>" +
        (last && last.status !== "done" ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div><strong>The last update did not go through.</strong> <span>" + esc(last.reason || "") + "</span></div></div>" : "") +
        (r.available ? '<div class="callout callout-info">' + UI.icon("download") + "<div><span>" + esc("Version " + r.latest + " is ready.") + "</span> <span>It is checked and tried before anything changes; if it does not start, the console goes back to this version by itself.</span></div></div>" +
          (r.notes ? '<details class="update-notes" open><summary>What changes</summary>' + notesHtml(r.notes) + "</details>" : "") : "") +
        (s && s.refusal ? '<p class="muted small">' + esc(s.refusal) + "</p>" : "") +
        '<div class="page-actions" style="justify-content:flex-start">' + UI.button("Check now", "data-update-check", "btn-sm", "refresh") +
        (r.available && !(s && s.refusal) ? UI.button("Update now", "data-update-install", "btn-sm btn-primary", "download") : "") +
        (prev && !s.refusal ? UI.button("Go back to version " + prev.version, "data-update-back", "btn-sm btn-ghost", "clock") : "") + "</div>";
    }
    function check() {
      box.innerHTML = UI.loading("Asking GitHub for the latest release…");
      return Promise.all([API.get("/update/check"), API.get("/update/status").catch(function () { return null; })]).then(function (r) { show(r[0], r[1]); },
        function (e) { box.innerHTML = UI.errorBox(e) + UI.button("Check now", "data-update-check", "btn-sm", "refresh"); });
    }
    function change(b, path, title, text, ok) {
      UI.confirm(title, text, { ok: ok }).then(function (yes) {
        if (!yes) return;
        b.disabled = true;
        b.classList.add("busy");
        API.post(path).then(function (r) {
          if (r.preview) { UI.toast("Preview mode: the update was simulated, nothing changed.", "info"); check(); return; }
          (Nav224.PANE ? window.parent : window).AlertsPanel.waitForVersion(r.installed, r.next_key || "");  // it covers both pages
        }, function (err) { UI.toast(err.message, "error"); b.disabled = false; b.classList.remove("busy"); });
      });
    }
    box.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-update-check")) check();
      else if (b.hasAttribute("data-update-install")) change(b, "/update/install", "Update the console", "The console closes and opens again with the new version, in about a minute. History, settings and schedules stay.", "Update now");
      else if (b.hasAttribute("data-update-back")) change(b, "/update/back", "Go back to the previous version", "The console closes and opens again with the version you had before. History, settings and schedules stay.", "Go back");
    });
    check();
  }

  window.UpdatesPanel = { mount: mountUpdates };
})();
