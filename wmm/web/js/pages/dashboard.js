/* Dashboard: overall health, quick actions, Boost, the nine areas, live system, key figures and insights. */
(function () {
  "use strict";
  window.Pages = window.Pages || {};
  var esc = UI.esc;
  var REFRESH_MS = 60000;
  var QUICK = [
    ["playbook:quick", "Quick tune-up", "bolt", "cleanup", true],
    ["performance.free_memory", "Free standby memory", "memory", "performance"],
    ["network.flush_dns", "Flush DNS cache", "network", "network"],
    ["security.update_signatures", "Update signatures", "security", "security"],
    ["performance.restart_explorer", "Restart Explorer", "explorer", "services"],
    ["security.restore_point", "Create restore point", "shield", "integrity"]
  ];

  function volumeC(system) {
    var vols = system.volumes || [];
    return vols.filter(function (v) { return v.letter === "C"; })[0] || vols[0] || {};
  }
  function verdict(score) {
    if (score == null) return ["Not assessed yet", "Run a full scan to assess this PC."];
    if (score >= 85) return ["This PC is in good shape", "Only minor improvements are suggested."];
    if (score >= 65) return ["This PC needs attention", "Some areas have issues worth fixing during this visit."];
    return ["This PC needs maintenance", "Several areas have significant problems."];
  }
  /* Dashboard sections the technician can hide in Settings. */
  var SECTIONS = [["next", "To do now"], ["boost", "Boost"], ["categories", "All categories and their pages"], ["visit", "Today, visit checklist and notes"], ["favorites", "Favorite actions"],
    ["tiles", "Health by area"], ["live", "Live system"],
    ["figures", "Key figures"], ["insights", "Insights"], ["operations", "System & operations"]];
  var VISIT = [["scan", "Run a full scan"], ["review", "Review high-impact improvements"], ["restore", "Create a restore point"], ["tuneup", "Run the quick tune-up"],
    ["updates", "Check pending updates and drivers"], ["report", "Export the report for the customer"]];
  /* Boost: ten checks on what slows this PC down. The analysis takes seconds, so the page is drawn first and this card
     fills itself; the last answer and the boxes the user unticked survive the automatic refresh of the page. */
  var boostLast = null, boostOff = {}, boostOpen = false;
  function boostResult(b) {
    var before = Components.store("boostBefore"), m = b.metrics;
    if (!before || !b.analysed || new Date(b.analysed).getTime() <= before.at) return "";
    var rows = [["Processes", "processes", ""], ["Free memory", "memory_free_gb", " GB"], ["Free disk", "disk_free_gb", " GB"], ["Startup programs", "startup", ""]].filter(function (r) {
      return before.metrics[r[1]] != null && m[r[1]] != null;
    });
    return '<div class="boost-result"><strong>Before and after the last Boost</strong>' + rows.map(function (r) {
      return "<span><span>" + esc(r[0]) + "</span> " + esc(before.metrics[r[1]] + r[2] + " → " + m[r[1]] + r[2]) + "</span>";
    }).join("") + "</div>";
  }
  function boostBody(b) {
    if (!b) return '<p class="muted" role="status">Analysing this PC: programs, services, start-up, disk and settings…</p>';
    var todo = b.items.filter(function (x) { return x.status === "improve"; }).length;
    var mark = { ok: "check", unknown: "info", improve: "alert" };
    return '<div class="boost-head"><p><span>' + esc(b.items.length + " checks on what slows a PC down: ") + "</span><strong>" + esc(todo ? todo + " can be improved." : "this PC is already in order.") + "</strong></p>" +
      UI.button("Analyse again", "data-boost-again", "btn-ghost", "refresh") + (b.items.some(function (x) { return x.actions.length; }) ? UI.button("Boost now", "data-boost-run", "btn-primary btn-lg", "bolt") : "") + "</div>" +
      '<ul class="boost-list">' + b.items.map(function (x) {
        var can = x.actions.length > 0, on = can && (x.id in boostOff ? !boostOff[x.id] : x.selected);
        return '<li class="boost-' + x.status + '"><span class="boost-mark">' + (can ? '<input type="checkbox" data-boost="' + esc(x.id) + '"' + (on ? " checked" : "") + ' aria-label="' + esc(x.title) + '">' : UI.icon(mark[x.status])) +
          '</span><div title="' + esc(x.why) + '"><strong>' + esc(x.title) + '</strong> <span class="badge">' + esc(x.aspect) + "</span><p>" + esc(x.detail) + "</p>" +
          (x.to_confirm ? '<p><a href="#/' + esc(x.page) + (x.page === "processes" ? "?tab=analysis" : "") + '">' + esc(x.to_confirm + " to confirm one by one") + "</a></p>" : x.status === "improve" && !can && x.page ? '<p><a href="#/' + esc(x.page) + '">Open the page</a></p>' : "") + "</div></li>";
      }).join("") + "</ul>" + boostResult(b);
  }
  /* 2.19: near the top of the page only the answer and the button; the ten checks open on request. */
  function boostCompact(b) {
    if (!b) return '<p class="muted" role="status">Analysing this PC: programs, services, start-up, disk and settings…</p>';
    var todo = b.items.filter(function (x) { return x.status === "improve"; }).length;
    return '<div class="boost-compact"><p><strong>' + esc(todo ? todo + " can be improved." : "this PC is already in order.") + "</strong> <span>" + esc(b.items.length + " checks on what slows a PC down: ").replace(/: $/, "") + "</span></p>" +
      (b.items.some(function (x) { return x.actions.length; }) ? UI.button("Boost now", "data-boost-run", "btn-primary btn-lg", "bolt") : "") + "</div>" +
      (todo ? '<label class="boost-measure"><input type="checkbox" data-boost-measure' + (Components.store("boostMeasure") ? " checked" : "") + "><span>Measure the speed before and after (10 seconds each)</span></label>" : "") +
      '<details class="boost-more"' + (boostOpen ? " open" : "") + "><summary>" + (b.items.length === 10 ? "The ten checks" : "The checks") + "</summary>" + boostBody(b) + "</details>";
  }
  function startBoost(el, App) {
    var box = el.querySelector("#boost");
    if (!box) return;
    function draw() {
      if (boostLast && !boostLast.items.length) box.closest(".boost-card").remove();  // no check is of an area this role sees
      else box.innerHTML = boostCompact(boostLast);
    }
    box.addEventListener("toggle", function (e) { if (e.target.classList.contains("boost-more")) boostOpen = e.target.open; }, true);
    function load(fresh) {
      return API.get("/boost" + (fresh ? "?fresh=1" : "")).then(function (b) { boostLast = b; draw(); },
        function (e) { if (!boostLast) box.innerHTML = '<p class="empty">' + esc(e.message) + "</p>"; else UI.toast(e.message, "error"); });
    }
    box.addEventListener("change", function (e) {
      var id = e.target.getAttribute("data-boost");
      if (id) boostOff[id] = !e.target.checked;
    });
    box.addEventListener("click", function (e) {
      var again = e.target.closest("[data-boost-again]");
      if (again) { again.disabled = true; again.classList.add("busy"); load(true); return; }
      if (!e.target.closest("[data-boost-run]")) return;
      var ids = [];
      box.querySelectorAll("[data-boost]:checked").forEach(function (c) {
        var item = boostLast.items.filter(function (x) { return x.id === c.getAttribute("data-boost"); })[0];
        ids = ids.concat(item.actions);
      });
      if (!ids.length) { UI.toast("Tick at least one improvement.", "info"); return; }
      var before = { at: Date.now(), metrics: boostLast.metrics };
      var measure = box.querySelector("[data-boost-measure]"), button = e.target.closest("[data-boost-run]");
      Components.store("boostMeasure", !!(measure && measure.checked));
      button.disabled = true;
      (measure && measure.checked ? Speed220.beforeBoost() : Promise.resolve()).then(function () {
        button.disabled = false;
        App.runActions(ids).then(function (run) { if (run) Components.store("boostBefore", before); else Components.store("speedAfterBoost", null); });
      });
    });
    draw();
    load(false);
  }
  function hiddenSections() { return Components.store("dashHidden") || []; }
  function today() { var d = new Date(); return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
  /* The checklist belongs to one visit: it starts empty again the next day. */
  function visitState() {
    var v = Components.store("visit");
    return v && v.date === today() ? v : { date: today(), done: {} };
  }

  function section(iconName, text, extra) {
    return '<div class="section-title">' + UI.icon(iconName) + esc(text) + (extra ? '<span class="extra">' + extra + "</span>" : "") + "</div>";
  }

  window.Pages.dashboard = {
    title: "Dashboard",
    sections: SECTIONS,
    render: function (el, App) {
      return Promise.all([API.get("/dashboard"), API.get("/activity"), API.get("/settings")]).then(function (r) {
        var d = r[0], act = r[1], settings = r[2];
        var s = d.system || {}, os = s.os || {}, mem = s.memory || {}, st = s.stability || {}, h = d.highlights || {};
        var c = volumeC(s), cFree = c.total_gb ? Math.round(100 * c.free_gb / c.total_gb) : null;
        var memFree = mem.total_gb ? Math.round(100 * mem.free_gb / mem.total_gb) : null;
        var seen9 = UI.areasOf(d.scanned), sees = function (a) { return seen9.indexOf(a) >= 0; };  // 2.28.1: the areas of this role
        var scanned = seen9.filter(function (a) { return d.scores[a] != null; });
        App.setSubtitle(os.name ? os.name + " · build " + os.build : "");
        var catScores = {};
        seen9.forEach(function (a) { catScores[a] = d.scores[a]; });

        if (!scanned.length && seen9.length) {
          el.innerHTML = UI.areasNote(d.partial) + '<section class="card"><div class="empty-state">' + UI.icon("dashboard") +
            "<h2>Welcome to Windows Maintenance Manager</h2><p>Run the first full scan to assess performance, storage, security, updates, network and more. " +
            "It takes one to three minutes and changes nothing on this PC.</p>" +
            '<button class="btn btn-primary btn-lg" id="first-scan" type="button">' + UI.icon("refresh") + "Run the first full scan</button>" +
            '<p style="margin-top:14px"><button class="btn btn-ghost" type="button" data-guide-open="dashboard">' + UI.icon("support") + "How the console works</button></p></div></section>" +
            '<div class="section-title">' + UI.icon("dashboard") + 'All categories<span class="extra">Every page is already available</span></div>' + Hubs.overview(catScores);
          el.querySelector("#first-scan").addEventListener("click", App.scanAll);
          return;
        }

        var v = verdict(d.scores.overall), byImpact = d.issues_by_impact || {};
        var auto = Components.store("dashAuto") !== false;
        var every = Components.store("dashInterval") || REFRESH_MS / 1000;
        var weakest = scanned.slice().sort(function (a, b) { return d.scores[a] - d.scores[b]; })[0];
        if (weakest && d.scores[weakest] >= 90) weakest = null;  // nothing worth pointing at
        // Settings › Notifications: scheduled runs that happened while nobody was looking.
        var seen = Components.store("lastVisit");
        if (seen && seen.at && Components.store("scheduleNotice") !== false && Date.now() - seen.at > 3600e3) {
          var sched = (d.activity || []).filter(function (x) { return x.origin === "schedule" && new Date(x.started).getTime() > seen.at; });
          var failed = sched.filter(function (x) { return x.status === "error"; }).length;
          if (sched.length) UI.toast(sched.length + " scheduled run" + (sched.length > 1 ? "s" : "") + " since your last visit" + (failed ? ", " + failed + " failed. See History." : ", all fine."), failed ? "warning" : "info");
        }
        // Since the last visit: the overall score then and how long ago (kept in this browser).
        var visitBefore = Components.store("lastVisit");
        var sinceVisit = visitBefore && visitBefore.at && d.scores.overall != null && Date.now() - visitBefore.at > 3600e3
          ? '<span class="since-visit">Since your last visit ' + esc(UI.relative(new Date(visitBefore.at).toISOString())) + ": " +
            (d.scores.overall > visitBefore.score ? '<span class="delta-up">▲ +' + (d.scores.overall - visitBefore.score) + "</span>"
              : d.scores.overall < visitBefore.score ? '<span class="delta-down">▼ ' + (d.scores.overall - visitBefore.score) + "</span>" : '<span class="delta-flat">no change</span>') + "</span> · " : "";
        if (d.scores.overall != null && (!visitBefore || Date.now() - visitBefore.at > 3600e3)) Components.store("lastVisit", { at: Date.now(), score: d.scores.overall });
        var toolbar = '<div class="dash-toolbar"><span>' + sinceVisit + "Updated " + esc(new Date().toLocaleTimeString(I18N.locale())) +
          (scanned.length ? " · oldest area scan " + esc(UI.relative(scanned.map(function (a) { return d.scanned[a]; }).sort()[0])) : "") + "</span>" +
          (weakest ? '<a class="btn btn-sm" href="#/' + weakest + '" title="The area with the lowest score">' + UI.icon(weakest) + "Weakest: " + esc(UI.AREA_LABEL[weakest]) + " " + d.scores[weakest] + "</a>" : "") +
          '<button type="button" class="btn btn-sm" id="dash-copy" title="Overall health, every area and the top improvements as text">' +
          UI.icon("copy") + 'Copy status</button><label><span class="switch"><input type="checkbox" id="dash-auto"' + (auto ? " checked" : "") +
          '><span></span></span>Auto-refresh every ' + (every < 60 ? every + " s" : every / 60 === 1 ? "minute" : every / 60 + " min") + "</label></div>";
        var pins = (Components.store("pinnedPages") || []).filter(function (p) { return window.Pages[p]; });
        var pinnedRow = pins.length ? '<div class="pinned-pages" aria-label="Pinned pages">' + pins.map(function (p) {
          return '<a href="#/' + esc(p) + '">' + UI.icon(p) + esc(App.pageTitle(p)) + "</a>";
        }).join("") + "</div>" : "";

        var quick = '<div class="quick-grid">' + QUICK.map(function (q) {
          return '<button type="button" class="quick' + (q[4] ? " quick-primary" : "") + '" data-quick="' + q[0] + '" data-area="' + q[3] + '"><span class="tile-icon">' + UI.icon(q[2]) +
            "</span><span>" + esc(q[1]) + "</span></button>";
        }).join("") + "</div>";
        var hero = '<section class="card hero" data-card="dashboard|Overall health"><div>' + Charts.gauge(d.scores.overall, { label: "Overall health" }) + '</div><div><div class="hero-title">' + esc(v[0]) +
          '</div><div class="hero-text">' + esc(v[1]) + " " + scanned.length + " of " + seen9.length + " areas assessed.</div>" +
          '<div class="hero-chips"><span class="pill pill-' + (byImpact.high ? "warning" : "ok") + '">' + (byImpact.high || 0) + " high impact</span>" +
          '<span class="pill pill-info">' + (byImpact.medium || 0) + " medium</span><span class=\"pill pill-info\">" + (byImpact.low || 0) + " low</span></div>" +
          '<div class="hero-meta"><div><b>' + d.open_issues + "</b>open improvements</div><div><b>" + (d.activity || []).length + "</b>actions recorded</div><div><b>" +
          act.schedules.length + "</b>upcoming schedules</div></div></div>" +
          '<div class="hero-actions"><div class="kpi-title" style="margin-bottom:4px">Quick actions</div>' + quick + "</div></section>";

        var tiles = '<div class="tiles">' + seen9.map(function (a) {
          var score = d.scores[a], tone = score == null ? "none" : UI.tone(score);
          var trend = (d.trends[a] || []).map(function (p) { return p.score; });
          var issues = d.recommendations.filter(function (x) { return x.area === a; });
          var color = score == null ? "var(--border-strong)" : Charts.scoreTone(score);
          return '<a class="tile" href="#/' + a + '" data-area="' + a + '"><div class="tile-head"><span class="tile-icon">' + UI.icon(a) + '</span><span class="tile-name-wrap"><span class="tile-name">' +
            esc(UI.AREA_LABEL[a]) + '</span><span class="tile-sub">' + (d.scanned[a] ? "Scanned " + esc(UI.relative(d.scanned[a])) : "Not scanned yet") + "</span></span>" +
            '<span class="tile-score ' + tone + '"' + (issues.length ? ' data-rec-area="' + a + '" title="Open the ' + issues.length + ' improvement(s) of this area"' : "") + ">" +
            (score == null ? "—" : Components.num(score)) +
            (trend.length > 1 && trend[trend.length - 1] !== trend[trend.length - 2]
              ? '<span class="delta ' + (trend[trend.length - 1] > trend[trend.length - 2] ? "up" : "down") + '" title="Change since the previous scan">' +
                (trend[trend.length - 1] > trend[trend.length - 2] ? "▲" : "▼") + Math.abs(trend[trend.length - 1] - trend[trend.length - 2]) + "</span>" : "") + "</span></div>" +
            '<div class="tile-bar"><div style="width:' + (score || 0) + "%;background:" + color + '"></div></div>' +
            '<div class="tile-foot"><span class="tile-issue">' + (issues.length ? esc(issues[0].title) : score == null ? "Scan to assess" : "No open issues") + "</span>" +
            Charts.sparkline(trend, { color: color }) + "</div></a>";
        }).join("") + "</div>";

        var live = '<div class="mini-live">' + [["cpu", "Processor", "cpu", "#2563EB"], ["mem", "Memory", "memory", "#7C3AED"], ["disk", "Disk", "storage", "#D97706"], ["net", "Network", "network", "#0E9F6E"]].map(function (k) {
          return '<section class="card live-card" data-card="dashboard|' + esc(k[1]) + '"><div class="live-head"><span class="kpi-title">' + UI.icon(k[2]) + esc(k[1]) + '</span><span class="badge badge-status-info">Live</span></div>' +
            '<div class="live-value" id="dl-' + k[0] + '">–</div><div class="live-sub" id="dl-' + k[0] + '-sub">Waiting for data…</div><div class="live-chart" id="dl-' + k[0] + '-chart"></div></section>';
        }).join("") + "</div>";

        var kpis = '<div class="grid grid-6">' +
          (d.partial && !s.volumes ? "" : UI.kpi("Free on C:", c.free_gb != null ? Components.num(c.free_gb) + " <small>GB</small>" : "—", cFree != null ? cFree + "% of " + esc(c.total_gb) + " GB" : "", UI.toneOf(cFree, 25, 15))) +
          UI.kpi("Free memory", mem.free_gb != null ? Components.num(mem.free_gb) + " <small>GB</small>" : "—", memFree != null ? memFree + "% of " + esc(mem.total_gb) + " GB" : "", UI.toneOf(memFree, 20, 10)) +
          UI.kpi("Uptime", os.uptime_hours != null ? (os.uptime_hours >= 48 ? Components.num(Math.round(os.uptime_hours / 24)) + " <small>days</small>" : Components.num(os.uptime_hours) + " <small>h</small>") : "—",
            s.reboot_pending ? "Restart pending" : "No restart pending", s.reboot_pending || os.uptime_hours >= 168 ? "warning" : "info") +
          (!sees("cleanup") ? "" : UI.kpi("Recoverable", h.recoverable_bytes != null ? esc(UI.formatBytes(h.recoverable_bytes)) : "—", "Temporary files and caches", "info")) +
          (!sees("updates") ? "" : UI.kpi("Pending updates", h.pending_updates != null ? Components.num(h.pending_updates) : "—", h.pending_updates == null ? "Scan Updates & Drivers" : "Windows Update", h.pending_updates ? "warning" : h.pending_updates == null ? "" : "ok")) +
          (!sees("startup") ? "" : UI.kpi("Startup programs", h.startup_enabled != null ? Components.num(h.startup_enabled) : (os.startup_items != null ? Components.num(os.startup_items) : "—"),
            h.security_issues == null ? "" : h.security_issues + " security finding(s)", h.startup_enabled > 12 ? "warning" : "info")) + "</div>";

        var keyAreas = ["performance", "storage", "security", "updates"].filter(function (a) { return (d.trends[a] || []).length; });
        if (!keyAreas.length) keyAreas = scanned.slice(0, 4);
        var trendSeries = keyAreas.map(function (a) {
          return { name: UI.AREA_LABEL[a], color: Charts.PALETTE[UI.AREAS.indexOf(a) % Charts.PALETTE.length], points: (d.trends[a] || []).map(function (p) { return { x: p.created, y: p.score }; }) };
        });
        var trend = Charts.line(trendSeries, { min: 0, max: 100, height: 230 }) + '<div class="series-key">' + trendSeries.map(function (t) {
          return '<span><span class="swatch" style="background:' + t.color + '"></span>' + esc(t.name) + "</span>";
        }).join("") + "</div>";
        var counts = {};
        (d.activity || []).forEach(function (x) { var k = String(x.started).slice(0, 10); counts[k] = (counts[k] || 0) + 1; });
        var heat = Charts.heatmap(counts, { weeks: 22 }) + '<p class="muted small" style="margin:10px 0 0">' + (d.activity || []).length + " actions recorded on this device.</p>";

        var areaScores = Charts.hbars(scanned.map(function (a) { return { label: UI.AREA_LABEL[a], value: d.scores[a], color: Charts.scoreTone(d.scores[a]) }; })
          .sort(function (x, y) { return x.value - y.value; }), { format: function (x) { return x + " / 100"; } });

        var sec = s.security || {};
        // A part of the state that is missing is unknown to this role: its rows are left out, they would read "On" or "0".
        var health = UI.checklist((s.security ? [
          ["Real-time protection", sec.defender === true ? "ok" : sec.defender === false ? "error" : "skipped", sec.defender === true ? "On" : sec.defender === false ? "Off" : "Unknown"],
          ["Firewall", sec.firewall_off ? "error" : "ok", sec.firewall_off ? "Off on a profile" : "On"]] : []).concat(s.stability ? [
          ["Unexpected shutdowns (30 days)", st.unexpected_shutdowns ? "warning" : "ok", String(st.unexpected_shutdowns || 0)],
          ["Hardware errors (WHEA)", st.whea ? "error" : "ok", String(st.whea || 0)]] : [], [
          ["Pending restart", s.reboot_pending ? "warning" : "ok", s.reboot_pending ? "Yes" : "No"]
        ]));
        var storageSeries = c.total_gb ? [{ label: "Used", value: Math.round((c.total_gb - c.free_gb) * 10) / 10, color: "#2563EB" }, { label: "Free", value: c.free_gb, color: "#9CC5EA" }] : [];
        var gb = function (x) { return x + " GB"; };
        var storage = storageSeries.length ? '<div class="chart-row">' + Charts.donut(storageSeries, { center: (100 - cFree) + "%", sub: "used on C:", format: gb }) +
          Charts.legend(storageSeries, { format: gb }) + "</div>" : Charts.empty("No volume data");
        var network = (h.network || []).length ? Charts.hbars(h.network.map(function (t) {
          return { label: t.name + (t.lost ? " (" + t.lost + " lost)" : ""), value: t.avg, color: t.lost ? "#C42B1C" : "#0E9F6E" };
        }), { format: function (x) { return x + " ms"; } }) : '<p class="empty">Scan the Network area to measure latency.</p>';
        var info = UI.definition([
          ["Operating system", esc(os.name) + (os.build ? " (" + esc(os.build) + ")" : "")], ["Processor", esc(os.cpu)],
          ["Motherboard", esc(os.board)], ["Firmware", esc(os.bios) + (os.bios_date ? " · " + esc(os.bios_date) : "")],
          ["Graphics", esc((s.gpu || {}).name)], ["Memory", mem.total_gb != null ? esc(mem.total_gb) + " GB" : null]
        ]);
        var upcoming = act.schedules.length ? '<ul class="check-list">' + act.schedules.slice(0, 4).map(function (x) {
          return '<li><span class="status-icon skipped">' + UI.icon("clock") + '</span><span class="grow"><span class="cell-title">' + esc(x.title) + '</span><br><span class="cell-sub">' +
            esc(UI.formatDate(x.next_run)) + "</span></span></li>";
        }).join("") + "</ul>" : '<p class="empty">No upcoming schedule.</p>';
        var title = function (id) { var a = App.action(id); return a ? a.title : id; };

        var favs = (Components.store("favorites") || []).map(function (id) { return App.action(id); }).filter(Boolean);
        var pinned = favs.length ? section("actions", "Favorite actions", '<a href="#/toolbox">Manage in the Toolbox</a>') + '<div class="quick-grid" style="grid-template-columns:repeat(auto-fill,minmax(230px,1fr));margin-bottom:var(--gap)">' +
          favs.map(function (a) {
            return '<button type="button" class="quick" data-run="' + esc(a.id) + '" data-area="' + a.area + '"><span class="tile-icon">' + UI.icon(a.area) + "</span><span>" + esc(a.title) + "</span></button>";
          }).join("") + "</div>" : "";
        // Today on this PC: what ran since midnight, what failed and how much space was freed.
        var day = today(), ranToday = (d.activity || []).filter(function (x) { return String(x.started).slice(0, 10) === day; });
        var failedToday = ranToday.filter(function (x) { return x.status === "error"; }).length;
        var freedToday = ranToday.reduce(function (s, x) { return s + (x.bytes_freed || 0); }, 0);
        var todayCard = UI.definition([
          ["Actions run", String(ranToday.length)], ["Failed", failedToday ? '<span class="badge badge-status-error">' + failedToday + "</span>" : "0"],
          ["Space freed", freedToday ? esc(UI.formatBytes(freedToday)) : "—"], ["Areas scanned today", String(scanned.filter(function (a) { return String(d.scanned[a]).slice(0, 10) === day; }).length) + " of " + seen9.length],
          ["Open improvements", String(d.open_issues)]]);
        var visit = visitState(), doneCount = VISIT.filter(function (v) { return visit.done[v[0]]; }).length;
        var checklist = '<div class="visit-progress"><div class="progress"><div style="width:' + Math.round(100 * doneCount / VISIT.length) + '%"></div></div><span class="muted small">' +
          doneCount + " of " + VISIT.length + '</span></div><ul class="visit-list">' + VISIT.map(function (v) {
            return '<li><label class="check"><input type="checkbox" data-visit="' + v[0] + '"' + (visit.done[v[0]] ? " checked" : "") + "> " + esc(v[1]) + "</label></li>";
          }).join("") + "</ul>";
        var notes = '<textarea id="tech-notes" aria-label="Notes for this PC" rows="7" maxlength="4000" placeholder="Notes for this PC: what the customer reported, what you changed, what to check next time…">' +
          esc(settings.notes || "") + '</textarea><div class="notes-foot"><span class="muted small" id="notes-state">Saved on this device</span>' +
          '<button class="btn btn-sm btn-primary" type="button" id="notes-save">' + UI.icon("check") + "Save notes</button></div>";
        var hidden = hiddenSections(), show = function (key, html) { return hidden.indexOf(key) >= 0 ? "" : html; };
        var now = show("next", '<div id="next-step">' + Clarity.nextCard(d.next, d.partial) + "</div>") +
          show("boost", '<section class="card boost-card" data-card="dashboard|Boost"><header class="card-head"><h2>' + UI.icon("bolt") + 'Boost</h2><a class="btn btn-sm btn-ghost" href="#/performance">Open Performance</a></header><div class="card-body" id="boost"></div></section>');
        el.innerHTML = UI.areasNote(d.partial) + toolbar + pinnedRow + (now ? '<div class="now-row">' + now + "</div>" : "") + "<div data-plus-host></div>" + (seen9.length ? hero : "") +
          show("categories", section("dashboard", "All categories", 'Click a category for its page, or go straight to a page · <a href="#" data-guide-open="dashboard">How to use the console</a>') +
            Hubs.overview(catScores)) +
          show("visit", section("check", "This visit", '<a href="#/settings">Customize the dashboard</a>') + '<div class="grid grid-3">' + UI.card("Today on this PC", todayCard) +
            UI.card("Visit checklist", checklist, '<button class="btn btn-sm btn-ghost" type="button" id="visit-copy" title="The checklist with what is done, as text">' + UI.icon("copy") + "</button>" +
              '<button class="btn btn-sm btn-ghost" type="button" id="visit-reset">Reset</button>') +
            UI.card("Technician notes", notes, '<button class="btn btn-sm btn-ghost" type="button" id="notes-stamp" title="Insert the date and time at the cursor">' + UI.icon("clock") + "Time stamp</button>") + "</div>") +
          show("favorites", pinned) +
          show("tiles", !seen9.length ? "" : section("dashboard", "Health by area", scanned.length + " of " + seen9.length + ' assessed · <a href="#" id="score-help">How scores work</a>') + tiles) +
          show("live", section("performance", "Live system", '<a href="#/performance">Open Performance</a>') + live) +
          show("figures", section("gauge", "Key figures") + kpis) +
          show("insights", section("sparkle", "Insights") +
            '<div class="grid grid-2-1">' + UI.card("Top recommended improvements", UI.recommendations(d.recommendations.slice(0, 6), { showArea: true }),
              '<a class="btn btn-sm" href="#/recommendations">View all ' + d.open_issues + "</a>") + UI.card("Scores by area", areaScores) + "</div>" +
            '<div class="grid grid-2-1">' + UI.card("Score trend · key areas", trend) + UI.card("Activity · last 22 weeks", heat) + "</div>") +
          show("operations", section("cpu", "System & operations") +
            '<div class="grid grid-3">' + UI.card("Security & stability", health) + (s.volumes ? UI.card("Storage", storage) : "") + (sees("network") ? UI.card("Network latency", network) : "") + "</div>" +
            '<div class="grid grid-3">' + UI.card("System", info, '<button class="btn btn-sm" type="button" id="copy-info">' + UI.icon("download") + "Copy</button>") + UI.card("Up next", upcoming, '<a class="btn btn-sm" href="#/activity">Activity</a>') +
            UI.card("Recent activity", UI.runsTable(d.runs.slice(0, 6), title), '<a class="btn btn-sm" href="#/history">History</a>', "card-flush") + "</div>");

        // Tabs: the health at a glance first, then the visit, live data, insights and the system details.
        var sectionIs = function (text) { return function (n) { return n.classList.contains("section-title") && n.textContent.indexOf(text) === 0; }; };
        if (Components.store("pageTabs") !== false) {
          UI.pageTabs(el, "dashboard", [
            { id: "overview", label: "Overview", icon: "dashboard", match: function (n) { return sectionIs("All categories")(n) || sectionIs("Favorite actions")(n) || sectionIs("Health by area")(n); } },
            { id: "visit", label: "This visit", icon: "check", match: sectionIs("This visit") },
            { id: "live", label: "Live", icon: "performance", match: function (n) { return sectionIs("Live system")(n) || sectionIs("Key figures")(n); } },
            { id: "insights", label: "Insights", icon: "sparkle", match: sectionIs("Insights") },
            { id: "system", label: "System", icon: "cpu", match: sectionIs("System & operations") }
          ]);
        }
        // The overall score went up since the last visit: celebrate it on the gauge.
        var previous = Components.store("lastOverall"), overall = d.scores.overall;
        if (overall != null) {
          Components.store("lastOverall", overall);
          if (previous != null && overall > previous) {
            setTimeout(function () {
              var gauge = el.querySelector(".hero .chart");
              FX.floatText(gauge, "+" + (overall - previous));
              FX.burst(gauge);
            }, 700);
          }
        }
        el.querySelectorAll("[data-quick]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var id = btn.getAttribute("data-quick");
            if (id.indexOf("playbook:") === 0) {
              API.get("/playbooks").then(function (p) {
                var book = p.playbooks.filter(function (b) { return b.id === id.slice(9); })[0];
                if (book) App.runActions(book.actions);
              });
            } else {
              App.runActions([id]);
            }
          });
        });
        el.querySelectorAll("[data-rec-area]").forEach(function (s) {
          s.addEventListener("click", function (e) {
            e.preventDefault();
            location.hash = "#/recommendations?area=" + s.getAttribute("data-rec-area");
          });
        });
        el.querySelectorAll("[data-visit]").forEach(function (box) {
          box.addEventListener("change", function () {
            var v = visitState();
            v.done[box.getAttribute("data-visit")] = box.checked;
            Components.store("visit", v);
            var n = VISIT.filter(function (x) { return v.done[x[0]]; }).length;
            el.querySelector(".visit-progress .progress > div").style.width = Math.round(100 * n / VISIT.length) + "%";
            el.querySelector(".visit-progress .muted").textContent = n + " of " + VISIT.length;
            if (box.checked) FX.burst(box);
            if (n === VISIT.length) { UI.toast("Visit checklist completed.", "ok"); FX.confetti(); }
          });
        });
        var visitCopy = el.querySelector("#visit-copy");
        if (visitCopy) visitCopy.addEventListener("click", function () {
          var v = visitState();
          App.copyText(["Visit " + UI.formatDate(new Date().toISOString(), false) + (App.state.info ? " · " + App.state.info.hostname : "")].concat(VISIT.map(function (x) {
            return (v.done[x[0]] ? "[x] " : "[ ] ") + x[1];
          })).join("\n"), "Checklist");
        });
        var stamp = el.querySelector("#notes-stamp");
        if (stamp) stamp.addEventListener("click", function () {
          var box = el.querySelector("#tech-notes"), text = UI.formatDate(new Date().toISOString()) + " – ";
          var at = box.selectionStart != null ? box.selectionStart : box.value.length;
          var before = box.value.slice(0, at), lead = before && !/\n$/.test(before) ? "\n" : "";
          box.value = before + lead + text + box.value.slice(at);
          box.focus();
          box.selectionStart = box.selectionEnd = at + lead.length + text.length;
          box.dispatchEvent(new Event("input"));
        });
        var reset = el.querySelector("#visit-reset");
        if (reset) reset.addEventListener("click", function () { Components.store("visit", null); App.render(); });
        var notesBox = el.querySelector("#tech-notes");
        if (notesBox) {
          notesBox.addEventListener("input", function () { el.querySelector("#notes-state").textContent = "Unsaved changes"; });
          el.querySelector("#notes-save").addEventListener("click", function () {
            API.put("/settings", { notes: notesBox.value }).then(function () {
              el.querySelector("#notes-state").textContent = "Saved " + new Date().toLocaleTimeString(I18N.locale());
              UI.toast("Notes saved.", "ok");
            }, function (err) { UI.toast(err.message, "error"); });
          });
        }
        var copyInfo = el.querySelector("#copy-info");
        if (copyInfo) copyInfo.addEventListener("click", function () {
          var text = [App.state.info.hostname + " · " + App.state.info.machine_id, (os.name || "") + " build " + (os.build || ""), "CPU: " + (os.cpu || ""),
            "Board: " + (os.board || "") + " · BIOS " + (os.bios || "") + " " + (os.bios_date || ""), "GPU: " + ((s.gpu || {}).name || ""), "RAM: " + (mem.total_gb || "") + " GB",
            "Overall health: " + d.scores.overall + "/100"].join("\n");
          (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () { UI.toast("System information copied.", "ok"); },
            function () { UI.toast("The clipboard is not available in this browser.", "warning"); });
        });
        var scoreHelp = el.querySelector("#score-help");
        if (scoreHelp) scoreHelp.addEventListener("click", function (e) {
          e.preventDefault();
          UI.modal("How scores work", '<p class="modal-text">Every area starts at 100 and loses points for each problem found; the reason of every deduction is listed in its improvements.</p>' +
            UI.checklist([["80 – 100", "ok", "Healthy"], ["60 – 79", "warning", "Needs attention"], ["0 – 59", "error", "Needs maintenance"]]) +
            '<p class="muted small" style="margin-top:12px">The overall score is a weighted average of the scanned areas: Security and System Integrity weigh most. ' +
            "A scan that could not read its data is marked incomplete and capped at 50. Arrows on the tiles show the change since the previous scan.</p>", [{ label: "Close", cls: "btn-primary" }]);
        });
        el.querySelector("#dash-auto").addEventListener("change", function (e) { Components.store("dashAuto", e.target.checked); });
        el.querySelector("#dash-copy").addEventListener("click", function () {
          var lines = [(App.state.info ? App.state.info.hostname + " · " : "") + (d.scores.overall == null ? "" : "overall health " + d.scores.overall + "/100 · ") + UI.formatDate(new Date().toISOString()), ""];
          seen9.forEach(function (a) { if (d.scores[a] != null) lines.push(UI.AREA_LABEL[a] + ": " + d.scores[a] + "/100"); });
          if (d.recommendations.length) {
            lines.push("", "Top improvements (" + d.open_issues + " open):");
            d.recommendations.slice(0, 8).forEach(function (x) { lines.push("- [" + String(x.impact).toUpperCase() + "] " + x.title + " (" + (UI.AREA_LABEL[x.area] || x.area) + ")"); });
          }
          App.copyText(lines.join("\n"), "Status");
        });
        Clarity.bindNext(el.querySelector("#next-step"), d.next || [], App, d.partial);
        startBoost(el, App);
        if (hidden.indexOf("live") < 0) startLive(el, App);
        // App.render stops this page's timers and live loop before drawing it again.
        var timer = setTimeout(function () {
          if (App.isCurrent("dashboard") && Components.store("dashAuto") !== false) App.render();
        }, (Components.store("dashInterval") || REFRESH_MS / 1000) * 1000);
        App.onLeave(function () { clearTimeout(timer); });
      });
    }
  };

  function startLive(el, App) {
    var samples = [], since = 0, stopped = false, timer = null;
    function set(id, html) { var x = el.querySelector("#" + id); if (x) x.innerHTML = html; }
    function rate(b) { return UI.formatBytes(b) + "/s"; }
    function tick() {
      if (stopped) return;
      API.get("/live?since=" + since).then(function (r) {
        if (stopped || !r.samples.length) return;
        samples = samples.concat(r.samples).slice(-45);
        since = samples[samples.length - 1].t;
        var s = samples[samples.length - 1];
        set("dl-cpu", s.cpu.toFixed(0) + "<small>%</small>");
        set("dl-cpu-sub", "Top: " + esc(((s.processes.cpu || [])[0] || {}).name || "—"));
        set("dl-cpu-chart", Charts.live(samples.map(function (x) { return x.cpu; }), { max: 100, color: "#2563EB" }));
        set("dl-mem", s.memory_pct + "<small>%</small>");
        set("dl-mem-sub", s.memory_used_gb + " of " + s.memory_total_gb + " GB in use");
        set("dl-mem-chart", Charts.live(samples.map(function (x) { return x.memory_pct; }), { max: 100, color: "#7C3AED" }));
        set("dl-disk", (s.disk_busy == null ? "–" : s.disk_busy.toFixed(0)) + "<small>% busy</small>");
        set("dl-disk-sub", "R " + rate(s.disk_read) + " · W " + rate(s.disk_write));
        set("dl-disk-chart", Charts.live(samples.map(function (x) { return x.disk_read + x.disk_write; }), { color: "#D97706" }));
        set("dl-net", esc(rate(s.net_in + s.net_out)));
        set("dl-net-sub", "In " + rate(s.net_in) + " · Out " + rate(s.net_out));
        set("dl-net-chart", Charts.live(samples.map(function (x) { return x.net_in + x.net_out; }), { color: "#0E9F6E" }));
      }).catch(function () { /* try again next tick */ }).then(function () { if (!stopped) timer = setTimeout(tick, 2000); });
    }
    App.onLeave(function () { stopped = true; clearTimeout(timer); });
    tick();
  }
})();
