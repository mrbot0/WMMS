/* 2.30, two pieces of the page Agents: the register, with what every action of the agents changed, what it brought and the way back of one
   action or of a whole round; the recommended models, downloaded by Ollama with a click. What comes from the PC is shown as text. */
(function () {
  "use strict";
  var esc = UI.esc;
  var GAIN = { fixed: ["ok", "Solved"], freed: ["ok", "Space freed"], improved: ["ok", "Improved"], nothing: ["skipped", "It changed nothing"], taken_back: ["info", "Taken back"], failed: ["error", "It did not work"] };
  var ORIGIN = { manual: "You asked for it", daily: "The round of the day", alert: "After an alert", retry: "What had been put off" };
  var PERIODS = [[7, "The last week"], [30, "The last 30 days"], [90, "The last three months"], [365, "The last year"]];

  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout callout-' + tone + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function badge(tone, text) { return '<span class="badge badge-status-' + tone + '">' + esc(text) + "</span>"; }
  function decided(by) { return by === "agent" ? "<span>The agent, alone</span>" : !by || by === "local" ? "<span>You</span>" : by === "hand" ? "<span>Run from another page</span>" : raw(by); }

  /* ---------- the register ---------- */
  function register(host) {
    var data = null, days = 30;

    function action(v) {
      var c = v.verify || {}, measured = c.before != null || c.after != null, id = "rg-" + v.run_id;
      return '<li class="ag-item"><div class="ag-text"><div class="ag-title"><strong id="' + id + '">' + esc(v.title) + "</strong>" + badge(GAIN[v.gain][0], GAIN[v.gain][1]) + (v.bytes ? raw(UI.formatBytes(v.bytes)) : "") + "</div>" +
        '<p class="ag-by">' + (v.name ? raw(v.name) + " · " : "") + esc(UI.formatDate(v.started)) + " · <span>Who decided:</span> " + decided(v.decided_by) + "</p>" + (v.why ? "<p>" + Agents227.why(v) + "</p>" : "") +
        (measured ? '<p class="rg-before"><span>' + esc(c.label || "") + "</span>: " + raw(c.before == null ? "?" : c.before) + ' <span aria-hidden="true">→</span> <strong>' + raw(c.after == null ? "?" : c.after) + "</strong></p>" : "") +
        (v.gain === "failed" && v.note ? '<p class="text-error">' + esc(v.note) + "</p>" : "") +
        (v.undone ? '<p class="cell-sub"><span>Put back on</span> ' + esc(UI.formatDate(v.undone)) + (v.taken ? " · " + (v.taken === "agent" ? "<span>by the agent itself: the check said that it did not help</span>" : decided(v.taken)) : "") + "</p>" : "") +
        (v.changes.length ? '<details class="rg-values"><summary>What it changed</summary><ul data-no-i18n>' + v.changes.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + (v.more ? "<li>+" + v.more + "</li>" : "") + "</ul></details>" : "") +
        "</div>" + (v.can_undo && can("history.undo") ? '<div class="ag-actions">' + UI.button("Put it back", 'data-back="' + v.run_id + '" aria-describedby="' + id + '"', "btn-sm", "history") + "</div>" : "") + "</li>";
    }
    function round(r, list) {
      return '<section class="rg-round"><header><div><h3>' + (r ? ORIGIN[r.origin] || "" : "You said yes") + "</h3><small>" + (r ? esc(UI.formatDate(r.started)) : "<span>Actions started from a proposal or a conversation</span>") + "</small></div>" +
        (r && r.can_undo > 1 && can("history.undo") ? UI.button("Put back the whole round", 'data-round="' + r.id + '"', "btn-sm", "history") : "") + '</header><ul class="ag-list">' + list.map(action).join("") + "</ul></section>";
    }
    function draw() {
      var s = data.summary, idle = data.rounds.filter(function (r) { return !r.actions && r.status === "ok"; }).length;
      var groups = data.rounds.filter(function (r) { return r.actions; }).map(function (r) { return [r, data.actions.filter(function (v) { return v.round_id === r.id; })]; });
      var asked = data.actions.filter(function (v) { return !v.round_id; });
      host.innerHTML = '<div class="grid grid-4">' + UI.kpi("Problems solved", String(s.fixed), "The check after the action says so", "ok") + UI.kpi("Space freed", esc(UI.formatBytes(s.bytes)), "Only what was measured", "ok") +
        UI.kpi("Settings improved", String(s.improved), "", "info") + UI.kpi("Changes taken back", String(s.taken_back), s.taken_back ? "They did not help, or you did not want them" : "", "info") + "</div>" +
        UI.card("What the agents did", '<div class="tm-row rg-tools"><label><span class="sr-only">Period</span><select data-days>' + PERIODS.map(function (p) { return '<option value="' + p[0] + '"' + (p[0] === days ? " selected" : "") + ">" + esc(I18N.t(p[1])) + "</option>"; }).join("") + "</select></label>" +
          (data.actions.length ? UI.button("Download the table", "data-csv", "btn-ghost", "download") : "") + "</div>" +
          '<p class="modal-text">Every action is written here by itself, with its reason, what was there before and what it brought. Settings go back exactly to what they were; files taken away by a cleaning do not come back.</p>' +
          (groups.length || asked.length ? groups.map(function (g) { return round(g[0], g[1]); }).join("") + (asked.length ? round(null, asked) : "") : '<p class="empty">The agents did nothing in this period.</p>') +
          (idle ? '<p class="cell-sub"><span>Rounds in which nothing had to be done:</span> ' + idle + "</p>" : ""));
    }
    function load() {
      if (!data) host.innerHTML = '<div class="card"><div class="card-body"><p class="tm-live"><span class="spinner"></span><span>Reading the register…</span></p></div></div>';
      return API.get("/agents/register?days=" + days).then(function (d) { data = d; draw(); }).catch(function (e) { host.innerHTML = UI.errorBox(e); });
    }
    function back(b, title, text, path) {
      UI.confirm(title, text, { ok: "Put it back" }).then(function (ok) {
        if (!ok) return;
        Speed220.busy(b, true);
        API.post(path, {}).then(function (r) {
          var bad = (r.errors || []).length;
          UI.toast(r.preview ? "Preview mode: nothing was put back." : bad ? "Something could not be put back: look at the register." : "Everything is as it was before.", r.preview ? "info" : bad ? "warning" : "ok");
        }, Speed220.fail).then(function () { Speed220.busy(b, false); return load(); });
      });
    }
    host.addEventListener("change", function (e) { if (e.target.hasAttribute("data-days")) { days = Number(e.target.value); load(); } });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-csv")) API.download("/agents/register?format=csv&days=" + days, "wmm-agents-register.csv").catch(Speed220.fail);
      else if (b.hasAttribute("data-back")) back(b, "Put this action back?", "The settings it changed return to what they were. The agent will not propose it for thirty days.", "/history/runs/" + b.getAttribute("data-back") + "/undo");
      else if (b.hasAttribute("data-round")) back(b, "Put back the whole round?", "The settings changed by this round return to what they were, the last action first. The agents will not propose them for thirty days.", "/agents/rounds/" + b.getAttribute("data-round") + "/undo");
    });
    return { load: load };
  }

  /* ---------- the recommended models ----------
     options: mine (may change), chosen() -> the model of all the agents, use(id), changed() after a download. */
  function size(n) { var x = (n / 1e9).toFixed(1); return I18N.lang() === "it" ? x.replace(".", ",") : x; }  // GB, as Ollama writes them
  function left(s) { return s < 90 ? "<span>about a minute left</span>" : "<span>Minutes left, about:</span> " + Math.round(s / 60); }

  function pool(host, data, options) {
    var timer = null, state = data.pull;
    function running() { return state && state.status === "running"; }
    function bar() {
      var p = Math.min(100, Math.round(100 * state.done / (state.total || 1)));
      return '<div class="pl-bar"><div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + p + '" aria-label="' + esc(state.name) + '"><div style="width:' + p + '%"></div></div><p class="cell-sub">' +
        (state.step === "start" ? "<span>Ollama is preparing the download…</span>" : state.step === "check" ? "<span>Checking the file…</span>" : raw(size(state.done) + " / " + size(state.total) + " GB · " + p + "%") + (state.seconds_left == null ? "" : " · " + left(state.seconds_left))) + "</p></div>";
    }
    function row(m) {
      var here = running() && state.model === m.id, id = "pl-" + m.id.replace(/\W/g, "-"), chosen = options.chosen() === "ollama/" + m.id, over = state && state.model === m.id && !running();
      var buttons = !options.mine ? "" : here ? UI.button("Stop", "data-pull-stop", "btn-sm") : m.installed ? chosen ? "" : UI.button("Use this model", 'data-use="' + m.id + '" aria-describedby="' + id + '"', "btn-sm btn-primary") :
        UI.button("Download it", 'data-pull="' + m.id + '" aria-describedby="' + id + '"' + (running() || !data.ollama || m.old ? " disabled" : ""), "btn-sm" + (m.id === data.best ? " btn-primary" : ""), "download");
      return '<li class="ag-item" data-model="' + m.id + '"><div class="ag-text"><div class="ag-title"><strong id="' + id + '" data-no-i18n>' + esc(m.name) + "</strong>" + (chosen ? badge("ok", "In use") : m.installed ? badge("ok", "Already here") : m.id === data.best ? badge("info", "Suggested for this PC") : "") +
        (m.fits ? "" : badge("warning", "It needs more memory than this PC has")) + "</div><p><span>" + esc(m.about) + '</span></p><p class="ag-by"><span>Download:</span> ' + size(m.bytes) + " GB · <span>Memory of the PC, at least:</span> " + m.memory_gb + " GB · <span>Licence:</span> " + raw(m.licence) +
        ' · <a href="' + esc(m.page) + '" target="_blank" rel="noopener noreferrer">Its page</a></p>' + (m.old ? '<p class="cell-sub"><span>It wants a newer Ollama:</span> ' + raw(m.needs) + "</p>" : "") + (here ? bar() : "") +
        (over && state.status === "error" ? '<p class="text-error">' + esc(state.error) + "</p>" : over && state.status === "stopped" ? '<p class="cell-sub">You stopped it. Started again, it goes on from where it was.</p>' : over && state.preview ? '<p class="cell-sub">Preview mode: nothing was downloaded.</p>' : "") +
        '</div><div class="ag-actions">' + buttons + "</div></li>";
    }
    function draw() {
      host.innerHTML = UI.card("Recommended models", '<p class="modal-text">They run on this PC, free, and nothing you write goes out. Choose one, download it and press Use this model. With a graphics card that can hold the whole model the answers take seconds; without, even some minutes.</p>' +
        (data.ollama ? '<p class="cell-sub"><span>Ollama is running, version</span> ' + raw(data.ollama) + " · <span>Memory of this PC:</span> " + raw(data.memory_gb) + " GB</p>" :
          note("info", "download", "<strong>To download them you need Ollama, a free program.</strong> <span>Install it from its site, open it, then press Look again.</span> " + '<a href="' + esc(data.get) + '" target="_blank" rel="noopener noreferrer" data-no-i18n>ollama.com/download</a>')) +
        '<ul class="ag-list">' + data.models.map(row).join("") + '</ul><p class="cell-sub">The memory is our estimate: the model, what it keeps in mind and Windows. The licence is the one written in the catalog of Ollama.</p>');
    }
    function follow() {
      clearTimeout(timer);
      if (!running()) return;
      timer = setTimeout(function () {
        if (!document.body.contains(host)) return;
        API.get("/agents/models/pull").then(function (r) {
          state = r.pull;
          var place = running() && host.querySelector('[data-model="' + state.model + '"] .pl-bar');
          if (place) place.outerHTML = bar(); else draw();  // only the bar: the buttons keep the focus
          if (running()) return follow();
          if (state && state.status === "done") { UI.toast(state.preview ? "Preview mode: nothing was downloaded." : "The model is ready: press Use this model.", state.preview ? "info" : "ok"); options.changed(); }
        }).catch(follow);
      }, 1000);
    }
    function send(b, path, body) {
      Speed220.busy(b, true);
      API.post(path, body).then(function (r) { state = r.pull; draw(); follow(); }, function (e) { Speed220.busy(b, false); Speed220.fail(e); });
    }
    host.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-pull")) send(b, "/agents/models/pull", { model: b.getAttribute("data-pull") });
      else if (b.hasAttribute("data-pull-stop")) send(b, "/agents/models/pull/stop", {});
      else if (b.hasAttribute("data-use")) options.use("ollama/" + b.getAttribute("data-use"));
    });
    draw();
    follow();
  }

  window.Agents230 = { register: register, pool: pool };
})();
