/* 2.20: three tabs of Performance. Slowdowns: what happened at a given time, the slow moments of a day and the
   electricity. Profiles: Game, Work and Quiet, by hand or together with a program. Tests: the speed of the PC in points,
   why a game stutters, the stress test. Each tab loads the first time it is shown. */
(function () {
  "use strict";
  var esc = UI.esc;
  function fail(e) { if (e && e.message !== "cancelled") UI.toast(e.message, "error"); }
  function busy(b, on) { if (b) { b.disabled = on; b.classList.toggle("busy", on); } }
  function can(p) { return !window.Auth || Auth.can(p); }
  function pad(n) { return ("0" + n).slice(-2); }
  function isoDay(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function clock(t) { return new Date(t * 1000).toLocaleTimeString(I18N.locale(), { hour: "2-digit", minute: "2-digit" }); }
  function euro(v, digits) { return v.toLocaleString(I18N.locale(), { style: "currency", currency: "EUR", minimumFractionDigits: digits, maximumFractionDigits: digits }); }
  function name(x) { return '<span data-no-i18n>' + esc(x) + "</span>"; }
  // Runs once, when the element is on screen: the tabs nobody opens ask nothing to the agent.
  function whenSeen(el, run) {
    if (!el) return;
    if (!window.IntersectionObserver) { run(); return; }
    // A little before it is on screen: on a phone the cards above push the tab below the edge, and it looked empty.
    var o = new IntersectionObserver(function (list) { if (list.some(function (x) { return x.isIntersecting; })) { o.disconnect(); run(); } }, { root: el.closest("#scroller"), rootMargin: "800px 0px" });
    o.observe(el);
  }
  // Asks again every `ms` while `load` says so and the page is still there.
  function follow(host, ms, load) {
    (function next() {
      if (!document.body.contains(host)) return;
      load().then(function (go) { if (go) setTimeout(next, ms); }, function () { setTimeout(next, ms * 2); });
    })();
  }

  /* ---------- slowdowns ---------- */
  var KIND = { cpu: "Processor", disk: "Disk", memory: "Memory" };
  function timeline(d) {
    if (!d.rows.length) return '<p class="empty">Nothing was recorded on this day.</p>';
    var start = new Date(d.day + "T00:00:00").getTime() / 1000, X = function (t) { return ((t - start) / 60).toFixed(1); };
    var Y = function (v) { return (148 - 1.44 * Math.min(100, v)).toFixed(1); };
    // A pause longer than two minutes (PC off or asleep) leaves a hole in the line.
    var runs = [], last = null;
    d.rows.forEach(function (r) { if (!last || r.t - last.t > 150) runs.push([]); runs[runs.length - 1].push(r); last = r; });
    var body = runs.map(function (run) {
      var cpu = run.map(function (r) { return X(r.t) + "," + Y(r.cpu); }), end = X(run[run.length - 1].t + 60);
      return '<polygon class="tl-cpu" points="' + X(run[0].t) + ",148 " + cpu.join(" ") + " " + end + "," + Y(run[run.length - 1].cpu) + " " + end + ',148"/>' +
        '<polyline class="tl-disk" points="' + run.map(function (r) { return X(r.t) + "," + Y(r.disk); }).join(" ") + '"/>';
    }).join("");
    var slow = d.moments.map(function (m) { return '<rect class="tl-slow" x="' + X(m.start) + '" y="0" width="' + Math.max(4, m.minutes) + '" height="150"/>'; }).join("");
    return '<div class="tl" data-tl="' + start + '"><svg viewBox="0 0 1440 150" preserveAspectRatio="none" role="img" aria-label="Processor and disk of the day">' + slow + body +
      '</svg><span class="tl-now" hidden></span></div><div class="tl-hours" data-no-i18n aria-hidden="true">' + [0, 3, 6, 9, 12, 15, 18, 21, 24].map(function (h) { return "<span>" + pad(h) + "</span>"; }).join("") +
      '</div><div class="series-key"><span><span class="swatch tl-key-cpu"></span>Processor</span><span><span class="swatch tl-key-disk"></span>Disk</span>' +
      '<span><span class="swatch tl-key-slow"></span>Slow moment</span></div>';
  }
  function answer(a) {
    if (!a.found) return '<div class="callout">' + UI.icon("info") + "<div>" + esc(a.text) + "</div></div>";
    var row = a.rows.filter(function (r) { return r.t === a.at; })[0] || a.rows[0], top = row.top || {};
    return '<div class="callout ' + (a.slow ? "callout-warning" : "callout-info") + '">' + UI.icon(a.slow ? "alert" : "check") + "<div><strong>" + esc(a.text) + "</strong>" +
      (a.program ? "<br><span>The busiest program:</span> <strong>" + name(a.program) + "</strong>" + (a.what ? "<br><span>" + esc(a.what) + "</span>" : "") : "") + "</div></div>" +
      '<div class="grid grid-3 sp-top">' + [["cpu", "Processor", "%"], ["io", "Disk", ""], ["mem", "Memory", ""]].map(function (k) {
        return "<div><h4>" + k[1] + "</h4>" + ((top[k[0]] || []).length ? "<ul>" + top[k[0]].map(function (p) {
          return "<li>" + name(p[0]) + "<span>" + esc(k[0] === "cpu" ? p[1] + "%" : k[0] === "io" ? UI.formatBytes(p[1]) + "/s" : UI.formatBytes(p[1] * 1048576)) + "</span></li>"; }).join("") + "</ul>" :
          '<p class="cell-sub">Almost nothing</p>') + "</div>";
      }).join("") + "</div>";
  }
  function slowdowns(host) {
    var today = isoDay(new Date()), day = today;
    host.innerHTML = UI.card("What happened at that time?", '<p class="modal-text">Say when the PC was slow: the recorder tells what was busy and which program did it. It takes a small sample every ten seconds and keeps seven days, only on this PC.</p>' +
      '<form class="sp-ask" data-ask><label>Day<input type="date" name="day" value="' + today + '" min="' + isoDay(new Date(Date.now() - 6 * 86400000)) + '" max="' + today + '" required></label>' +
      '<label>Time<input type="time" name="time" value="' + pad(new Date().getHours()) + ":" + pad(new Date().getMinutes()) + '" required></label>' +
      '<button class="btn btn-primary" type="submit">' + UI.icon("search") + 'What happened?</button></form><div data-answer aria-live="polite"></div>') +
      UI.card("The day, minute by minute", '<div data-day>' + UI.loading() + "</div>", '<label class="sp-switch"><span>Recording</span><span class="switch"><input type="checkbox" data-rec aria-label="Recording"' +
        (can("run.performance.safe") ? "" : " disabled") + "><span></span></span></label>" + (can("run.performance.moderate") ? UI.button("Delete the recordings", "data-rec-clear", "btn-sm btn-ghost", "trash") : "")) +
      '<div data-energy></div>';
    var ask = host.querySelector("[data-ask]"), box = host.querySelector("[data-day]"), out = host.querySelector("[data-answer]"), rec = host.querySelector("[data-rec]");
    function look() {
      return API.get("/recorder/at?t=" + encodeURIComponent(ask.day.value + "T" + ask.time.value)).then(function (a) { out.innerHTML = answer(a); }, fail);
    }
    function load() {
      return API.get("/recorder?day=" + day).then(function (d) {
        rec.checked = d.enabled;
        box.innerHTML = (d.enabled ? d.error ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div>" + esc(d.error) + "</div></div>" : "" :
          '<div class="callout">' + UI.icon("info") + "<div>The recorder is off: turn it on to know next time.</div></div>") + timeline(d) +
          (d.rows.length ? "<h3>Slow moments</h3>" + UI.table([{ title: "When" }, { title: "Duration", cls: "num" }, { title: "What was full" }, { title: "Program" }, { title: "" }], d.moments.slice().reverse().map(function (m) {
            return ['<strong data-no-i18n>' + esc(clock(m.start)) + "</strong>", esc(m.minutes + " min"), "<span>" + KIND[m.kind] + "</span> " + esc(m.value + "%"),
              (m.program ? name(m.program) : "—") + (m.what ? '<div class="cell-sub">' + esc(m.what) + "</div>" : ""), UI.button("Look", 'data-look="' + m.start + '"', "btn-sm")];
          }), "No slow moment on this day.") : "");
      }, function (e) { box.innerHTML = UI.errorBox(e); });
    }
    ask.addEventListener("submit", function (e) { e.preventDefault(); if (ask.day.value !== day) { day = ask.day.value; load(); } look(); });
    ask.day.addEventListener("change", function () { if (ask.day.value) { day = ask.day.value; load(); } });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-look]"), t = e.target.closest("[data-tl]"), at = null;
      if (b) at = new Date(+b.getAttribute("data-look") * 1000);
      else if (t) { var r = t.getBoundingClientRect(); at = new Date((+t.getAttribute("data-tl") + Math.floor(1440 * (e.clientX - r.left) / r.width) * 60) * 1000); }
      if (at) { ask.day.value = isoDay(at); ask.time.value = pad(at.getHours()) + ":" + pad(at.getMinutes()); look().then(function () { out.scrollIntoView({ block: "nearest" }); }); return; }
      if (e.target.closest("[data-rec-clear]")) {
        UI.confirm("Delete the recordings", "The seven days of figures and program names are deleted from this PC.", { ok: "Delete", danger: true }).then(function (ok) {
          if (ok) API.del("/recorder").then(function () { UI.toast("Recordings deleted.", "ok"); load(); }, fail);
        });
      }
    });
    host.addEventListener("mousemove", function (e) {
      var t = e.target.closest("[data-tl]"), mark = host.querySelector(".tl-now");
      if (!mark) return;
      mark.hidden = !t;
      if (t) { var r = t.getBoundingClientRect(), x = e.clientX - r.left; mark.style.left = x + "px"; mark.textContent = clock(+t.getAttribute("data-tl") + 86400 * x / r.width); }
    });
    rec.addEventListener("change", function () {
      API.put("/recorder", { enabled: rec.checked }).then(function (d) { UI.toast(d.enabled ? "The recorder is on." : "The recorder is off.", "ok"); load(); }, fail);
    });
    load();
    energy(host.querySelector("[data-energy]"));
  }

  function energy(box) {
    API.get("/energy").then(function (d) {
      if (!d.hours) { box.innerHTML = UI.card("Electricity", '<p class="empty">The estimate needs about an hour of recording.</p>'); return; }
      box.innerHTML = UI.card("Electricity", '<div class="grid grid-4">' + UI.kpi("While it is on", d.watts + " W", d.hours_day + " hours a day", "info") +
        UI.kpi("In a month", d.kwh_month + " kWh", d.days < 2 ? "from less than two days" : "from the last " + Math.round(d.days) + " days", "info") +
        UI.kpi("Cost in a month", euro(d.cost_month, 2), euro(d.cost_year, 0) + " in a year", "info") +
        UI.kpi("On but doing nothing", d.idle_hours_day + " h", "every day", d.idle_hours_day >= 4 ? "warning" : "ok") + "</div>" +
        '<form class="sp-ask sp-price"><label>Price of one kWh, in euro<input name="price" inputmode="decimal" value="' + d.price.toLocaleString(I18N.locale(), { minimumFractionDigits: 2, maximumFractionDigits: 4 }) + '" size="6"' + (can("run.performance.safe") ? "" : " disabled") + "></label>" +
        '<button class="btn" type="submit">Save</button></form>' +
        '<p class="muted small">' + (d.measured ? "The processor is measured, the rest is an estimate; the screen is not counted." : "This PC does not say how much the processor uses: the whole figure is an estimate. The screen is not counted.") + "</p>");
      box.querySelector("form").addEventListener("submit", function (e) {
        e.preventDefault();
        API.put("/recorder", { price: e.target.price.value }).then(function () { UI.toast("Price saved.", "ok"); energy(box); }, fail);
      });
    }, function (e) { box.innerHTML = UI.card("Electricity", UI.errorBox(e)); });
  }

  /* ---------- profiles ---------- */
  var ICON = { game: "bolt", work: "clock", quiet: "moon" };
  function profiles(host) {
    var data = null, programs = null;
    function draw() {
      var on = data.active;
      host.innerHTML = '<div class="sp-profiles">' + data.profiles.map(function (p) {
        var mine = on && on.profile === p.id;
        return '<section class="card sp-profile' + (mine ? " on" : "") + '"><span class="next-icon">' + UI.icon(ICON[p.id]) + "</span><h2>" + esc(p.title) + "</h2><p>" + esc(p.text) + "</p><ul>" +
          p.does.map(function (x) { return "<li>" + UI.icon("check") + "<span>" + esc(x) + "</span></li>"; }).join("") + "</ul>" +
          (mine ? '<p class="sp-since"><span>' + esc("On since " + UI.formatDate(on.since)) + "</span>" + (on.exe ? "<br><span>Started together with</span> " + name(on.exe) : "") + "</p>" : "") +
          (mine ? UI.button("End and put everything back", "data-off", "btn-primary", "refresh") : UI.button("Turn on", 'data-on="' + p.id + '"', on ? "" : "btn-primary", "play")) + "</section>";
      }).join("") + "</div>" +
        '<div class="callout">' + UI.icon("info") + "<div>When a profile ends, every setting goes back to what it was before. No program is closed and no service is stopped.</div></div>" +
        UI.card("Start a profile together with a program", '<p class="modal-text">The profile starts when the program opens and ends when it closes.</p>' +
          (data.error ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div>" + esc(data.error) + "</div></div>" : "") +
          (data.watching ? "" : '<div class="callout callout-warning">' + UI.icon("shield") + "<div>This works when the console runs as administrator.</div></div>") +
          UI.table([{ title: "Program" }, { title: "Profile" }, { title: "" }], data.triggers.map(function (t, i) {
            return [name(t.exe), "<span>" + esc(titleOf(t.profile)) + "</span>", UI.button("Remove", 'data-trigger-del="' + i + '"', "btn-sm btn-ghost", "x")];
          }), "No program is linked to a profile.") +
          '<form class="sp-ask" data-trigger><label>Program<input name="exe" list="sp-programs" placeholder="game.exe" required pattern="[^\\\\\\/:*?&quot;<>\\|]+\\.[eE][xX][eE]"></label><label>Profile<select name="profile">' +
          data.profiles.map(function (p) { return '<option value="' + p.id + '">' + esc(p.title) + "</option>"; }).join("") + '</select></label><button class="btn" type="submit">Add</button></form><datalist id="sp-programs">' +
          (programs || []).map(function (p) { return '<option value="' + esc(p) + '">'; }).join("") + "</datalist>");
    }
    function titleOf(id) { return (data.profiles.filter(function (p) { return p.id === id; })[0] || { title: id }).title; }
    function load() { return API.get("/profiles").then(function (d) { data = d; draw(); }, function (e) { host.innerHTML = UI.errorBox(e); }); }
    function triggers(list) { return API.put("/profiles/triggers", { triggers: list }).then(load, fail); }
    host.addEventListener("click", function (e) {
      var on = e.target.closest("[data-on]"), off = e.target.closest("[data-off]"), del = e.target.closest("[data-trigger-del]");
      if (del) return triggers(data.triggers.filter(function (_, i) { return i !== +del.getAttribute("data-trigger-del"); }));
      if (!on && !off) return;
      busy(on || off, true);
      API.post(on ? "/profiles/" + on.getAttribute("data-on") + "/on" : "/profiles/off").then(function (r) {
        if (r.preview) UI.toast("Preview mode: nothing was changed.", "info");
        else if (on) UI.toast(r.skipped && r.skipped.length ? r.skipped[0] : "Profile on.", r.skipped && r.skipped.length ? "warning" : "ok");
        else UI.toast("Profile ended: the settings are as before.", "ok");
        load();
      }, function (err) { busy(on || off, false); fail(err); });
    });
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      triggers(data.triggers.concat([{ exe: e.target.exe.value.trim(), profile: e.target.profile.value }]));
    });
    host.addEventListener("focusin", function (e) {
      if (e.target.name !== "exe" || programs) return;
      programs = [];
      API.get("/frames?programs=1").then(function (d) {
        programs = d.programs;
        var l = host.querySelector("#sp-programs");
        if (l) l.innerHTML = programs.map(function (p) { return '<option value="' + esc(p) + '">'; }).join("");
      }, function () { /* the name can be typed */ });
    });
    host.innerHTML = UI.loading();
    load();
  }

  /* ---------- tests: speed ---------- */
  var PART = { cpu_one: ["Processor, one program", "MB/s"], cpu_all: ["Processor, everything together", "MB/s"], memory: ["Memory", "GB/s"], disk_read: ["Disk, reading large files", "MB/s"],
    disk_write: ["Disk, writing large files", "MB/s"], disk_small: ["Disk, many small files", "MB/s"], start_ms: ["Opening a program", "ms"] };
  function verdict(c) {
    if (!c) return "";
    if (c.busy) return "One of the last two measures was taken while the PC was busy: the difference says little.";
    return c.same ? "The same as the measure before: the difference is within the error of the test." : (c.total > 0 ? "Faster than the measure before by " : "Slower than the measure before by ") + Math.abs(c.total) + "%.";
  }
  function speedCard(host) {
    var box = document.createElement("div");
    host.appendChild(box);
    function draw(d) {
      var last = d.history[d.history.length - 1], c = d.compare;
      box.innerHTML = UI.card("How fast is this PC?", '<p class="modal-text">Measures processor, memory, disk and how long a program takes to open. 1000 points is a good mid-range PC. Measure before and after a change to see if it helped.</p>' +
        (last ? '<div class="sp-score"><div><strong class="sp-points">' + esc(last.score) + "</strong><span>points</span></div><div class=\"grow\"><p>" + esc(verdict(c)) + '</p><p class="cell-sub">' + esc(UI.formatDate(last.t)) +
          (last.label ? " · <span>" + esc(last.label) + "</span>" : "") + "</p></div></div>" + '<div class="sp-parts">' + Object.keys(PART).filter(function (k) { return last.points[k]; }).map(function (k) {
            var p = last.points[k], diff = c && c.parts[k];
            return '<div class="sp-part"><span>' + PART[k][0] + '</span><div class="bar-inline"><div style="width:' + Math.min(100, p / 20) + "%;background:" + (p < 400 ? "var(--error)" : p < 700 ? "var(--warning)" : "var(--accent)") +
              '"></div></div><strong>' + p + '</strong><span class="cell-sub" data-no-i18n>' + esc(String(last.values[k]).replace(".", I18N.locale() === "it-IT" ? "," : ".") + " " + PART[k][1]) + "</span>" +
              '<span class="sp-diff ' + (diff > 3 ? "up" : diff < -3 ? "down" : "") + '" data-no-i18n>' + (diff == null ? "" : (diff > 0 ? "+" : "") + Math.round(diff) + "%") + "</span></div>";
          }).join("") + "</div>" + (last.busy > 35 ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div>" + esc("Other programs were using " + last.busy + "% of the processor: the PC is faster than this. Measure again when it is quiet.") + "</div></div>" : "") + (last.errors || []).map(function (e) { return '<p class="muted small">' + esc(e) + "</p>"; }).join("") +
          (d.history.length > 2 ? Charts.line([{ name: "Points", points: d.history.map(function (h) { return { x: h.t, y: h.score }; }) }], { height: 140 }) : "") :
          '<p class="empty">Not measured yet.</p>'), UI.button(last ? "Measure again" : "Measure now", "data-measure", "btn-primary btn-sm", "gauge"));
    }
    function load() { return API.get("/speed").then(draw, function (e) { box.innerHTML = UI.card("How fast is this PC?", UI.errorBox(e)); }); }
    box.addEventListener("click", function (e) {
      var b = e.target.closest("[data-measure]");
      if (!b) return;
      busy(b, true);
      UI.toast("Measuring: about ten seconds. Do not use the PC meanwhile.", "info");
      API.post("/speed", {}).then(load, function (err) { busy(b, false); fail(err); });
    });
    load();
  }

  /* ---------- tests: games ---------- */
  function gameCard(host) {
    var box = document.createElement("div"), programs = [], admin = true;
    host.appendChild(box);
    function result(r) {
      return '<div class="grid grid-4">' + UI.kpi("Frames per second", Math.round(r.fps), "average", r.fps >= 55 ? "ok" : r.fps >= 30 ? "warning" : "error") +
        UI.kpi("In the worst moments", Math.round(r.low1), "slowest 1% of the frames", r.low1 >= 0.6 * r.fps ? "ok" : "warning") +
        UI.kpi("Stutters", r.stutter_count, "in " + Math.round(r.seconds) + " seconds", r.stutter_count ? "warning" : "ok") +
        UI.kpi("Longest frame", r.worst_ms + " ms", "usually " + r.usual_ms + " ms", r.worst_ms > 60 ? "warning" : "ok") + "</div>" +
        "<h3>Time of each frame</h3>" + Charts.live(r.line, { color: "#0F6CBD" }) +
        '<ul class="plus-causes">' + r.causes.map(function (c) {
          return '<li class="plus-cause plus-' + c.tone + '">' + UI.statusIcon(c.tone === "info" ? "ok" : c.tone) + '<div class="grow"><strong>' + esc(c.title) + '</strong><div class="cell-sub">' + esc(c.text) + "</div></div></li>";
        }).join("") + "</ul>";
    }
    function draw(d) {
      var left = d.active ? Math.max(0, Math.round(d.started + d.seconds - Date.now() / 1000)) : 0;
      box.innerHTML = UI.card("Why does a game stutter?", '<p class="modal-text">Open the game, start the measure, then play: the console reads the time of every frame and says what was busy when it stuttered.</p>' +
        (!d.installed ? '<div class="callout">' + UI.icon("download") + '<div>This needs <strong data-no-i18n>PresentMon</strong>, a free program by Intel: winget installs it for all users.<div class="plus-tools">' +
          UI.button("Install PresentMon", "data-pm-install", "btn-sm", "download") + "</div></div></div>" :
          '<form class="sp-ask" data-pm><label>Game<input name="exe" list="sp-games" placeholder="game.exe" required value="' + esc(d.program || "") + '"' + (d.active ? " disabled" : "") + '></label><label>Duration<select name="seconds"' + (d.active ? " disabled" : "") + ">" +
          [30, 60, 120].map(function (s) { return '<option value="' + s + '"' + (s === (d.seconds || 60) ? " selected" : "") + ">" + s + " seconds</option>"; }).join("") + "</select></label>" +
          '<button class="btn btn-primary" type="submit"' + (d.active || !admin ? " disabled" : "") + ">" + UI.icon("play") + 'Start measuring</button></form><datalist id="sp-games">' +
          programs.map(function (p) { return '<option value="' + esc(p) + '">'; }).join("") + "</datalist>" + (admin ? "" : '<p class="muted small">Measuring a game needs the console as administrator.</p>')) +
        (d.active ? '<div class="callout callout-info">' + UI.icon("clock") + "<div><strong>Play now</strong><br><span>" + esc(left + " seconds left") + "</span></div></div>" : "") +
        (d.error ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div>" + esc(d.error) + "</div></div>" : "") + (d.result ? result(d.result) : ""));
    }
    function watch() { follow(box, 1000, function () { return API.get("/frames").then(function (d) { draw(d); return d.active; }); }); }
    box.addEventListener("submit", function (e) {
      e.preventDefault();
      API.post("/frames", { program: e.target.exe.value.trim(), seconds: +e.target.seconds.value }).then(watch, fail);
    });
    box.addEventListener("click", function (e) {
      var b = e.target.closest("[data-pm-install]");
      if (!b) return;
      UI.confirm("Install PresentMon", "winget downloads PresentMon by Intel and installs it for all users. You can remove it from Applications.", { ok: "Install" }).then(function (ok) {
        if (!ok) return;
        busy(b, true);
        Auth.runExtras([{ risk: "moderate", kind: "fix" }], App.state.info).then(function (extra) { return API.post("/frames/install", Object.assign({ confirmed: true }, extra)); }).then(function (r) { UI.toast(r.preview ? "Preview mode: nothing was changed." : "PresentMon installed.", "ok"); watch(); }, function (err) { busy(b, false); fail(err); });
      });
    });
    API.get("/frames?programs=1").then(function (d) { programs = d.programs; admin = d.admin; draw(d); if (d.active) watch(); }, function (e) { box.innerHTML = UI.card("Why does a game stutter?", UI.errorBox(e)); });
  }

  /* ---------- tests: stress ---------- */
  var STOP = { page: "Stopped because the page was closed.", you: "Stopped by you." };
  function stressCard(host) {
    var box = document.createElement("div");
    host.appendChild(box);
    function draw(d) {
      var s = d.samples || [], last = s[s.length - 1] || {}, v = d.verdict;
      var temps = s.map(function (x) { return x.cpu; }).filter(function (x) { return x != null; });
      box.innerHTML = UI.card("Does the PC hold under load?", '<p class="modal-text">Keeps the processor at full load and watches the temperature. It stops by itself when it gets too hot, at the first wrong calculation, or if you leave this page. Save your work first.</p>' +
        (d.active ? '<div class="grid grid-4">' + UI.kpi("Temperature", last.cpu != null ? Math.round(last.cpu) + " °C" : "—", "stops at " + d.limit + " °C", last.cpu >= d.limit - 7 ? "warning" : "ok") +
          UI.kpi("Speed of the processor", last.clock ? Math.round(last.clock) + "%" : "—", "of its base speed", "info") + UI.kpi("Power drawn", last.watts ? Math.round(last.watts) + " W" : "—", "of the processor", "info") +
          UI.kpi("Elapsed", Math.floor((last.s || 0) / 60) + ":" + pad((last.s || 0) % 60), "of " + d.minutes + (d.minutes === 1 ? " minute" : " minutes"), "info") + "</div>" +
          (temps.length > 1 ? "<h3>Temperature</h3>" + Charts.live(temps, { max: 100, color: "#C42B1C" }) : "") + '<div class="page-actions">' + UI.button("Stop now", "data-stress-stop", "btn-danger", "x") + "</div>" :
          '<form class="sp-ask" data-stress><label>Duration<select name="minutes">' + [1, 3, 5, 10, 20].map(function (m) { return '<option value="' + m + '"' + (m === 5 ? " selected" : "") + ">" + m + (m === 1 ? " minute" : " minutes") + "</option>"; }).join("") +
          '</select></label><label>Stop at<select name="limit">' + [80, 85, 90, 95].map(function (c) { return '<option value="' + c + '"' + (c === 90 ? " selected" : "") + ">" + c + " °C</option>"; }).join("") + "</select></label>" +
          '<label class="check"><input type="checkbox" name="memory"><span class="check-text">Test the memory too</span></label><button class="btn btn-primary" type="submit"' + (can("run.performance.moderate") ? "" : " disabled") + ">" + UI.icon("play") + "Start the test</button></form>") +
        (d.active && !d.loaded ? '<p class="muted" role="status">Reading the temperatures before the load…</p>' : d.active && d.blind ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div>No temperature can be read on this PC: the test lasts three minutes at most.</div></div>" : "") +
        (v ? '<div class="callout ' + (v.tone === "ok" ? "callout-info" : "callout-" + v.tone) + '">' + UI.icon(v.tone === "ok" ? "check" : "alert") + "<div><strong>" + esc(v.text) + "</strong>" +
          (STOP[d.stopped_by] ? "<br><span>" + STOP[d.stopped_by] + "</span>" : "") + "</div></div>" : ""));
    }
    function watch() { follow(box, 2000, function () { return API.get("/stress").then(function (d) { draw(d); return d.active; }); }); }
    box.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target, body = { minutes: +f.minutes.value, limit: +f.limit.value, memory: f.memory.checked, confirmed: true };
      UI.confirm("Start the stress test", "The PC runs at full load: fans get loud and everything else becomes slow. An unstable PC may restart, so save your work first.", { ok: "Start" }).then(function (ok) {
        if (ok) API.post("/stress", body).then(watch, fail);
      });
    });
    box.addEventListener("click", function (e) { if (e.target.closest("[data-stress-stop]")) API.post("/stress/stop").then(draw, fail); });
    API.get("/stress").then(function (d) { draw(d); if (d.active) watch(); }, function (e) { box.innerHTML = UI.card("Does the PC hold under load?", UI.errorBox(e)); });
  }
  function tests(host) { host.classList.add("stack"); speedCard(host); gameCard(host); stressCard(host); }

  /* ---------- Boost, measured ---------- */
  // The box in the Boost card: a measure before the run and one after it, then the difference in one message.
  function beforeBoost() {
    UI.toast("Measuring the speed before Boost: about ten seconds.", "info");
    return API.post("/speed", { label: "before Boost" }).then(function () { Components.store("speedAfterBoost", Date.now()); }, function () { /* Boost goes on without the measure */ });
  }
  function afterRun() {
    var t = Components.store("speedAfterBoost");
    if (!t) return;
    Components.store("speedAfterBoost", null);
    if (Date.now() - t > 3600000) return;
    API.post("/speed", { label: "after Boost" }).then(function (d) {
      UI.toast(verdict(d.compare) || d.score + " points", d.compare && d.compare.total < -3 ? "warning" : "ok", { label: "Details", run: function () { location.hash = "#/performance?tab=tests"; } });
    }, fail);
  }

  window.Speed220 = {
    whenSeen: whenSeen, follow: follow, busy: busy, fail: fail, beforeBoost: beforeBoost, afterRun: afterRun,
    TABS: [{ id: "slowdowns", label: "Slowdowns", icon: "clock" }, { id: "profiles", label: "Profiles", icon: "bolt" }, { id: "tests", label: "Speed tests", icon: "gauge" }],
    // "Why is the PC slow right now?" (plus212.js) goes above the recorder.
    html: '<div data-tab-group="slowdowns" data-plus-host></div>' + ["slowdowns", "profiles", "tests"].map(function (id) { return '<div class="sp-tab" data-tab-group="' + id + '" data-sp="' + id + '"></div>'; }).join(""),
    render: function (el) {
      [["slowdowns", slowdowns], ["profiles", profiles], ["tests", tests]].forEach(function (t) {
        var host = el.querySelector('[data-sp="' + t[0] + '"]');
        whenSeen(host, function () { t[1](host); });
      });
    }
  };
})();
