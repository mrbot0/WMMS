/* 2.27, Agents: one for each area. What waits for an answer comes first, then what was put off, what each agent may do, what
   was done and what the person said no to. Nothing starts from here without its reason and its cost written beside it. */
(function () {
  "use strict";
  window.Pages = window.Pages || {};
  var esc = UI.esc;
  var MODES = [["off", "Off"], ["propose", "It proposes"], ["safe", "It does the safe things"]];
  var IMPACT = { none: ["ok", "You notice nothing"], noticeable: ["info", "You notice it"], interrupts: ["warning", "It interrupts something"], removes: ["error", "It takes something away"] };
  var STEP = { protect: "Protect", repair: "Repair", update: "Keep up to date", clean: "Free space", tune: "Tune" };
  var ORIGIN = { manual: "You asked for it", daily: "The round of the day", alert: "After an alert" };
  var ENDED = { error: "It stopped with an error", interrupted: "The console was closed halfway", stopped: "You stopped it" };
  var LEFT_OUT = { covered: "Another action of the plan already does it.", contrary: "It is the opposite of another action of the plan.", your_choice: "You chose the opposite not long ago." };
  var NOW = { call: "You are in a call.", full_screen: "A program is filling the screen.", in_use: "You are using the PC, and you will notice it.", battery: "The PC is running on battery.", offline: "There is no internet.",
    windows_update: "Windows Update is at work.", company: "This PC belongs to a company, which decides these settings.", remote: "Somebody is connected from another PC." };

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
  function said(r, text) { UI.toast(r && r.approval ? r.message : text, r && r.approval ? "info" : "ok"); }

  /* ---------- pieces ---------- */
  function item(p, v) {
    var mine = allowed(p.action_id), t = "ag-t-" + p.id, ref = 'data-id="' + p.id + '" aria-describedby="' + t + '"';
    var held = p.state === "postponed" ? '<p class="cell-sub">' + sentences(p.held.map(function (h) { return v.reasons[h] || h; })) + "</p>" : "";
    return '<li class="ag-item"><div class="ag-text"><div class="ag-title"><span class="ag-area" title="' + esc(area(p.area)) + '">' + UI.icon(p.area) + '</span><strong id="' + t + '">' + esc(p.title) + "</strong>" + badge(p.impact) +
      "</div><p>" + why(p) + "</p>" + held + '</div><div class="ag-actions">' +
      (p.state === "approved" ? '<span class="ag-live"><span class="dot"></span>It is running</span>' :
        (mine ? UI.button("Do it", 'data-yes="' + p.id + '" ' + ref, "btn-sm btn-primary") + UI.button("No", 'data-no="' + p.id + '" ' + ref, "btn-sm") : '<span class="cell-sub">Your role cannot run it.</span>') +
        UI.button("Details", 'data-more="' + p.id + '" ' + ref, "btn-sm btn-ghost")) + "</div></li>";
  }
  function items(list, v) { return '<ul class="ag-list">' + list.map(function (p) { return item(p, v); }).join("") + "</ul>"; }

  function names(list) { return list.map(function (a) { return "<span>" + esc(a.title) + "</span>"; }).join(", "); }
  function agent(a, v) {
    var locked = !can("agents.manage"), stop = a.stopped;
    var under = a.error ? '<span class="text-error">' + esc(a.error) + "</span>" : a.mode === "safe" ? (a.alone.length ? "<span>By itself:</span> " + names(a.alone) : "<span>No action of this area is safe enough to be done alone.</span>") :
      a.mode === "propose" ? "<span>It changes nothing until you say yes.</span>" : "<span>It does not look.</span>";
    return '<li class="ag-agent"><div class="ag-who"><span class="ag-area">' + UI.icon(a.area) + '</span><div><a class="cell-title" href="#/' + a.area + '">' + esc(area(a.area)) + "</a>" +
      (a.score == null ? "" : ' <span class="hub-score ' + UI.tone(a.score) + '" title="Score">' + a.score + "</span>") + '<div class="cell-sub">' + under + "</div></div></div>" +
      '<div class="segmented" role="radiogroup" aria-label="' + esc(area(a.area)) + '">' + MODES.map(function (m) {
        return '<button type="button" role="radio" aria-checked="' + (a.mode === m[0]) + '" data-mode="' + m[0] + '" data-area="' + a.area + '"' + (locked || a.error ? " disabled" : "") + ">" + m[1] + "</button>"; }).join("") + "</div>" +
      UI.button("What it knows", 'data-book="' + a.area + '"', "btn-sm btn-ghost", "playbooks") +
      (stop ? note("warning", "alert", "<strong>It stopped by itself after two bad results.</strong> " + (stop.action ? "<span>The last one:</span> <span>" + esc((App.action(stop.action) || { title: stop.action }).title) + "</span>. " : "") +
        (locked ? "" : UI.button("Start it again", 'data-again="' + a.area + '"', "btn-sm"))) : "") + "</li>";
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
      r.step === "plan" ? "<span>Putting the proposals in order…</span>" : "<span>Reading:</span> <strong>" + esc(area(r.area)) + "</strong>";
    return '<div class="callout callout-info" role="status"><span class="spinner"></span><div>' + what + "</div></div>";
  }

  function figures(v) {
    var l = v.last, n = open(v).length, freed = v.today.reduce(function (s, p) { return s + ((p.run || {}).bytes_freed || 0); }, 0), fine = l && l.status === "ok";
    return '<div class="grid grid-4">' + UI.kpi("Waiting for you", String(n), n ? "Nothing starts until you answer" : "Nothing to decide", n ? "info" : "ok") +
      UI.kpi("Done today", String(v.today.length), freed ? esc(UI.formatBytes(freed)) + " <span>freed</span>" : "", "ok") +
      UI.kpi("Put off", String(v.postponed.length), v.postponed.length ? "They try again by themselves" : "", "info") +
      UI.kpi("Last look", l ? esc(UI.relative(l.finished || l.started)) : "Never", l ? (fine || l.status === "running" ? ORIGIN[l.origin] || "" : ENDED[l.status] || "") : "", l && !fine && l.status !== "running" ? "warning" : "info") + "</div>";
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

  function page(v) {
    if (!v.on) {
      return UI.card("The agents are off", '<p class="modal-text">There is an agent for each area. Once a day, while nobody uses the PC, it reads its area and compares it with its playbook: what helps, what you may notice, how to go back.</p>' +
        '<ul class="ag-how"><li>' + UI.icon("recommendations") + "<span>It proposes: you read the reason and answer Do it or No.</span></li><li>" + UI.icon("shield") +
        "<span>If you allow it, it does alone only the safe things. You see the list before turning it on.</span></li><li>" + UI.icon("lock") +
        "<span>Updates, services, programs of others and everything that cannot be undone always ask you.</span></li></ul>" +
        (can("agents.manage") ? '<p class="page-actions">' + UI.button("Turn on the agents…", "data-on", "btn-primary", "play") + "</p>" : '<p class="cell-sub">Your role cannot turn them on.</p>')) +
        UI.card("What they know", '<ul class="ag-list">' + v.agents.map(function (a) {
          return '<li class="ag-agent"><div class="ag-who"><span class="ag-area">' + UI.icon(a.area) + '</span><div><span class="cell-title">' + esc(area(a.area)) + '</span><div class="cell-sub">' +
            (a.error ? '<span class="text-error">' + esc(a.error) + "</span>" : "<span>Alone, if you allow it:</span> " + names(a.alone)) + "</div></div></div>" + UI.button("What it knows", 'data-book="' + a.area + '"', "btn-sm btn-ghost", "playbooks") + "</li>"; }).join("") + "</ul>");
    }
    return (v.running ? live(v.running) : "") + problems(v) + figures(v) +
      UI.card("Waiting for you", v.waiting.length ? items(v.waiting, v) : '<p class="empty">' + (v.last ? "Nothing to decide: the agents have no proposal for you." : "The agents have not looked yet. Press Look now, or wait for the round of the day.") + "</p>") +
      (v.postponed.length ? UI.card("Put off", '<p class="modal-text">These would start alone, but it was not the right moment. You can start them now.</p>' + items(v.postponed, v)) : "") +
      UI.card("The agents", '<ul class="ag-list">' + v.agents.map(function (a) { return agent(a, v); }).join("") + "</ul>" + leftOut(v)) +
      UI.card("What was done", done(v.today.concat(v.recent))) +
      (v.refused.length ? UI.card("You said no", '<p class="modal-text">A no lasts thirty days, then the agent may ask again.</p><ul class="ag-list">' + v.refused.map(function (p) {
        return '<li class="ag-item"><div class="ag-text"><div class="ag-title"><span class="ag-area">' + UI.icon(p.area) + '</span><strong id="ag-n-' + p.id + '">' + esc(p.title) + '</strong></div><p class="cell-sub"><span>Until</span> ' + esc(UI.formatDate(p.until, false)) +
          '</p></div><div class="ag-actions">' + (allowed(p.action_id) ? UI.button("Ask me again", 'data-rethink="' + p.id + '" aria-describedby="ag-n-' + p.id + '"', "btn-sm btn-ghost") : "") + "</div></li>"; }).join("") + "</ul>") : "");
  }

  /* ---------- dialogs ---------- */
  function wide() { var all = document.querySelectorAll("#modal-root .modal"), m = all[all.length - 1]; if (m) m.classList.add("modal-wide"); return m; }

  function turnOn(v) {
    var ready = v.agents.filter(function (a) { return !a.error; });
    var p = UI.modal("Turn on the agents", '<p class="modal-text">Choose what each agent may do. You can change it at any time.</p>' + ready.map(function (a) {
      var free = a.alone.length && a.alone.every(function (x) { return allowed(x.id); }), chosen = a.mode !== "off" ? a.mode : free ? "safe" : "propose";
      return '<div class="ag-choice"><label><span>' + esc(area(a.area)) + '</span><select data-area="' + a.area + '">' + MODES.map(function (m) {
        return '<option value="' + m[0] + '"' + (m[0] === chosen ? " selected" : "") + (m[0] === "safe" && !free ? " disabled" : "") + ">" + m[1] + "</option>"; }).join("") + "</select></label>" +
        '<p class="cell-sub" data-alone' + (chosen === "safe" ? "" : " hidden") + "><span>By itself:</span> " + names(a.alone) + "</p></div>"; }).join("") +
      note("info", "shield", "<span>Everything else always asks you. The agents never restart the PC, never delete documents and never install updates of Windows, programs or drivers by themselves.</span>"),
      [{ label: "Cancel", cls: "btn-ghost" }, { label: "Turn them on", cls: "btn-primary", value: function (w) {
        var out = {};
        w.querySelectorAll("select[data-area]").forEach(function (s) { out[s.getAttribute("data-area")] = s.value; });
        return out;
      } }]);
    wide().addEventListener("change", function (e) { e.target.closest(".ag-choice").querySelector("[data-alone]").hidden = e.target.value !== "safe"; });
    return p;
  }

  function details(p) {
    var hours = p.minutes < 1 ? "Less than a minute." : p.minutes < 1.5 ? "About a minute." : "About " + Math.round(p.minutes) + " minutes.";
    var rows = [["Why", why(p)], ["What it does", "<span>" + esc(p.description) + "</span>"], ["What you gain", "<span>" + esc(p.benefit) + "</span>"], ["What you may notice", badge(p.impact) + " <span>" + esc(p.consequence) + "</span>"],
      ["How to go back", "<span>" + esc(p.back) + "</span>"], ["How long", hours], ["Better to wait", p.now.length ? sentences(p.now.map(function (c) { return NOW[c] || c; })) : ""],
      ["Why it does not start alone", sentences(p.held.map(function (h) { return p.reasons[h] || h; }))]];
    return UI.modal(p.title, '<dl class="why-list">' + rows.filter(function (r) { return r[1]; }).map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + r[1] + "</dd>"; }).join("") + "</dl>", [{ label: "Close", cls: "btn-ghost" }].concat(allowed(p.action_id) ?
      [{ label: "No", value: function () { return "no"; } }, { label: "Do it", cls: "btn-primary", value: function () { return "yes"; } }] : []));
  }

  function book(id, changed) {
    return API.get("/agents/playbook/" + id).then(function (b) {
      var manage = can("agents.manage"), step = "";
      var body = '<p class="modal-text">Everything this agent can propose, what it is for and what it can cost. You can hold an action back; you cannot make it start alone when the rules say that it asks.</p>' + b.entries.map(function (x) {
        var head = x.step === step ? "" : "<h3>" + STEP[x.step] + "</h3>";
        step = x.step;
        return head + '<details class="ag-entry"><summary><strong>' + esc(x.title) + "</strong>" + badge(x.impact) + (x.alone && x.choice === "auto" && !x.worse ? '<span class="badge badge-status-ok">Can be done alone</span>' : "") +
          (x.choice === "off" ? '<span class="badge">Never proposed</span>' : "") + '</summary><dl class="why-list">' + [["For", x.goal], ["What you gain", x.benefit], ["What you may notice", x.consequence], ["How to go back", x.back]].map(function (r) {
          return "<dt>" + r[0] + "</dt><dd>" + esc(r[1]) + "</dd>"; }).join("") + "<dt>Not again before</dt><dd>" + (x.every_hours < 48 ? x.every_hours + " hours" : Math.round(x.every_hours / 24) + " days") + "</dd></dl>" +
          (x.worse ? note("warning", "alert", "<span>The last time it left the PC worse than before, so it asks. Choose As the rules say to trust it again.</span>") : "") +
          (manage ? '<label class="ag-hold"><span>What to do with it</span><select data-entry="' + esc(x.action_id) + '">' + [["auto", "As the rules say"], ["ask", "Always ask me"], ["off", "Never propose it"]].filter(function (o) { return o[0] !== "ask" || x.alone; }).map(function (o) {
            return '<option value="' + o[0] + '"' + (o[0] === x.choice ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select></label>" : "") + "</details>";
      }).join("") + (b.unused.length ? '<details class="ag-entry"><summary><strong>What it never proposes</strong></summary><ul class="ag-never">' + b.unused.map(function (x) {
        return "<li><strong>" + esc(x.title) + "</strong><br><span>" + esc(x.why) + "</span></li>"; }).join("") + "</ul></details>" : "");
      var closed = UI.modal("What the agent knows", body, [{ label: "Close", cls: "btn-primary" }]);
      wide().addEventListener("change", function (e) {
        var s = e.target.closest("[data-entry]");
        if (s) API.put("/agents", { entry: { action_id: s.getAttribute("data-entry"), choice: s.value } }).then(function (v) { UI.toast("Saved.", "ok"); changed(v); }, Speed220.fail);
      });
      return closed;
    });
  }

  window.Agents227 = { why: why };

  /* ---------- the page ---------- */
  window.Pages.agents = {
    title: "Agents",
    render: function (el, App) {
      return API.get("/agents").then(function (first) {
        var last = null, shown = "";
        App.setSubtitle("One for each area, with its own playbook");
        // A box of its own: the page can be drawn again in the same place, and its clicks must not be counted twice.
        el.innerHTML = '<div class="ag-root"><div data-head></div><div class="ag-page" data-agents></div></div>';
        var root = el.firstElementChild, head = root.querySelector("[data-head]"), host = root.querySelector("[data-agents]");
        function draw(v) {
          last = v;
          wait();
          if (App.countAgents) App.countAgents(v.on ? open(v).length : 0);
          var now = JSON.stringify(v);
          if (now === shown) return;
          shown = now;
          var place = Access.where(el);
          head.innerHTML = UI.pageHeader("Agents", "", v.on ? (can("scan.run") ? UI.button("Look now", "data-look" + (v.running ? " disabled" : ""), "btn-primary", "search") : "") + (can("agents.manage") ? UI.button("Stop them all", "data-stop", "", "x") : "") : "");
          host.innerHTML = page(v);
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
        function send(b, promise, text) {
          Speed220.busy(b, true);
          return promise.then(function (v) { if (text) UI.toast(text, "ok"); if (v && v.agents) draw(v); return v; }).catch(function (e) { Speed220.fail(e); load().catch(function () { /* told already */ }); }).then(function (v) { Speed220.busy(b, false); return v; });
        }
        function yes(p, b) {
          var a = App.action(p.action_id), risky = a.risk !== "safe";
          Auth.runExtras([a], App.state.info).then(function (extra) {
            return (risky ? UI.confirm(a.title, [a.warning || p.consequence, p.back].filter(Boolean).map(function (t) { return I18N.t(t); }).join(" "), { ok: "Do it", danger: a.risk === "high" }) : Promise.resolve(true)).then(function (ok) {
              if (!ok) return null;
              return send(b, API.post("/agents/proposals/" + p.id + "/approve", Object.assign({ confirmed: risky }, extra))).then(function (r) {
                if (r && r.approval) said(r); else if (r && r.id) App.follow(r.id, [p.area]);
                return load();
              });
            });
          }).catch(Speed220.fail);
        }
        function no(p, b) { send(b, API.post("/agents/proposals/" + p.id + "/refuse", {}), "The agent will not ask again for thirty days."); }
        function mode(id, value, b) {
          var a = last.agents.filter(function (x) { return x.area === id; })[0], modes = {};
          modes[id] = value;
          var ask = value !== "safe" || a.mode === "safe" ? Promise.resolve(true) : UI.modal("Let the agent do the safe things", '<p class="modal-text"><span>It does these alone, one at a time, and checks each result:</span></p><ul class="ag-never">' +
            a.alone.map(function (x) { return "<li>" + esc(x.title) + "</li>"; }).join("") + '</ul><p class="cell-sub">Everything else keeps asking you.</p>', [{ label: "Cancel", cls: "btn-ghost" }, { label: "Allow", cls: "btn-primary", value: function () { return true; } }]);
          ask.then(function (ok) { if (ok) send(b, API.put("/agents", { modes: modes })); });
        }
        root.addEventListener("click", function (e) {
          var b = e.target.closest("button");
          if (!b) return;
          var get = function (k) { return b.getAttribute("data-" + k); }, has = function (k) { return b.hasAttribute("data-" + k); };
          var find = function (id) { return last.waiting.concat(last.postponed).filter(function (p) { return String(p.id) === id; })[0]; };
          if (has("look")) send(b, API.post("/agents/look", {}));
          else if (has("stop")) send(b, API.post("/agents/stop", {}), last.running && last.running.step === "run" ? "The agents are off. The action already running reaches its end." : "The agents are off.");
          else if (has("on")) turnOn(last).then(function (modes) { if (modes) send(b, API.put("/agents", { on: true, modes: modes }), "The agents are on."); });
          else if (has("yes")) yes(find(get("yes")), b);
          else if (has("no")) no(find(get("no")), b);
          else if (has("more")) {
            API.get("/agents/proposals/" + get("more")).then(function (p) {
              p.reasons = last.reasons;
              return details(p).then(function (v) { if (v === "yes") yes(p, b); else if (v === "no") no(p, b); });
            }).catch(function (x) { Speed220.fail(x); load(); });
          } else if (has("mode")) mode(get("area"), get("mode"), b);
          else if (has("again")) mode(get("again"), last.agents.filter(function (x) { return x.area === get("again"); })[0].mode, b);
          else if (has("rethink")) send(b, API.post("/agents/proposals/" + get("rethink") + "/again", {}), "The agent may propose it again at the next look.");
          else if (has("book")) book(get("book"), draw).catch(Speed220.fail);
        });
        // Arrows move between the three choices of an agent, like in every group of radio buttons.
        root.addEventListener("keydown", function (e) {
          var b = e.target.closest("[data-mode]"), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
          if (!b || !step) return;
          e.preventDefault();
          var all = Array.prototype.slice.call(b.parentElement.children);
          all[(all.indexOf(b) + step + all.length) % all.length].focus();
        });
        draw(first);
      });
    }
  };
})();
