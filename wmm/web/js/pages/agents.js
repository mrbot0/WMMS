/* 2.27, Agents; since 2.28 a team of twenty (the conversation, the notes and the models are in team228.js, the register and the recommended models in register230.js). What waits for an answer comes first, then what was put off, what each agent may do, what
   was done and what the person said no to. Nothing starts from here without its reason and its cost written beside it. */
(function () {
  "use strict";
  window.Pages = window.Pages || {};
  var esc = UI.esc;
  var MODES = [["off", "Off", "Off"], ["propose", "It proposes", "Proposes"], ["safe", "It does the safe things", "Safe things"], ["reversible", "It also does what can be put back", "Reversible"]];
  var ALONE = { safe: 1, reversible: 1 };  // the choices with which an agent acts without asking
  var IMPACT = { none: ["ok", "You notice nothing"], noticeable: ["info", "You notice it"], interrupts: ["warning", "It interrupts something"], removes: ["error", "It takes something away"] };
  var STEP = { protect: "Protect", repair: "Repair", update: "Keep up to date", clean: "Free space", tune: "Tune" };
  var ORIGIN = { manual: "You asked for it", daily: "The round of the day", alert: "After an alert", retry: "What had been put off" };
  var ENDED = { error: "It stopped with an error", interrupted: "The console was closed halfway", stopped: "You stopped it" };
  var LEFT_OUT = { covered: "Another action of the plan already does it.", contrary: "It is the opposite of another action of the plan.", your_choice: "You chose the opposite not long ago." };
  var NOW = { call: "You are in a call.", full_screen: "A program is filling the screen.", in_use: "You are using the PC, and you will notice it.", battery: "The PC is running on battery.", offline: "There is no internet.",
    windows_update: "Windows Update is at work.", company: "This PC belongs to a company, which decides these settings.", remote: "Somebody is connected from another PC." };

  // In a conversation a proposal stays also when it is over.
  var CLOSED = { done: ["ok", "Done"], failed: ["error", "It did not work"], refused: ["skipped", "You said no"], expired: ["skipped", "No longer needed"] };

  function can(p) { return !window.Auth || Auth.can(p); }
  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function sentences(list) { return list.map(function (x) { return "<span>" + esc(x) + "</span>"; }).join(" "); }
  function badge(impact) { var i = IMPACT[impact]; return i ? '<span class="badge badge-status-' + i[0] + '">' + i[1] + "</span>" : ""; }
  // The reason comes with its figures apart, so the sentence is translated and the figures only take the comma of Italian.
  function figure(x) { x = I18N.t(String(x)); return I18N.lang() === "it" ? x.replace(/^(\d+)\.(\d+)(?= |%|$)/, "$1,$2") : x; }
  function why(p) {
    return p.template ? raw(I18N.t(p.template).replace(/\{(\w+)\}/g, function (m, k) { return p.figures[k] == null ? m : figure(p.figures[k]); })) : "<span>" + esc(p.why) + "</span>";
  }
  function open(v) { return v.waiting.filter(function (p) { return p.state === "waiting"; }); }
  function allowed(id) { var a = App.action(id); return !!a && a.allowed !== false; }
  function area(id) { return UI.AREA_LABEL[id] || id; }
  var team = {};  // the agents by their id, from the last answer
  function who(id) { return team[id] || { id: id, name: id, scope: "", icon: "agents" }; }
  function said(r, text) { UI.toast(r && r.approval ? r.message : text, r && r.approval ? "info" : "ok"); }

  /* ---------- pieces ---------- */
  function item(p, v) {
    var mine = allowed(p.action_id), t = "ag-t-" + p.id, ref = 'data-id="' + p.id + '" aria-describedby="' + t + '"';
    var held = p.state === "postponed" ? '<p class="cell-sub">' + sentences(p.held.map(function (h) { return v.reasons[h] || h; })) + "</p>" : "";
    return '<li class="ag-item"><div class="ag-text"><div class="ag-title"><span class="ag-area">' + UI.icon(who(p.agent).icon) + '</span><strong id="' + t + '">' + esc(p.title) + "</strong>" + badge(p.impact) +
      '</div><p class="ag-by">' + raw(who(p.agent).name) + " · <span>" + esc(who(p.agent).scope) + "</span></p><p>" + why(p) + "</p>" + held + '</div><div class="ag-actions">' +
      (CLOSED[p.state] ? '<span class="badge badge-status-' + CLOSED[p.state][0] + '">' + CLOSED[p.state][1] + "</span>" : p.state === "approved" ? '<span class="ag-live"><span class="dot"></span>It is running</span>' :
        (mine ? UI.button("Do it", 'data-yes="' + p.id + '" ' + ref, "btn-sm btn-primary") + UI.button("No", 'data-no="' + p.id + '" ' + ref, "btn-sm") : '<span class="cell-sub">Your role cannot run it.</span>') +
        UI.button("Details", 'data-more="' + p.id + '" ' + ref, "btn-sm btn-ghost")) + "</div></li>";
  }
  function items(list, v) { return '<ul class="ag-list">' + list.map(function (p) { return item(p, v); }).join("") + "</ul>"; }

  function doing(a, mode) { return mode === "reversible" ? a.alone.concat(a.reversible) : a.alone; }
  function possible(a, mode) { return !ALONE[mode] || (mode === "reversible" ? a.reversible : a.alone).length > 0; }
  function names(list) { return list.map(function (a) { return "<span>" + esc(a.title) + "</span>"; }).join(", "); }
  function agent(a, v) {
    var locked = !can("agents.manage"), stop = a.stopped;
    var under = a.error ? '<p class="text-error">' + esc(a.error) + "</p>" : !v.on || !ALONE[a.mode] ? "" : '<p class="cell-sub">' + (doing(a, a.mode).length ? "<span>By itself:</span> " + names(doing(a, a.mode)) : "<span>None of its actions is safe enough to be done alone.</span>") + "</p>";
    return '<article class="tm-tile" data-tile="' + a.id + '"><header><span class="tm-face" aria-hidden="true">' + UI.icon(a.icon) + "</span><div><h3 data-no-i18n>" + esc(a.name) + "</h3><small>" + esc(a.scope) + "</small></div>" +
      (a.open ? '<span class="badge badge-status-ok" title="Waiting for you">' + a.open + "</span>" : "") + "</header><p>" + esc(a.mission) + "</p>" + under +
      (v.on ? '<div class="segmented" role="radiogroup" aria-label="' + esc(a.name) + '">' + MODES.map(function (m) {
        return '<button type="button" role="radio" aria-checked="' + (a.mode === m[0]) + '" title="' + m[1] + '" data-mode="' + m[0] + '" data-agent="' + a.id + '"' + (locked || a.error || !possible(a, m[0]) ? " disabled" : "") + ">" + m[2] + "</button>"; }).join("") + "</div>" : "") +
      (stop ? note("warning", "alert", "<strong>It stopped by itself after two bad results.</strong> " + (stop.action ? "<span>The last one:</span> <span>" + esc((App.action(stop.action) || { title: stop.action }).title) + "</span>. " : "") +
        (locked ? "" : UI.button("Start it again", 'data-again="' + a.id + '"', "btn-sm"))) : "") +
      "<footer>" + UI.button("Talk", 'data-talk-with="' + a.id + '"', "btn-sm btn-primary", "chat") + UI.button("What it knows", 'data-book="' + a.id + '"', "btn-sm btn-ghost", "playbooks") + "</footer></article>";
  }

  function done(list) {
    return UI.table([{ title: "Date" }, { title: "Action" }, { title: "Who decided" }, { title: "Result" }, { title: "Freed", cls: "num" }], list.map(function (p) {
      var r = p.run || {}, who = p.decided_by === "agent" ? "<span>The agent, alone</span>" : p.decided_by === "hand" ? "<span>Run from another page</span>" : !p.decided_by || p.decided_by === "local" ? "<span>You</span>" : raw(p.decided_by);
      return [esc(UI.formatDate(p.updated)), '<span class="cell-title">' + esc(p.title) + '</span><div class="cell-sub">' + why(p) + "</div>", who,
        UI.statusBadge(r.status || (p.state === "failed" ? "error" : "ok")) + " " + UI.verdictBadge(r.verify) + (r.undone ? ' <span class="badge">Undone</span>' : ""), r.bytes_freed ? esc(UI.formatBytes(r.bytes_freed)) : "—"];
    }), "Nothing yet.") + '<p class="page-actions"><a class="btn btn-sm btn-ghost" href="#/history">Open the history</a></p>';
  }

  function live(r) {
    var what = r.step === "run" ? "<span>Now running:</span> <strong>" + esc((App.action(r.action) || { title: r.action }).title) + "</strong>" :
      r.step === "plan" ? "<span>Putting the proposals in order…</span>" : r.step === "think" ? "<span>Comparing what was read with the playbooks…</span>" :
      (r.step === "again" ? "<span>Reading again, after the action:</span> <strong>" : "<span>Reading:</span> <strong>") + esc(area(r.area)) + "</strong>" + (r.total ? ' <span class="cell-sub" data-no-i18n>' + r.done + "/" + r.total + "</span>" : "");
    return '<div class="callout callout-info" role="status"><span class="spinner"></span><div>' + what + "</div></div>";
  }

  function figures(v) {
    var l = v.last, n = open(v).length, freed = v.today.reduce(function (s, p) { return s + ((p.run || {}).bytes_freed || 0); }, 0), fine = l && l.status === "ok";
    return '<div class="grid grid-4">' + UI.kpi("Waiting for you", String(n), n ? "Nothing starts until you answer" : "Nothing to decide", n ? "info" : "ok") +
      UI.kpi("Done today", String(v.today.length), freed ? esc(UI.formatBytes(freed)) + " <span>freed</span>" : "", "ok") +
      UI.kpi("Put off", String(v.postponed.length), v.postponed.length ? "They try again by themselves" : "", "info") +
      UI.kpi("Last look", l ? esc(UI.relative(l.finished || l.started)) : "Never", l ? (fine || l.status === "running" ? ORIGIN[l.origin] || "" : ENDED[l.status] || "") : "", l && !fine && l.status !== "running" ? "warning" : "info") + "</div>" + brought(v.gains);
  }
  // What the last thirty days brought, only when there is something to tell: a look that found nothing to do is not a gain.
  function brought(g) {
    if (!g || !g.actions) return "";
    var parts = [[g.fixed, "Problems solved:"], [g.improved, "Settings improved:"], [g.taken_back, "Changes taken back:"]].filter(function (x) { return x[0]; }).map(function (x) { return "<span>" + x[1] + "</span> <strong>" + x[0] + "</strong>"; });
    if (g.bytes) parts.push("<span>Space freed:</span> <strong>" + esc(UI.formatBytes(g.bytes)) + "</strong>");
    return '<div class="rg-sum">' + UI.icon("history") + "<p><span>In the last thirty days</span>" + (parts.length ? " · " + parts.join(" · ") : " · <span>Actions done:</span> <strong>" + g.actions + "</strong>") + "</p>" + UI.button("Open the register", "data-open-register", "btn-sm btn-ghost") + "</div>";
  }

  function problems(v) {
    var s = (v.last && v.last.summary) || {}, unread = Object.keys(s.unread || {});
    return (v.preview ? note("info", "info", "<span>Preview mode: the agents only pretend, and nothing on this PC changes.</span>") : v.admin ? "" :
        note("info", "shield", "<span>Without administrator rights the agents read and propose, but do nothing alone.</span>")) +
      (v.partial ? note("info", "lock", "<span>You see only the areas your role allows.</span>") : "") +
      (s.error ? note("error", "alert", "<strong>The last look did not end well.</strong> " + raw(s.error)) : "") +
      (unread.length ? note("warning", "alert", "<strong>Not everything could be read</strong>, <span>so what was proposed before stays.</span>" + unread.map(function (a) { return "<br><span>" + esc(area(a)) + "</span>: " + raw(s.unread[a]); }).join("")) : "");
  }

  function leftOut(v) {
    var list = ((v.last && v.last.summary) || {}).dropped || [];
    return list.length ? '<details class="ag-out"><summary>Left out of the plan</summary><ul>' + list.map(function (d) {
      return "<li><strong>" + esc((App.action(d.action_id) || { title: d.action_id }).title) + "</strong> · <span>" + (LEFT_OUT[d.why] || "") + "</span></li>"; }).join("") + "</ul></details>" : "";
  }

  function off(v) {
    return UI.card("The agents are off", '<p class="modal-text">Twenty agents, each with its name, its part of the PC and its playbook. You can already talk with them. Turned on, once a day, while nobody uses the PC, they also look by themselves for what helps, what you may notice, how to go back.</p>' +
      '<ul class="ag-how"><li>' + UI.icon("recommendations") + "<span>They propose: you read the reason and answer Do it or No.</span></li><li>" + UI.icon("shield") +
      "<span>If you allow it, they do alone the safe things, and also what can be put back exactly. You see the list before turning them on.</span></li><li>" + UI.icon("history") +
      "<span>Everything they do is written in the register, with what it brought: you can put back one action or a whole round.</span></li><li>" + UI.icon("lock") +
      "<span>Updates, services, programs of others and everything that cannot be undone always ask you.</span></li><li>" + UI.icon("globe") +
      "<span>When an agent is not sure it looks the answer up on Microsoft Learn and Super User, and writes it in its notes for the next time.</span></li></ul>" +
      '<p class="tm-row">' + (can("agents.manage") ? UI.button("Turn on the agents…", "data-on", "btn-primary", "play") : "") + UI.button("Talk to the team", 'data-talk-with="team"', "", "chat") + "</p>" +
      (can("agents.manage") ? "" : '<p class="cell-sub">Your role cannot turn them on.</p>'));
  }

  function today(v) {
    var asked = v.waiting.length ? UI.card("Waiting for you", items(v.waiting, v)) : "";
    if (!v.on) return off(v) + asked;
    return (v.running ? live(v.running) : "") + problems(v) + figures(v) +
      (asked || UI.card("Waiting for you", '<p class="empty">' + (v.last ? "Nothing to decide: the agents have no proposal for you." : "The agents have not looked yet. Press Look now, or wait for the round of the day.") + "</p>")) +
      (v.postponed.length ? UI.card("Put off", '<p class="modal-text">These would start alone, but it was not the right moment. You can start them now.</p>' + items(v.postponed, v)) : "") +
      UI.card("What was done", done(v.today.concat(v.recent)) + leftOut(v)) +
      (v.refused.length ? UI.card("You said no", '<p class="modal-text">A no lasts thirty days, then the agent may ask again.</p><ul class="ag-list">' + v.refused.map(function (p) {
        return '<li class="ag-item"><div class="ag-text"><div class="ag-title"><span class="ag-area">' + UI.icon(who(p.agent).icon) + '</span><strong id="ag-n-' + p.id + '">' + esc(p.title) + '</strong></div><p class="cell-sub"><span>Until</span> ' + esc(UI.formatDate(p.until, false)) +
          '</p></div><div class="ag-actions">' + (allowed(p.action_id) ? UI.button("Ask me again", 'data-rethink="' + p.id + '" aria-describedby="ag-n-' + p.id + '"', "btn-sm btn-ghost") : "") + "</div></li>"; }).join("") + "</ul>") : "");
  }

  /* ---------- dialogs ---------- */
  function wide() { var all = document.querySelectorAll("#modal-root .modal"), m = all[all.length - 1]; if (m) m.classList.add("modal-wide"); return m; }

  function turnOn(v) {
    var ready = v.agents.filter(function (a) { return !a.error; });
    function free(a, mode) { return !ALONE[mode] || possible(a, mode) && doing(a, mode).every(function (x) { return allowed(x.id); }); }
    // The most an agent may do of what was asked for: one with nothing to put back does the safe things, one without those proposes.
    function most(a, mode) { return [mode, "safe", "propose"].filter(function (m) { return free(a, m); })[0]; }
    function able(mode) { return ready.filter(function (a) { return free(a, mode); }); }
    function list(mode, pick) { return able(mode).map(function (a) { return raw(a.name) + " (" + names(pick(a)) + ")"; }).join(", "); }
    var some = able("safe"), more = able("reversible"), before = ready.some(function (a) { return a.mode !== "off"; }), first = more.length ? "reversible" : some.length ? "safe" : "propose";
    function tick(mode) { return !before && mode === first ? " checked" : ""; }
    var p = UI.modal("Turn on the agents", '<p class="modal-text">Choose what they may do. You can change it at any time, also for one agent only.</p><div class="tm-all">' +
      '<label><input type="radio" name="all" value="reversible"' + (more.length ? tick("reversible") : " disabled") + "><span><strong>They do alone the safe things and what can be put back</strong><small><span>Settings, written down before they change, and caches that the programs make again. If the check says that a change did not help, the agent puts it back by itself.</span></small></span></label>" +
      (more.length ? '<details class="tm-list"><summary>Which ones</summary><p class="cell-sub">' + list("reversible", function (a) { return a.reversible; }) + "</p></details>" : "") +
      '<label><input type="radio" name="all" value="safe"' + (some.length ? tick("safe") : " disabled") + "><span><strong>They propose, and do alone the safe things</strong><small><span>By itself:</span> " + list("safe", function (a) { return a.alone; }) + "</small></span></label>" +
      '<label><input type="radio" name="all" value="propose"' + tick("propose") + "><span><strong>They only propose</strong><small>Nothing changes until you say yes.</small></span></label>" +
      '<label><input type="radio" name="all" value="own"' + (before ? " checked" : "") + '><span><strong>I choose for each one</strong></span></label></div><div class="tm-each" data-each' + (before ? "" : " hidden") + ">" + ready.map(function (a) {
        var chosen = before ? a.mode : most(a, first);
        return '<label><span class="tm-by">' + UI.icon(a.icon) + raw(a.name) + '</span><select data-agent="' + a.id + '">' + MODES.map(function (m) {
          return '<option value="' + m[0] + '"' + (m[0] === chosen ? " selected" : "") + (free(a, m[0]) ? "" : " disabled") + ">" + m[1] + "</option>"; }).join("") + "</select></label>"; }).join("") + "</div>" +
      note("info", "shield", "<span>Everything else always asks you. The agents never restart the PC, never delete documents and never install updates of Windows, programs or drivers by themselves.</span>"),
      [{ label: "Cancel", cls: "btn-ghost" }, { label: "Turn them on", cls: "btn-primary", value: function (w) {
        var out = {}, all = w.querySelector("[name=all]:checked").value;
        ready.forEach(function (a) { out[a.id] = all === "own" ? w.querySelector('select[data-agent="' + a.id + '"]').value : most(a, all); });
        return out;
      } }]);
    wide().addEventListener("change", function (e) { if (e.target.name === "all") e.currentTarget.querySelector("[data-each]").hidden = e.target.value !== "own"; });
    return p;
  }

  function details(p) {
    var hours = p.minutes < 1 ? "Less than a minute." : p.minutes < 1.5 ? "About a minute." : "About " + Math.round(p.minutes) + " minutes.";
    var rows = [["Why", why(p)], ["What it does", "<span>" + esc(p.description) + "</span>"], ["What you gain", "<span>" + esc(p.benefit) + "</span>"], ["What you may notice", badge(p.impact) + " <span>" + esc(p.consequence) + "</span>"],
      ["How to go back", "<span>" + esc(p.back) + "</span>"], ["How long", hours], ["Better to wait", (p.now || []).length ? sentences(p.now.map(function (c) { return NOW[c] || c; })) : ""],
      ["Why it does not start alone", sentences(p.held.filter(function (h) { return p.reasons[h]; }).map(function (h) { return p.reasons[h]; }))]];
    return UI.modal(p.title, '<dl class="why-list">' + rows.filter(function (r) { return r[1]; }).map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + r[1] + "</dd>"; }).join("") + "</dl>", [{ label: "Close", cls: "btn-ghost" }].concat(allowed(p.action_id) ?
      [{ label: "No", value: function () { return "no"; } }, { label: "Do it", cls: "btn-primary", value: function () { return "yes"; } }] : []));
  }

  function book(id, changed) {
    return API.get("/agents/playbook/" + id).then(function (b) {
      var manage = can("agents.manage"), step = "";
      var body = '<p class="modal-text"><span>' + esc(b.mission) + '</span></p><p class="modal-text">Everything this agent can propose, what it is for and what it can cost. You can hold an action back; you cannot make it start alone when the rules say that it asks.</p>' + b.entries.map(function (x) {
        var head = x.step === step ? "" : "<h3>" + STEP[x.step] + "</h3>";
        step = x.step;
        return head + '<details class="ag-entry"><summary><strong>' + esc(x.title) + "</strong>" + badge(x.impact) + ((x.alone || x.reversible) && x.choice === "auto" && !x.worse ? '<span class="badge badge-status-' + (x.alone ? 'ok">Can be done alone' : 'info">Alone, if you allow what can be put back') + "</span>" : "") +
          (x.choice === "off" ? '<span class="badge">Never proposed</span>' : "") + '</summary><dl class="why-list">' + [["For", x.goal], ["What you gain", x.benefit], ["What you may notice", x.consequence], ["How to go back", x.back]].map(function (r) {
          return "<dt>" + r[0] + "</dt><dd>" + esc(r[1]) + "</dd>"; }).join("") + "<dt>Not again before</dt><dd>" + (x.every_hours < 48 ? x.every_hours + " hours" : Math.round(x.every_hours / 24) + " days") + "</dd></dl>" +
          (x.worse ? note("warning", "alert", "<span>The last time it left the PC worse than before, so it asks. Choose As the rules say to trust it again.</span>") : "") +
          (manage ? '<label class="ag-hold"><span>What to do with it</span><select data-entry="' + esc(x.action_id) + '">' + [["auto", "As the rules say"], ["ask", "Always ask me"], ["off", "Never propose it"]].filter(function (o) { return o[0] !== "ask" || x.alone || x.reversible; }).map(function (o) {
            return '<option value="' + o[0] + '"' + (o[0] === x.choice ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select></label>" : "") + "</details>";
      }).join("") + (b.on_request.length ? '<details class="ag-entry"><summary><strong>What it does only if you ask</strong></summary><ul class="ag-never">' + b.on_request.map(function (x) {
        return "<li><strong>" + esc(x.title) + "</strong><br><span>" + esc(x.why) + "</span></li>"; }).join("") + "</ul></details>" : "") +
        '<details class="ag-entry"><summary><strong>What it can check</strong></summary><ul class="ag-never">' + b.reports.map(function (x) { return "<li>" + esc(x.title) + "</li>"; }).join("") + "</ul></details>";
      var closed = UI.modal(b.name + " · " + I18N.t(b.scope), body, [{ label: "Close", cls: "btn-primary" }]);
      wide().addEventListener("change", function (e) {
        var s = e.target.closest("[data-entry]");
        if (s) API.put("/agents", { entry: { action_id: s.getAttribute("data-entry"), choice: s.value } }).then(function (v) { UI.toast("Saved.", "ok"); changed(v); }, Speed220.fail);
      });
      return closed;
    });
  }

  window.Agents227 = { why: why };

  /* ---------- the page ---------- */
  var TABS = [{ id: "today", label: "Today", icon: "dashboard" }, { id: "team", label: "The team", icon: "agents" }, { id: "register", label: "Register", icon: "history" }, { id: "notes", label: "Notes and tasks", icon: "notes" }, { id: "models", label: "Models", icon: "cpu" }];
  window.Pages.agents = {
    title: "Agents",
    render: function (el, App) {
      return API.get("/agents").then(function (first) {
        var last = null, shown = "";
        App.setSubtitle("Twenty, each with its own part of the PC");
        // A box of its own: the page can be drawn again in the same place, and its clicks must not be counted twice.
        el.innerHTML = '<div class="ag-root"><div class="ag-main"><div data-head></div>' + TABS.map(function (t) { return '<div class="ag-page" data-tab-group="' + t.id + '" data-' + t.id + (t.id === "today" ? " data-agents" : "") + "></div>"; }).join("") +
          '</div><aside class="ag-chat" data-chat hidden aria-label="Conversation with the agents"></aside></div>';
        var root = el.firstElementChild, main = root.firstElementChild, head = root.querySelector("[data-head]"), host = root.querySelector("[data-today]"), squad = root.querySelector("[data-team]"), side = root.querySelector("[data-chat]");
        function agents() { return last.agents; }
        function draw(v) {
          last = v;
          team = {};
          v.agents.forEach(function (a) { team[a.id] = a; });
          wait();
          if (App.countAgents) App.countAgents(v.on ? open(v).length : 0);
          var now = JSON.stringify(v);
          if (now === shown) return;
          shown = now;
          var place = Access.where(el);
          head.innerHTML = UI.pageHeader("Agents", "", UI.button("Talk to the team", 'data-talk-with="team"', v.on ? "" : "btn-primary", "chat") + (v.on ? (can("scan.run") ? UI.button("Look now", "data-look" + (v.running ? " disabled" : ""), "btn-primary", "search") : "") + (can("agents.manage") ? UI.button("Stop them all", "data-stop", "", "x") : "") : ""));
          host.innerHTML = today(v);
          squad.innerHTML = '<div class="tm-grid">' + v.agents.map(function (a) { return agent(a, v); }).join("") + "</div>";
          Access.back(place, el);
        }
        function load() { return API.get("/agents").then(function (v) { draw(v); return v; }); }
        // Often while something happens, now and then otherwise: a round can start by itself while the page is open.
        var timer = null;
        function wait() {
          var soon = last.running || open(last).length < last.waiting.length;
          clearTimeout(timer);
          timer = setTimeout(function () { if (document.body.contains(host)) load().catch(wait); }, soon ? 1500 : 20000);
        }
        function both() { return Promise.all([load(), side.hidden ? null : talk.load()]); }
        function send(b, promise, text) {
          Speed220.busy(b, true);
          return promise.then(function (v) { if (text) UI.toast(text, "ok"); if (v && v.agents) draw(v); if (!side.hidden) talk.load().catch(function () { /* at the next turn */ }); return v; })
            .catch(function (e) { Speed220.fail(e); both().catch(function () { /* told already */ }); }).then(function (v) { Speed220.busy(b, false); return v; });
        }
        function yes(p, b) {
          var a = App.action(p.action_id), risky = a.risk !== "safe";
          Auth.runExtras([a], App.state.info).then(function (extra) {
            return (risky ? UI.confirm(a.title, [a.warning || p.consequence, p.back].filter(Boolean).map(function (t) { return I18N.t(t); }).join(" ") || I18N.t(a.description), { ok: "Do it", danger: a.risk === "high" }) : Promise.resolve(true)).then(function (ok) {
              if (!ok) return null;
              return send(b, API.post("/agents/proposals/" + p.id + "/approve", Object.assign({ confirmed: risky }, extra))).then(function (r) {
                if (r && r.approval) said(r); else if (r && r.id) App.follow(r.id, [p.area]);
                return both();
              });
            });
          }).catch(Speed220.fail);
        }
        function no(p, b) { send(b, API.post("/agents/proposals/" + p.id + "/refuse", {}), "The agent will not ask again for thirty days."); }
        function mode(id, value, b) {
          var a = team[id], modes = {};
          modes[id] = value;
          var ask = !ALONE[value] || a.mode === value || a.mode === "reversible" ? Promise.resolve(true) : UI.modal(value === "safe" ? "Let the agent do the safe things" : "Let the agent do what can be put back", '<p class="modal-text"><span>It does these alone, one at a time, and checks each result:</span></p><ul class="ag-never">' +
            doing(a, value).map(function (x) { return "<li>" + esc(x.title) + "</li>"; }).join("") + "</ul>" + (value === "safe" ? "" : '<p class="modal-text">Before it changes a setting it writes down what was there. If the check says that it did not help, it puts it back by itself. You find everything in the register, and you can put it back too.</p>') + '<p class="cell-sub">Everything else keeps asking you.</p>', [{ label: "Cancel", cls: "btn-ghost" }, { label: "Allow", cls: "btn-primary", value: function () { return true; } }]);
          ask.then(function (ok) { if (ok) send(b, API.put("/agents", { modes: modes })); });
        }

        draw(first);
        var tabs = UI.pageTabs(main, "agents", TABS, { sharedHead: true });
        var back = null;  // where the focus was when the conversation opened
        var talk = Team228.chat(side, { agents: agents, card: item, closed: function () { side.hidden = true; talk.close(); if (back && document.body.contains(back)) back.focus(); }, models: can("agents.manage") ? function () { if (tabs) tabs.show("models"); bring("models"); if (window.innerWidth <= 1240) side.hidden = true; } : null });
        function converse(id) { back = document.activeElement; return talk.open(id); }
        var parts = { register: Agents230.register(root.querySelector("[data-register]")), notes: Team228.notes(root.querySelector("[data-notes]"), agents, converse), models: Team228.models(root.querySelector("[data-models]"), agents) }, brought = {};
        // The register and the notes are read each time they are opened; the models are looked for only once, because it takes a moment.
        function bring(id) { if (parts[id] && (id !== "models" || !brought[id])) { brought[id] = true; parts[id].load(); } }
        main.addEventListener("click", function (e) { var t = e.target.closest("[data-page-tab]"); if (t) bring(t.getAttribute("data-page-tab")); });
        main.addEventListener("keyup", function (e) { var t = e.target.closest("[data-page-tab]"); if (t && /Arrow/.test(e.key)) bring(t.getAttribute("data-page-tab")); });
        var chosen = main.querySelector('[data-page-tab][aria-selected="true"]');
        if (chosen) bring(chosen.getAttribute("data-page-tab"));

        root.addEventListener("click", function (e) {
          var b = e.target.closest("button");
          if (!b) return;
          var get = function (k) { return b.getAttribute("data-" + k); }, has = function (k) { return b.hasAttribute("data-" + k); };
          var find = function (id) { return side.contains(b) ? talk.find(id) : last.waiting.concat(last.postponed).filter(function (p) { return String(p.id) === id; })[0]; };
          if (has("look")) send(b, API.post("/agents/look", {}));
          else if (has("stop")) send(b, API.post("/agents/stop", {}), last.running && last.running.step === "run" ? "The agents are off. The action already running reaches its end." : "The agents are off.");
          else if (has("on")) turnOn(last).then(function (modes) { if (modes) send(b, API.put("/agents", { on: true, modes: modes }), "The agents are on."); });
          else if (has("yes")) yes(find(get("yes")), b);
          else if (has("no")) no(find(get("no")), b);
          else if (has("more")) {
            API.get("/agents/proposals/" + get("more")).then(function (p) {
              p.reasons = last.reasons;
              return details(p).then(function (v) { if (v === "yes") yes(p, b); else if (v === "no") no(p, b); });
            }).catch(function (x) { Speed220.fail(x); both(); });
          } else if (has("mode")) mode(get("agent"), get("mode"), b);
          else if (has("again")) mode(get("again"), team[get("again")].mode, b);
          else if (has("rethink")) send(b, API.post("/agents/proposals/" + get("rethink") + "/again", {}), "The agent may propose it again at the next look.");
          else if (has("book")) book(get("book"), draw).catch(Speed220.fail);
          else if (has("open-register")) { if (tabs) tabs.show("register"); bring("register"); }
          else if (has("talk-with") && !b.closest("[data-notes]")) converse(get("talk-with"));
        });
        // Arrows move between the choices of an agent, like in every group of radio buttons.
        root.addEventListener("keydown", function (e) {
          var b = e.target.closest("[data-mode]"), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
          if (!b || !step) return;
          e.preventDefault();
          var all = Array.prototype.filter.call(b.parentElement.children, function (x) { return !x.disabled; });
          all[(all.indexOf(b) + step + all.length) % all.length].focus();
        });
        var linked = /[?&]talk=([a-z]+)/.exec(location.hash);  // a link can open a conversation: #/agents?talk=space
        if (linked) converse(linked[1]);
      });
    }
  };
})();
