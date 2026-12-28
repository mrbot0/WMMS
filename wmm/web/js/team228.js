/* 2.28, the team of twenty: talking with one of them or with all, what they wrote down and have to do later, the models that
   make them think. pages/agents.js puts these pieces in its tabs. What comes from the PC, from a model or from the internet is
   always shown as text: nothing in it can become a button or a script. */
(function () {
  "use strict";
  var esc = UI.esc;
  var TEAM = "team";
  // What to ask, to begin with: the first questions people have, in the words they use.
  var ASK = {
    team: ["How is the PC?", "The PC is slow", "Is there something to clean?"],
    space: ["What takes up the most space?", "Can I free some space safely?"], cleanup: ["Clean the temporary files", "Empty the Recycle Bin"], disks: ["Are my disks healthy?", "Check the disks every week"],
    backup: ["Do I have restore points?", "Create a restore point"], repair: ["Are the Windows files damaged?", "Is Windows activated?"], crashes: ["Why did the PC restart by itself?", "Which programs crash the most?"],
    services: ["Which services can I turn off?", "Is any service stopped that should run?"], speed: ["What is slowing down the PC?", "What is using the memory?"], power: ["How is the battery?", "Why does the PC get hot?"],
    games: ["Which graphics card do I have?", "Games stutter: what can I do?"], internet: ["How fast is my connection?", "Some sites do not open"], lan: ["Who is connected to my network?", "The Wi‑Fi drops often"],
    startup: ["Which programs start with Windows?", "Why does Windows take so long to start?"], desktop: ["Remove the widgets from the taskbar", "My icons are blank"], apps: ["Which programs can I update?", "Which programs are installed?"],
    antivirus: ["Is the antivirus on?", "Run a quick scan"], access: ["Is Remote Desktop open?", "Who is an administrator of this PC?"], privacy: ["What does Windows tell Microsoft?", "Turn off the advertising"],
    updates: ["Are there updates that failed?", "Which version of Windows do I have?"], devices: ["Do all the devices work?", "Which drivers are old?"]
  };
  var STEP = { wait: "Waiting for its turn…", think: "Thinking…", look: "Looking at", check: "Checking", "do": "Preparing", search: "Searching", notes: "From the notes", note: "Written in the notes", task: "Written among the tasks", pass: "Passed to" };
  var EVERY = { once: "Once", day: "Every day", week: "Every week", month: "Every month" };
  var PLACE = { pc: "On this PC", lan: "In your network", service: "Service on the internet" };

  function raw(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  function filled(template, figures) { return raw(I18N.t(template).replace(/\{(\w+)\}/g, function (m, k) { return figures && figures[k] != null ? I18N.t(String(figures[k])) : m; })); }
  function manage() { return !window.Auth || Auth.can("agents.manage"); }
  function badge(text, tone) { return '<span class="badge' + (tone ? " badge-status-" + tone : "") + '">' + esc(text) + "</span>"; }
  // Only the two sites the agents read, written as a link; anything else stays a text.
  function link(url, text) { return /^https:\/\/(learn\.microsoft\.com|superuser\.com)\//.test(url || "") ? '<a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + esc(text) + "</a>" : esc(text); }
  function face(a) { return '<span class="tm-face" aria-hidden="true">' + UI.icon(a ? a.icon : "agents") + "</span>"; }
  /* What a model writes: paragraphs, bullets, bold and code. Everything is escaped first. */
  function prose(text) {
    var out = [], list = null;
    String(text).split(/\n+/).forEach(function (line) {
      var bullet = /^\s*(?:[-*•]|\d{1,2}[.)])\s+(.*)$/.exec(line);
      var html = esc(bullet ? bullet[1] : line.replace(/^#+\s*/, "")).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
      if (!html.trim()) return;
      if (bullet) { if (!list) { list = []; out.push(list); } list.push("<li>" + html + "</li>"); } else { list = null; out.push("<p>" + html + "</p>"); }
    });
    return '<div class="tm-prose" data-no-i18n>' + out.map(function (x) { return Array.isArray(x) ? "<ul>" + x.join("") + "</ul>" : x; }).join("") + "</div>";
  }

  /* ---------- the conversation ----------
     options: agents (the list of the page), card(p) -> html of a proposal, acted() after an answer to a proposal, closed(). */
  function chat(host, options) {
    var where = TEAM, view = null, drawn = "", timer = null, known = {}, turn = 0;
    function agent(id) { return options.agents().filter(function (a) { return a.id === id; })[0]; }

    host.innerHTML = '<header class="tm-head"><span data-face></span><label class="tm-who"><span class="sr-only">Who you talk with</span><select data-with></select><small data-scope></small></label>' +
      '<button type="button" class="icon-btn" data-forget title="Delete this conversation" aria-label="Delete this conversation">' + UI.icon("trash") + "</button>" +
      '<button type="button" class="icon-btn" data-close title="Close" aria-label="Close">' + UI.icon("x") + "</button></header>" +
      '<div class="tm-talk" data-talk role="log" aria-live="polite" aria-label="Conversation" tabindex="0"></div>' +
      '<form class="tm-write" data-write><textarea rows="1" maxlength="2000" placeholder="' + esc(I18N.t("Ask, or give a task…")) + '" aria-label="' + esc(I18N.t("Your message")) + '"></textarea>' +
      '<button class="btn btn-primary" data-send title="Send" aria-label="Send">' + UI.icon("send") + '</button><button type="button" class="btn" data-hush hidden>Stop</button></form><p class="tm-foot" data-foot></p>';
    var $ = function (s) { return host.querySelector(s); };
    var talk = $("[data-talk]"), box = $("textarea");

    function people() {
      $("[data-with]").innerHTML = '<option value="team">' + esc(I18N.t("The whole team")) + "</option>" + options.agents().map(function (a) {
        return '<option value="' + a.id + '"' + (a.id === where ? " selected" : "") + ">" + esc(a.name) + " · " + esc(I18N.t(a.scope)) + ((known[a.id] || {}).unread ? " •" : "") + "</option>"; }).join("");
      $("[data-with]").value = where;
      var a = agent(where);
      $("[data-face]").innerHTML = face(a);
      $("[data-scope]").textContent = a ? I18N.t(a.mission) : I18N.t("Write what you need: whoever knows about it answers.");
    }

    function steps(list) {
      if (!list || !list.length) return "";
      return '<details class="tm-steps"><summary>What I did</summary><ul>' + list.map(function (s) {
        var what = s.step === "look" || s.step === "check" || s.step === "do" ? "<span>" + esc(s.what) + "</span>" : raw(s.what);
        return "<li" + (s.ok ? "" : ' class="tm-bad"') + "><span>" + esc((STEP[s.step] || s.step).replace("…", "")) + "</span>" + (s.what ? ": " + what : "") + (s.ok ? "" : " · <span>" + (s.step === "search" ? "nothing found" : "it did not work") + "</span>") + "</li>"; }).join("") + "</ul></details>";
    }

    var SHORT = 14;  // lines: a short result is the answer, and is there to be read; a long one opens with a click

    function block(b, m) {
      if (b.kind === "text") return "<p>" + filled(b.template, b.figures) + "</p>";
      if (b.kind === "said") return prose(b.text);
      if (b.kind === "check") return '<details class="tm-check"' + (b.lines.length && b.lines.length <= SHORT && b.status !== "preview" ? " open" : "") + '><summary><strong>' + esc(b.title) + "</strong> " + UI.statusBadge(b.status) + (b.note ? '<span class="cell-sub">' + esc(b.note) + "</span>" : "") + "</summary>" +
        (b.lines.length ? '<pre class="cell-mono">' + esc(b.lines.join("\n")) + "</pre>" : '<p class="cell-sub">Nothing to show.</p>') + "</details>";
      if (b.kind === "found") return b.items.map(function (f) {
        return '<blockquote class="tm-found"><strong data-no-i18n>' + link(f.url, f.title) + '</strong><div data-no-i18n>' + esc(f.text).replace(/\n/g, "<br>") + "</div>" + (f.source ? "<cite data-no-i18n>" + esc(f.source.split(":")[0]) + "</cite>" : "") + "</blockquote>"; }).join("");
      if (b.kind === "task") return '<p class="tm-task">' + UI.icon("schedules") + raw(b.what) + "<span>·</span><span>" + EVERY[b.every] + "</span><span>·</span><span>Next time:</span> " + esc(UI.formatDate(b.next)) + "</p>";
      if (b.kind === "who") {
        var a = agent(b.agent);
        return a ? "<p><span>I am</span> <strong data-no-i18n>" + esc(a.name) + "</strong>. <span>" + esc(a.mission) + "</span></p>" + examples(a.id) :
          "<p>We are twenty, each with its own part of the PC. Write what you need, or choose one of us above.</p>" + examples(TEAM);
      }
      return "";
    }
    function examples(id) {
      return '<div class="tm-ask">' + (ASK[id] || []).map(function (t) { return '<button type="button" class="tm-chip" data-ask="' + esc(t) + '">' + esc(t) + "</button>"; }).join("") + "</div>";
    }

    function message(m) {
      var c = m.content, a = agent(m.agent);
      if (m.side !== "agent") return '<div class="tm-msg tm-mine">' + (m.side === "task" ? '<small class="tm-by">' + UI.icon("schedules") + "<span>A task you gave</span></small>" : "") + '<div class="tm-bubble" data-no-i18n>' + esc(c.text) + "</div></div>";
      var sources = (c.sources || []).filter(function (s) { return !c.blocks.some(function (b) { return b.kind === "found"; }) && s.url; });
      return '<div class="tm-msg">' + (where === TEAM && a ? '<small class="tm-by">' + UI.icon(a.icon) + raw(a.name) + " · <span>" + esc(a.scope) + "</span></small>" : "") + '<div class="tm-bubble">' +
        (c.trouble ? note("warning", "alert", "<span>The model could not answer, so I used my playbook.</span> <span>" + esc(c.trouble) + "</span>") : "") + c.blocks.map(function (b) { return block(b, m); }).join("") +
        (c.cards.length ? '<ul class="ag-list tm-cards">' + c.cards.map(function (n) { return view.cards[n] ? options.card(view.cards[n], view) : ""; }).join("") + "</ul>" : "") +
        (sources.length ? '<p class="cell-sub"><span>Sources:</span> <span data-no-i18n>' + sources.map(function (s) { return link(s.url, s.title); }).join(" · ") + "</span></p>" : "") + steps(c.steps) +
        '</div><small class="tm-when">' + "<span>" + esc(UI.relative(m.created)) + "</span>" + (c.model && c.model.model ? " · " + raw(c.model.model) : "") + "</small></div>";
    }

    function draw(v) {
      view = v;
      var now = JSON.stringify([v.messages, v.cards, v.unanswered]), below = talk.scrollHeight - talk.scrollTop - talk.clientHeight < 60, fresh = now !== drawn;
      if (fresh) {
        var open = Array.prototype.map.call(talk.querySelectorAll("details"), function (d) { return d.open; });
        var first = drawn === "";
        drawn = now;
        talk.innerHTML = (v.messages.length ? v.messages.map(message).join("") : '<div class="tm-empty">' + face(agent(where)) + "<p>" + (where === TEAM ? "Write what you need: whoever knows about it answers." : "Ask me something, or give me a task.") + "</p>" + examples(where) + "</div>") +
          (v.unanswered ? note("warning", "alert", "<span>The console was closed before the answer: write again.</span>") : "") + '<div data-live></div>';
        if (!first) talk.querySelectorAll("details").forEach(function (d, i) { if (open[i]) d.open = true; });
        below = below || first;
      }
      var l = v.live, live = talk.querySelector("[data-live]");
      var html = l ? '<div class="tm-msg"><div class="tm-bubble tm-live"><span class="spinner" aria-hidden="true"></span><span>' + (STEP[l.step] || STEP.think) + "</span>" + (l.what ? " " + (l.step === "search" ? raw(l.what) : "<strong>" + esc(l.what) + "</strong>") : "") + (l.minutes ? " <small>" + (l.minutes === 1 ? "About a minute." : "About " + l.minutes + " minutes.") + "</small>" : "") + "</div></div>" : "";
      if (live.innerHTML !== html) live.innerHTML = html;
      if (below || fresh && v.messages.length && v.messages[v.messages.length - 1].side !== "agent") talk.scrollTop = talk.scrollHeight;
      $("[data-send]").hidden = !!l;
      $("[data-hush]").hidden = !l;
      $("[data-foot]").innerHTML = (v.model && v.model.model ? "<span>It thinks with</span> <strong data-no-i18n>" + esc(v.model.model) + "</strong> · <span>" + PLACE[v.model.place] + "</span>" : "<span>It answers from its playbook, without a model.</span>") +
        (options.models ? ' <button type="button" class="link-btn" data-models>' + (v.model && v.model.model ? "Change the model" : "Choose a model") + "</button>" : "");
      clearTimeout(timer);
      timer = setTimeout(function () { if (document.body.contains(host) && !host.hidden) load().catch(function () { draw(v); }); }, l ? 900 : 12000);
    }
    function load() {
      var mine = ++turn, who = where;
      return API.get("/agents/talks/" + who).then(function (v) { if (mine === turn && who === where) draw(v); });
    }
    function said(promise) {  // the answer of a change is the conversation as it is now
      var mine = ++turn;
      return promise.then(function (v) { if (mine === turn) draw(v); }, function (e) { Speed220.fail(e); });
    }
    function send(text) {
      text = text.trim();
      if (!text || view && view.live) return;
      box.value = "";
      grow();
      said(API.post("/agents/talks/" + where, { text: text, lang: I18N.lang() }));
    }
    function grow() { box.style.height = "auto"; box.style.height = Math.min(160, box.scrollHeight + 2) + "px"; }
    function open(id, text) {
      where = id === TEAM || agent(id) ? id : TEAM;
      drawn = "";
      host.hidden = false;
      people();
      talk.innerHTML = '<div class="tm-empty"><span class="spinner"></span></div>';
      API.get("/agents/talks").then(function (r) { known = r.talks; if (known[where]) known[where].unread = 0; people(); }).catch(function () { /* the marks can wait */ });
      box.focus({ preventScroll: true });
      return load().then(function () { if (text) send(text); }).catch(function (e) { talk.innerHTML = UI.errorBox(e); });
    }

    $("[data-write]").addEventListener("submit", function (e) { e.preventDefault(); send(box.value); });
    box.addEventListener("input", grow);
    box.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(box.value); } });
    $("[data-with]").addEventListener("change", function (e) { open(e.target.value); });
    host.addEventListener("keydown", function (e) { if (e.key === "Escape") { e.stopPropagation(); options.closed(); } });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-ask")) send(I18N.t(b.getAttribute("data-ask")));
      else if (b.hasAttribute("data-hush")) said(API.post("/agents/talks/" + where + "/stop", {}));
      else if (b.hasAttribute("data-close")) options.closed();
      else if (b.hasAttribute("data-models")) options.models();
      else if (b.hasAttribute("data-forget")) UI.confirm("Delete this conversation?", I18N.t("The messages go away. The notes and the tasks stay."), { ok: "Delete", danger: true }).then(function (ok) {
        if (ok) { drawn = ""; said(API.del("/agents/talks/" + where)); } });
    });
    return { open: open, load: load, find: function (id) { return view && view.cards[id]; }, close: function () { clearTimeout(timer); turn++; } };
  }

  /* ---------- notes and tasks ---------- */
  function notes(host, agents, talk) {
    var data = null, text = "";
    function who(id) { var a = agents().filter(function (x) { return x.id === id; })[0]; return a ? '<span class="tm-by">' + UI.icon(a.icon) + raw(a.name) + "</span>" : esc(id); }
    function list() {
      var shown = data.notes.filter(function (n) { return n.state === "known" && (!text || (n.question + " " + n.answer + " " + n.source).toLowerCase().indexOf(text) >= 0); });
      return shown.length ? '<ul class="tm-notes">' + shown.map(function (n) {
        var same = n.question === n.answer;
        return '<li><div class="tm-note-head">' + who(n.agent) + '<span class="cell-sub">' + esc(UI.formatDate(n.created, false)) + "</span>" + (n.mine || manage() ? '<button type="button" class="icon-btn" data-note="' + n.id + '" title="Delete this note" aria-label="Delete this note">' + UI.icon("trash") + "</button>" : "") + "</div>" +
          (same ? "" : '<strong data-no-i18n>' + esc(n.question) + "</strong>") + '<div class="tm-clip" data-no-i18n>' + esc(n.answer).replace(/\n/g, "<br>") + "</div>" + '<div class="cell-sub">' + (n.url ? '<span data-no-i18n>' + link(n.url, n.source || n.url) + "</span>" :
            "<span>" + (n.origin === "person" ? "You told it" : "It noted it by itself") + "</span>") + (n.used ? " · <span>Used again</span>: " + n.used : "") + "</div></li>"; }).join("") + "</ul>" : '<p class="empty">' + (text ? "No match." : "No notes yet. When an agent is not sure it looks the answer up and writes it here, so next time it knows.") + "</p>";
    }
    function draw() {
      var open = data.notes.filter(function (n) { return n.state === "open"; });
      host.innerHTML = (data.research ? "" : note("info", "info", "<span>Searching on the internet is turned off, so the agents use only their playbook and these notes.</span> <a href=\"#/settings?tab=app\">Settings</a>")) +
        UI.card("Tasks", '<p class="modal-text">Write to an agent something like “check the disks every week”: it does it at that time and leaves the answer in the conversation.</p>' + UI.table([{ title: "What to do" }, { title: "Agent" }, { title: "How often" }, { title: "Next time" }, { title: "" }], data.tasks.map(function (t) {
          return [t.mine ? raw(t.what) : '<span class="cell-sub">A task of another person</span>', who(t.agent), "<span>" + EVERY[t.every] + "</span>", esc(UI.formatDate(t.next)), (t.mine ? UI.button("Open the conversation", 'data-talk-with="' + t.agent + '"', "btn-sm btn-ghost") : "") + UI.button("Remove", 'data-task="' + t.id + '"', "btn-sm")]; }), "No task yet.")) +
        (open.length ? UI.card("Doubts still open", '<p class="modal-text">There was no internet, or no good answer. The agents try again once a day, for five days.</p><ul class="tm-notes">' + open.map(function (n) {
          return '<li><div class="tm-note-head">' + who(n.agent) + '<span class="cell-sub">' + esc(UI.formatDate(n.created, false)) + "</span></div><div data-no-i18n>" + esc(n.question) + "</div></li>"; }).join("") + "</ul>") : "") +
        UI.card("What they learned", '<p class="modal-text">The answers found on Microsoft Learn and Super User, and what you asked to remember. Every agent reads the notes of the others. What comes from your conversations is only yours; what the agents noted in their rounds is of whoever may see this page. They are kept for six months, then looked up again.</p>' +
          '<input type="search" class="tm-search" placeholder="Search the notes…" aria-label="Search the notes" value="' + esc(text) + '"><div data-list>' + list() + "</div>");
    }
    function load() { return API.get("/agents/notes").then(function (d) { data = d; draw(); }).catch(function (e) { host.innerHTML = UI.errorBox(e); }); }
    host.addEventListener("input", function (e) { if (e.target.classList.contains("tm-search")) { text = e.target.value.trim().toLowerCase(); host.querySelector("[data-list]").innerHTML = list(); } });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      var n = b.getAttribute("data-note"), t = b.getAttribute("data-task");
      if (n || t) { Speed220.busy(b, true); API.del("/agents/" + (n ? "notes/" + n : "tasks/" + t)).then(function (d) { data = d; draw(); }, function (x) { Speed220.fail(x); load(); }); }
      else if (b.hasAttribute("data-talk-with")) talk(b.getAttribute("data-talk-with"));
    });
    return { load: load };
  }

  /* ---------- models ---------- */
  function modelsTab(host, agents) {
    var data = null;
    function choices(value, first) {
      var seen = value === "" || value === "none";
      return first + data.servers.filter(function (s) { return s.models.length; }).map(function (s) {
        return '<optgroup label="' + esc(I18N.t(s.name)) + " · " + esc(I18N.t(PLACE[s.place])) + '">' + s.models.map(function (m) { if (m.id === value) seen = true; return '<option value="' + esc(m.id) + '"' + (m.id === value ? " selected" : "") + ">" + esc(m.name) + (m.outside && s.place !== "service" ? " · " + esc(I18N.t(PLACE.service)) : "") + "</option>"; }).join("") + "</optgroup>"; }).join("") +
        (seen ? "" : '<option value="' + esc(value) + '" selected>' + esc(value.split("/").slice(1).join("/")) + " · " + esc(I18N.t("not found now")) + "</option>");
    }
    function server(s) {
      return '<li class="tm-server"><div><strong data-no-i18n>' + esc(I18N.t(s.name)) + "</strong> " + badge(PLACE[s.place], s.place === "service" ? "warning" : "ok") + '<div class="cell-sub">' +
        (s.error ? '<span class="text-error">' + esc(s.error) + "</span>" : s.models.length ? '<span data-no-i18n>' + s.models.slice(0, 6).map(function (m) { return esc(m.name); }).join(", ") + (s.models.length > 6 ? " +" + (s.models.length - 6) : "") + "</span>" : "<span>It is running, but it has no model yet: download one from there.</span>") + "</div></div></li>";
    }
    function draw() {
      var ro = data.mine ? "" : " disabled", none = '<option value="">' + esc(I18N.t("No model: the playbook only")) + "</option>";
      var own = agents().filter(function (a) { return data.agents[a.id]; }).length;
      host.innerHTML = UI.card("How the agents think", '<p class="modal-text">Without a model every agent answers from its playbook, its readings and its notes. With a model it understands what you write much better and reasons on what it reads. Whatever the model says, it can do only what the playbook and your choices allow.</p>' +
          '<div class="form tm-form"><label>Model of all the agents<select data-default' + ro + ">" + choices(data["default"], none) + '</select></label><div class="tm-row">' + (data["default"] && data.mine ? UI.button("Try it", "data-try", "", "play") : "") + UI.button("Look again", "data-again", "btn-ghost", "refresh") + '</div></div><p class="cell-sub" data-tried role="status"></p>' +
          '<details class="ag-entry"' + (own ? " open" : "") + "><summary><strong>A different model for one agent</strong>" + (own ? badge(String(own), "ok") : "") + '</summary><div class="tm-each">' + agents().map(function (a) {
            var mine = data.agents[a.id] || "";
            return '<label><span class="tm-by">' + UI.icon(a.icon) + raw(a.name) + '</span><select data-agent="' + a.id + '"' + ro + ">" + choices(mine === "none" ? "none" : mine, '<option value="">' + esc(I18N.t("Like the others")) + '</option><option value="none"' + (mine === "none" ? " selected" : "") + ">" + esc(I18N.t("No model: the playbook only")) + "</option>") + "</select></label>"; }).join("") + "</div></details>") +
        "<div data-pool></div>" + UI.card("Models found", (data.servers.length ? '<ul class="ag-list">' + data.servers.map(server).join("") + "</ul>" : '<p class="empty">No model on this PC now.</p>') +
          '<p class="modal-text"><span>These programs run a model on your PC, free and without sending anything out:</span> <span data-no-i18n>' + data.known.map(esc).join(", ") + '</span>. <span>Open one, download a model there, then press Look again.</span></p>') +
        UI.card("Services on the internet", note("warning", "shield", "<strong>Your messages and what the agent reads go to the service you choose.</strong> <span>Names of people, networks and folders, addresses, serial numbers and keys are taken out first. The service may ask you to pay for each request.</span>") +
          (data.allowed ? "" : note("info", "info", "<span>Models outside this PC are turned off (Settings › Connections).</span>")) + '<ul class="ag-list">' + data.services.map(function (s) {
            if (s.id === "custom") return "";
            return '<li class="tm-server"><div><strong data-no-i18n id="tm-s-' + s.id + '">' + esc(s.name) + "</strong> " + (s.key ? badge("Key saved", "ok") : s.ready ? badge("It uses the key of the assistant", "ok") : "") + "</div>" + (data.mine ? '<form class="tm-key" data-key="' + s.id + '"><input type="password" autocomplete="off" placeholder="' + (s.key ? "Write a new key" : "Paste your key") + '" aria-labelledby="tm-s-' + s.id + '">' +
              '<button class="btn btn-sm">Save</button>' + (s.key ? UI.button("Remove", 'data-unkey="' + s.id + '"', "btn-sm btn-ghost") : "") + "</form>" : "") + "</li>"; }).join("") + "</ul>" +
          '<div class="form tm-form"><label>Requests in a day, at most<input type="number" min="1" max="5000" data-limit value="' + data.limit + '"' + ro + '><span class="hint"><span>Used today:</span> ' + data.used + "</span></label></div>") +
        UI.card("Another server", '<p class="modal-text">Any server that speaks like OpenAI: a PC of your network, a company server, vLLM, LiteLLM and others.</p><form class="form tm-form" data-url><label>Address<input value="' + esc(data.url) + '" placeholder="http://192.168.1.20:11434/v1"' + ro + '></label>' + (data.mine ? '<div class="tm-row"><button class="btn">Save</button></div>' : "") + "</form>" +
          (data.url && data.mine ? '<form class="tm-key" data-key="custom"><input type="password" autocomplete="off" placeholder="Key, if it wants one" aria-label="Key, if it wants one"><button class="btn btn-sm">Save the key</button></form>' : ""));
      Agents230.pool(host.querySelector("[data-pool]"), data.pool, { mine: data.mine, chosen: function () { return data["default"]; }, use: function (id) { choose(id, { "default": id }); }, changed: function () { load(true); } });
    }
    function load(again) {
      if (!data) host.innerHTML = '<div class="card"><div class="card-body"><p class="tm-live"><span class="spinner"></span><span>Looking for the models…</span></p></div></div>';
      return API.get("/agents/models" + (again ? "?again=1" : "")).then(function (d) { data = d; draw(); }).catch(function (e) { host.innerHTML = UI.errorBox(e); });
    }
    function save(body, text) { return API.put("/agents/models", body).then(function (d) { data = d; draw(); UI.toast(text || "Saved.", "ok"); }, function (e) { Speed220.fail(e); draw(); }); }
    function outside(id) { return data.servers.some(function (s) { return s.models.some(function (m) { return m.id === id && (s.place === "service" || m.outside); }); }); }
    // The first time a service is chosen the person reads what leaves the PC.
    function choose(id, body) {
      (outside(id) ? UI.confirm("Use a service on the internet?", I18N.t("What you write to the agents and what they read on this PC goes to this service, without names, addresses, serial numbers and keys."), { ok: "Use this service" }) : Promise.resolve(true)).then(function (ok) { if (ok) save(body); else draw(); });
    }
    host.addEventListener("change", function (e) {
      var t = e.target, one = {};
      if (t.hasAttribute("data-default")) choose(t.value, { "default": t.value });
      else if (t.hasAttribute("data-agent")) { one[t.getAttribute("data-agent")] = t.value; choose(t.value, { agents: one }); }
      else if (t.hasAttribute("data-limit")) save({ limit: Number(t.value) || 0 });
    });
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target, input = f.querySelector("input");
      if (f.hasAttribute("data-url")) save({ url: input.value.trim() });
      else if (input.value.trim()) save({ key: { provider: f.getAttribute("data-key"), value: input.value.trim() } }, "Key saved, encrypted on this PC.");
    });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-again")) { Speed220.busy(b, true); load(true); }
      else if (b.hasAttribute("data-unkey")) save({ key: { provider: b.getAttribute("data-unkey"), value: "" } }, "Key removed.");
      else if (b.hasAttribute("data-try")) {
        var out = host.querySelector("[data-tried]");
        Speed220.busy(b, true);
        out.innerHTML = "<span>The first answer can take a minute, while the model loads.</span>";
        API.post("/agents/models/try", { model: data["default"] }).then(function (r) {
          out.innerHTML = "<span>" + (r.understood ? "It works and it understands the agents." : "It answers, but not in the way the agents ask: a larger model does better.") + "</span> " + raw(r.seconds + " s");
        }, function (x) { out.innerHTML = '<span class="text-error">' + esc(x.message) + "</span>"; }).then(function () { Speed220.busy(b, false); });
      }
    });
    return { load: load };
  }

  window.Team228 = { chat: chat, notes: notes, models: modelsTab, TEAM: TEAM, ASK: ASK };
})();
