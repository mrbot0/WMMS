/* Services: start types, the analysis of the services of this PC (what can be turned off), backup and startup programs. */
(function () {
  "use strict";
  window.Pages = window.Pages || {};
  var esc = UI.esc;
  var START = { "auto": "Automatic", "delayed-auto": "Automatic (delayed)", demand: "Manual", disabled: "Disabled", boot: "Boot", system: "System" };
  var KIND_TONE = { telemetry: "warning", updater: "info", helper: "info", vendor: "info", insecure: "error", unused: "info", remote: "warning", suspicious: "error", heavy: "warning" };

  function auditRows(list) {
    return '<div class="table-wrap"><table class="table"><thead><tr><th></th><th>Service</th><th>Kind</th><th>Why, and what you lose</th><th class="num">Memory</th><th>Start type</th></tr></thead><tbody>' +
      list.map(function (f) {
        var use = f.running && !f.shared && f.memory_mb ? esc(f.memory_mb + " MB") + (f.cpu_pct >= 0.5 ? '<div class="cell-sub">' + esc("CPU " + f.cpu_pct + "%") + "</div>" : "") : f.running ? "Running" : "—";
        return "<tr>" +
          '<td><input type="checkbox" data-audit="' + esc(f.name) + '"' + (f.selected ? " checked" : "") + ' aria-label="' + esc(f.display) + '"></td>' +
          '<td><div class="cell-title" title="' + esc(f.about || "") + '">' + esc(f.display) + '</div><div class="cell-sub cell-mono">' + esc(f.name) + (f.company ? " · " + esc(f.company) : "") + "</div></td>" +
          '<td><span class="badge badge-status-' + (KIND_TONE[f.category] || "info") + '">' + esc(f.label) + "</span></td>" +
          '<td class="wrap">' + esc(f.reason) + '<div class="cell-sub">' + esc(f.consequence || "") + "</div>" +
          ((f.dependents || []).length ? '<div class="cell-sub text-warning">' + esc("Needed by: " + f.dependents.join(", ")) + "</div>" : "") +
          (f.came_back ? '<div class="cell-sub text-warning">It came back after you changed it: its program turned it on again.</div>' : "") + "</td>" +
          '<td class="num">' + use + "</td>" +
          "<td><span>" + esc(START[f.start] || f.start) + "</span> → <strong>" + esc(START[f.target] || f.target) + "</strong></td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function auditTable(audit) {
    var list = (audit && audit.findings) || [];
    var low = list.filter(function (f) { return f.impact === "low"; }), high = list.filter(function (f) { return f.impact !== "low"; });
    if (!list.length) return '<p class="empty">Nothing to turn off: every service left on is used by Windows, by your hardware or by your programs.</p>';
    return (low.length ? '<h3 class="audit-title">Can be turned off</h3><p class="muted small">Known Windows services: nothing you use changes.</p>' + auditRows(low) : "") +
      (high.length ? '<h3 class="audit-title">Only you can judge</h3><p class="muted small">Updaters, helpers and other programs\' services. Tick the ones you do not need: each one is confirmed before it changes.</p>' + auditRows(high) : "");
  }

  function auditIntro(audit) {
    var a = audit || {}, list = a.findings || [];
    var low = list.filter(function (f) { return f.impact === "low"; }).length;
    return '<p class="muted" style="margin-top:0"><span>' + esc((a.services || 0) + " services analysed, " + (a.third_party || 0) + " from other makers. ") + "</span><span>" +
      esc(low + " can be turned off without losing anything; " + (list.length - low) + " need your confirmation, one by one.") + "</span> " +
      "<span>Antivirus, drivers, backup and sync, licences, VPNs and virtual machines are never proposed.</span></p>" +
      (a.managed ? '<div class="callout callout-info">' + UI.icon("info") + "<div>This PC is managed by a company: ask IT before changing updaters and remote management.</div></div>" : "") +
      (a.admin === false && list.some(function (f) { return f.category === "updater"; }) ? '<div class="callout callout-info">' + UI.icon("info") +
        "<div>Without administrator rights Windows hides some update tasks: whether those programs can update themselves is not known.</div></div>" : "");
  }

  // The figures of the analysis: drawn again with it, so they never contradict the list below them.
  function auditKpi(findings) {
    var low = findings.filter(function (f) { return f.impact === "low"; }).length;
    return UI.kpi("To turn off", String(low), (findings.length - low) + " more need your confirmation", low ? "warning" : "ok");
  }
  function auditKinds(findings) {
    var kinds = {};
    findings.forEach(function (f) { kinds[f.label] = (kinds[f.label] || 0) + 1; });
    return findings.length ? Charts.hbars(Object.keys(kinds).map(function (k) { return { label: k, value: kinds[k] }; }), { title: "Found by the analysis" })
      : '<p class="empty">Nothing to turn off.</p>';
  }

  window.Pages.services = {
    title: "Services",
    render: function (el, App) {
      var self = this;
      return API.get("/areas/services").then(function (v) {
        var d = v.data, parts = UI.areaParts(v, "services"), t = d.totals || {};
        var audit = d.audit || { findings: [] };
        var findings = audit.findings || [];
        var findingsNow = findings;  // what the table shows: a new analysis replaces it
        App.setSubtitle("Windows services and startup programs");

        var kpis = '<div class="grid grid-4">' +
          UI.kpi("Services score", String(v.score), v.recommendations.length + " improvement(s)", UI.tone(v.score)) +
          UI.kpi("Running services", String(t.running || 0), "of " + (t.total || 0) + " installed", "info") +
          '<div id="audit-kpi" style="display:contents">' + auditKpi(findings) + "</div>" +
          UI.kpi("Startup programs", String((d.startup || []).length), (d.backup_count || 0) + " service(s) in the restore backup", (d.startup || []).length > 15 ? "warning" : "ok") +
          "</div>";

        var startSeries = [
          { label: "Automatic", value: t.auto || 0, color: "#0F6CBD" },
          { label: "Manual", value: t.manual || 0, color: "#2E9D8F" },
          { label: "Disabled", value: t.disabled || 0, color: "#8A8886" }
        ];
        var other = (t.total || 0) - startSeries.reduce(function (a, s) { return a + s.value; }, 0);
        if (other > 0) startSeries.push({ label: "Boot / system", value: other, color: "#8764B8" });
        var startTypes = '<div class="chart-row">' + Charts.donut(startSeries, { center: t.total || 0, sub: "services" }) + Charts.legend(startSeries) + "</div>";
        var stateSeries = [{ label: "Running", value: t.running || 0, color: "#107C41" }, { label: "Stopped", value: t.stopped || 0, color: "#C8CDD2" }];
        var states = '<div class="chart-row">' + Charts.donut(stateSeries, { center: t.running || 0, sub: "running" }) + Charts.legend(stateSeries) + "</div>";

        var startup = (d.startup || []).length
          ? '<div class="tag-list">' + d.startup.map(function (n) { return '<span class="badge">' + esc(n) + "</span>"; }).join("") + "</div>" +
            '<p class="muted small" style="margin-top:12px">Disable the ones you do not need in Task Manager › Startup apps.</p>'
          : '<p class="empty">No startup programs found.</p>';
        var backup = '<p class="muted" style="margin-top:0">' + (d.backup_count ? d.backup_count + " service(s) changed by this suite can be restored to their original start type." :
          "No service has been changed by this suite yet.") + ' <span class="muted small">' + (d.protected_present || 0) + " protected services (Defender, Windows Update, networking, audio…) are never modified.</span></p>" +
          (d.backup_count ? '<button class="btn" data-run="services.restore">' + UI.icon("refresh") + "Restore modified services</button>" : "");
        var tools = UI.button("Analyse again", 'data-audit-refresh', "btn-ghost", "refresh") + " " +
          UI.button("Apply selected", 'data-audit-apply', "btn-primary", "check");

        el.innerHTML = parts.header + parts.errors + kpis +
          '<div class="grid">' + UI.card("Service analysis", '<div id="audit-intro">' + auditIntro(audit) + '</div><div id="audit-table">' + auditTable(audit) + "</div>", tools) + "</div>" +
          '<div class="grid grid-3">' + UI.card("Start types", startTypes) + UI.card("Service state", states) + UI.card("Found by kind", '<div id="audit-kinds">' + auditKinds(findings) + "</div>") + "</div>" +
          '<div class="grid">' + parts.recommendations + "</div>" + '<div class="grid">' + parts.actions + "</div>" +
          '<div class="grid grid-2">' + UI.card("Restore backup", backup) + UI.card("Startup programs", startup) + "</div>" +
          '<div class="grid">' + UI.card("All services", '<div id="all-services"></div>', '<span class="muted small">' + (d.all || []).length + " installed</span>", "card-flush") + "</div>" +
          '<div class="grid grid-2">' + parts.trend + parts.runs + "</div>";
        Components.dataTable(el.querySelector("#all-services"), {
          rows: d.all || [], exportName: "wmm-services", placeholder: "Search services…", sort: "display",
          filters: [{ key: "state", label: "All states", options: [["Running", "Running"], ["Stopped", "Stopped"]] },
            { key: "start", label: "All start types", options: Object.keys(START).map(function (k) { return [k, START[k]]; }) }],
          columns: [
            { key: "display", title: "Service", render: function (r) { return '<div class="cell-title">' + esc(r.display) + '</div><div class="cell-mono">' + esc(r.name) + "</div>"; } },
            { key: "start", title: "Start type", value: function (r) { return START[r.start] || r.start; } },
            { key: "state", title: "State", render: function (r) { return r.state === "Running" ? '<span class="badge badge-status-ok">Running</span>' : '<span class="badge">' + esc(r.state) + "</span>"; } },
            { key: "protected", title: "Protected", value: function (r) { return r.protected ? "Yes" : ""; },
              render: function (r) { return r.protected ? '<span class="badge badge-status-info">' + UI.icon("shield") + "Never modified</span>" : ""; } }
          ]
        });

        function busy(b, on) { b.disabled = on; b.classList.toggle("busy", on); }
        function analyse(quiet) {
          var b = el.querySelector("[data-audit-refresh]");
          busy(b, true);
          return API.get("/services/audit").then(function (a) {
            findingsNow = a.findings || [];
            el.querySelector("#audit-kpi").innerHTML = auditKpi(findingsNow);
            el.querySelector("#audit-kinds").innerHTML = auditKinds(findingsNow);
            el.querySelector("#audit-intro").innerHTML = auditIntro(a);
            el.querySelector("#audit-table").innerHTML = auditTable(a);
            if (!quiet) UI.toast("Analysis updated.", "ok");
          }, function (err) { UI.toast(err.message, "error"); }).then(function () { busy(b, false); });
        }
        el.querySelector("[data-audit-refresh]").addEventListener("click", function () { analyse(false); });
        // A scan made before 2.17 has no impact level: analyse again instead of showing a list without it.
        if (!d.audit || findings.some(function (f) { return !f.impact; })) analyse(true);
        el.querySelector("[data-audit-apply]").addEventListener("click", function (e) {
          var b = e.currentTarget;
          var nomi = Array.prototype.map.call(el.querySelectorAll("input[data-audit]:checked"), function (c) { return c.getAttribute("data-audit"); });
          if (!nomi.length) { UI.toast("Tick the services to change first.", "info"); return; }
          var scelti = findingsNow.filter(function (f) { return nomi.indexOf(f.name) >= 0; });
          var alti = scelti.filter(function (f) { return f.impact !== "low"; }), bassi = scelti.filter(function (f) { return f.impact === "low"; });
          // Updaters, helpers…: always one box each, never a single yes for all of them.
          var ask = alti.length ? Components.confirmEach("Confirm one by one", "These services belong to programs you may use. Tick only the ones you want to change; the others stay as they are.",
            alti.map(function (f) { return { id: f.name, title: f.display, sub: f.label, text: f.consequence + (f.dependents.length ? " Needed by: " + f.dependents.join(", ") + "." : "") }; }), "Change the ticked ones")
            : UI.confirm("Change " + bassi.length + " service(s)", "The ticked services are stopped and disabled or set to Manual. Their original start type goes into the backup: " +
              "Restore modified services puts them back.", { ok: "Change them" }).then(function (ok) { return ok ? [] : null; });
          ask.then(function (confermati) {
            if (!confermati) return;
            var finali = bassi.map(function (f) { return f.name; }).concat(confermati);
            if (!finali.length) { UI.toast("No service confirmed: nothing was changed.", "info"); return; }
            busy(b, true);
            UI.withRestorePoint("/services/audit/apply", { services: finali, confirmed: confermati }).then(function (r) {
              if (r && r.preview) UI.toast("Preview mode: nothing was changed.", "info");
              else {
                if (r.changed.length) Clarity.changed(r.changed.length + " service(s) changed.", r);
                if (r.failed.length) UI.toast("Not changed, their program protects them: " + r.failed.join(", "), "warning");
              }
              return analyse(true);
            }, function (err) { if (!err.cancelled) UI.toast(err.message, "error"); }).then(function () { busy(b, false); });
          });
        });
        UI.bindArea(el, "services", function () { self.render(el, App); });
      });
    }
  };
})();
