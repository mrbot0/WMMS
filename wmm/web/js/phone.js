/* Console from the phone (2.8). The pairing code is kept in this browser and never sent: every request is signed with
   HMAC-SHA256 (the same format as the requests between PCs). crypto.subtle is not available on a plain http page of the
   local network, so SHA-256 is computed here. */
(function () {
  "use strict";
  var K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be,
    0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc,
    0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
    0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585,
    0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814,
    0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];

  function utf8(s) { return Array.prototype.slice.call(new TextEncoder().encode(s)); }
  function sha256(bytes) {
    var h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    var m = bytes.slice(), l = bytes.length * 8;
    m.push(0x80);
    while (m.length % 64 !== 56) m.push(0);
    for (var s = 7; s >= 0; s--) m.push(s >= 4 ? 0 : (l >>> (s * 8)) & 0xff);
    var w = new Array(64);
    for (var i = 0; i < m.length; i += 64) {
      for (var t = 0; t < 16; t++) w[t] = (m[i + 4 * t] << 24) | (m[i + 4 * t + 1] << 16) | (m[i + 4 * t + 2] << 8) | m[i + 4 * t + 3];
      for (t = 16; t < 64; t++) {
        var a0 = w[t - 15], a1 = w[t - 2];
        var s0 = ((a0 >>> 7) | (a0 << 25)) ^ ((a0 >>> 18) | (a0 << 14)) ^ (a0 >>> 3);
        var s1 = ((a1 >>> 17) | (a1 << 15)) ^ ((a1 >>> 19) | (a1 << 13)) ^ (a1 >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) | 0;
      }
      var a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], k = h[7];
      for (t = 0; t < 64; t++) {
        var S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
        var ch = (e & f) ^ (~e & g), t1 = (k + S1 + ch + K[t] + w[t]) | 0;
        var S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        var maj = (a & b) ^ (a & c) ^ (b & c), t2 = (S0 + maj) | 0;
        k = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      h = [(h[0] + a) | 0, (h[1] + b) | 0, (h[2] + c) | 0, (h[3] + d) | 0, (h[4] + e) | 0, (h[5] + f) | 0, (h[6] + g) | 0, (h[7] + k) | 0];
    }
    var out = [];
    h.forEach(function (x) { out.push((x >>> 24) & 0xff, (x >>> 16) & 0xff, (x >>> 8) & 0xff, x & 0xff); });
    return out;
  }
  function hmac(key, msg) {
    var k = utf8(key);
    if (k.length > 64) k = sha256(k);
    while (k.length < 64) k.push(0);
    var inner = k.map(function (x) { return x ^ 0x36; }), outer = k.map(function (x) { return x ^ 0x5c; });
    return hex(sha256(outer.concat(sha256(inner.concat(msg)))));
  }
  function hex(b) { return b.map(function (x) { return (x < 16 ? "0" : "") + x.toString(16); }).join(""); }
  function random(n) { var a = new Uint8Array(n); crypto.getRandomValues(a); return hex(Array.prototype.slice.call(a)); }
  (typeof window !== "undefined" ? window : globalThis).WMMPhone = { sha256: function (s) { return hex(sha256(utf8(s))); }, hmac: function (k, m) { return hmac(k, utf8(m)); } };
  if (typeof document === "undefined") return;  // loaded by the tests (Node): only the signature code

  var KEY = "wmm.phone";
  function saved() { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; } }
  function call(method, path, body, cred) {
    cred = cred || saved();
    var data = body ? JSON.stringify(body) : "", time = String(Math.floor(Date.now() / 1000)), nonce = random(12);
    var sig = hmac(cred.secret, utf8([method, path, time, nonce].join("\n") + "\n").concat(utf8(data)));
    return fetch(path, { method: method, body: body ? data : undefined, cache: "no-store",
      headers: { "Content-Type": "application/json", "X-WMM-Phone-Device": cred.device, "X-WMM-Phone-Time": time, "X-WMM-Phone-Nonce": nonce,
        "X-WMM-Phone-Sig": sig } }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) { var e = new Error(j.error || ("HTTP " + r.status)); e.status = r.status; e.code = j.code; throw e; }
        return j;
      });
    });
  }

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function msg(text, cls) { var m = $("msg"); m.className = "msg " + (cls || ""); m.textContent = text; if (!text) m.classList.add("empty"); }
  function icon(status) { return { ok: "✓", warning: "!", error: "✕" }[status] || "·"; }
  function when(iso) { return iso ? new Date(iso).toLocaleString(I18N.locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : ""; }
  function size(n) { return n >= 1073741824 ? (n / 1073741824).toFixed(1) + " GB" : Math.round(n / 1048576) + " MB"; }
  function left(s) { return s == null ? "" : s < 60 ? "less than a minute left" : "about " + Math.round(s / 60) + " min left"; }
  var AREA = { performance: "Performance", cleanup: "Cleanup", storage: "Storage", startup: "Startup & Apps", services: "Services",
    integrity: "System Integrity", security: "Security", updates: "Updates & Drivers", network: "Network" };
  var STATUS = { ok: "Success", warning: "Warning", error: "Error", skipped: "Skipped", preview: "Preview" };
  function tone(v) { return v >= 80 ? "ok" : v >= 60 ? "warning" : "error"; }
  function card(title, body, extra) { return '<section class="card"' + (extra || "") + "><h2>" + esc(title) + "</h2>" + body + "</section>"; }
  function none(text) { return '<p class="muted">' + esc(text) + "</p>"; }
  function history(runs) {
    return (runs || []).map(function (r) {
      return '<div class="row"><span><span class="mark ' + esc(r.status) + '" aria-hidden="true">' + icon(r.status) + "</span> <span>" + esc(r.title) + '</span><br><span class="muted">' +
        esc(when(r.started)) + (r.freed ? " · " + esc(size(r.freed)) : "") + '</span></span><span class="muted">' + esc(STATUS[r.status] || r.status) + "</span></div>";
    }).join("") || none("Nothing has run yet.");
  }

  function showPair() { stop(); $("pair").classList.remove("hidden"); $("app").classList.add("hidden"); }
  function pair() {
    var code = $("code").value.toUpperCase().replace(/[^A-Z0-9]/g, "");
    if (code.length !== 16) { msg("The code has 16 characters.", "error"); return; }
    var cred = { secret: code, device: random(16) };
    $("pair-go").disabled = true;
    call("POST", "/phone/v1/hello", {}, cred).then(function () {
      localStorage.setItem(KEY, JSON.stringify(cred));
      msg("");
      start();
    }).catch(function (e) { msg(e.status === 403 ? "The code is wrong or has expired: ask the console for a new one." : e.message, "error"); })
      .then(function () { $("pair-go").disabled = false; });
  }

  /* ---------- the pages ---------- */
  var tools = null;
  function allTools() { return tools ? Promise.resolve(tools) : call("GET", "/phone/v1/tools").then(function (d) { tools = d.tools || []; return tools; }); }
  function tool(t) {
    var tech = Words.behind(t.title);
    return '<div class="row tool"><div><strong>' + esc(t.title) + '</strong><details><summary>What it does</summary><p class="muted">' + esc(t.description) + "</p>" +
      (tech ? '<p class="muted"><span>Technical name</span>: <span data-no-i18n>' + esc(tech) + "</span></p>" : "") + '</details><span class="muted">' +
      (t.kind === "report" ? "Report: it only reads" : "Safe fix") + '</span></div><button type="button" data-run="' + esc(t.id) + '" aria-label="' + esc("Run " + t.title) + '">Run</button></div>';
  }
  var PAGES = {
    home: function () {
      return call("GET", "/phone/v1/summary").then(function (d) {
        var s = d.summary || {}, scores = s.scores || {};
        $("host").textContent = s.hostname || "PC";
        $("sub").textContent = I18N.t("Version") + " " + (s.version || "?") + (s.last_scan ? " · " + I18N.t("last scan") + " " + when(s.last_scan) : "");
        return '<section class="card"><div class="grid"><div><div class="muted">Overall health</div><div class="score">' + (s.overall == null ? "—" : s.overall) + "</div></div>" +
          '<div><div class="muted">Open improvements</div><div class="score">' + (s.open_issues == null ? "—" : s.open_issues) + "</div></div></div>" +
          (s.c_free_gb != null ? '<p class="muted"><span>Free space on C:</span> <span>' + esc(s.c_free_gb + " / " + s.c_total_gb + " GB") + "</span></p>" : "") + "</section>" +
          card("Areas", Object.keys(AREA).map(function (a) {
            var v = scores[a];
            return '<a class="row" href="#/area/' + a + '"><span>' + esc(AREA[a]) + "</span>" + (v == null ? '<span class="muted">Not scanned yet</span>'
              : '<strong class="' + tone(v) + '">' + v + "</strong>") + "</a>";
          }).join("")) +
          card("To do first", (d.problems || []).slice(0, 8).map(function (p) {
            return '<a class="row" href="#/area/' + esc(p.area) + '"><span>' + esc(p.title) + '</span><span class="muted">' + esc(AREA[p.area] || "") + "</span></a>";
          }).join("") || none("Nothing to do: this PC is in order."));
      });
    },
    area: function (a) {
      return Promise.all([call("GET", "/phone/v1/area/" + a), allTools()]).then(function (r) {
        var d = r[0], mine = r[1].filter(function (t) { return t.area === a; });
        return '<div class="wide"><a class="back" href="#/home">← <span>All the areas</span></a></div>' +
          '<section class="card"><h2>' + esc(AREA[a]) + '</h2><div class="score ' + (d.score == null ? "" : tone(d.score)) + '">' + (d.score == null ? "—" : d.score) + '</div><p class="muted">' +
          (d.created ? "<span>Last scan</span> " + esc(when(d.created)) : "Not scanned yet") + '</p><button type="button" class="ghost" data-scan="' + a + '">Scan this area</button></section>' +
          card("Improvements", d.improvements.map(function (i) {
            return '<div class="row"><div><strong>' + esc(i.title) + '</strong><br><span class="muted">' + esc(i.reason) + "</span></div>" +
              (i.action ? '<button type="button" data-run="' + esc(i.action) + '" aria-label="' + esc("Run " + i.title) + '">Fix</button>' : '<span class="muted">From the PC</span>') + "</div>";
          }).join("") || none("Nothing to do: this PC is in order.")) +
          card("Tools", mine.map(tool).join("") || none("Nothing to show.")) + card("What ran", history(d.runs));
      });
    },
    tools: function () {
      return allTools().then(function (list) {
        return '<div class="wide"><label class="sr-only" for="q">Search tools</label><input id="q" type="search" class="plain" placeholder="Search a tool" value="' + esc(query) + '"></div>' +
          Object.keys(AREA).map(function (a) {
            var mine = list.filter(function (t) { return t.area === a; });
            return mine.length ? card(AREA[a], mine.map(tool).join(""), " data-group") : "";
          }).join("");
      });
    },
    activity: function () {
      return call("GET", "/phone/v1/activity").then(function (d) {
        var j = d.job, t = d.task, done = j ? j.percent : t && t.total ? Math.round(100 * t.done / t.total) : 0;
        busy = !!(j || t);
        return card("In progress", busy ? "<p><strong>" + esc(j ? j.title || "Getting ready" : t.title) + '</strong></p><div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' +
          Math.round(done) + '" aria-label="In progress"><div style="width:' + Math.round(done) + '%"></div></div><p class="muted"><span>' + esc(j ? j.done + " of " + j.total : t.done + " of " + t.total) + "</span>" +
          (j && j.left != null ? " · <span>" + left(j.left) + "</span>" : "") + "</p>" : none("Nothing is running.")) + card("What ran", history(d.runs));
      });
    }
  };

  var query = "", busy = false, timer = null, turn = 0;
  function stop() { clearTimeout(timer); timer = null; }
  function route() { var p = location.hash.replace(/^#\//, "").split("/"); return p[0] === "area" && AREA[p[1]] ? p : PAGES[p[0]] && p[0] !== "area" ? [p[0]] : ["home"]; }
  function filter() {
    var words = query.toLowerCase().split(/\s+/).filter(Boolean);
    document.querySelectorAll("#page [data-group]").forEach(function (g) {
      var any = false;
      g.querySelectorAll(".tool").forEach(function (row) {
        var t = tools.filter(function (x) { return x.id === row.querySelector("[data-run]").dataset.run; })[0], text = (Words.all(t.title) + " " + t.description + " " + I18N.t(t.description)).toLowerCase();
        row.hidden = !words.every(function (w) { return text.indexOf(w) >= 0; });
        any = any || !row.hidden;
      });
      g.hidden = !any;
    });
  }
  function failed(e) {
    if (e.status === 403) { localStorage.removeItem(KEY); msg("This phone is no longer paired.", "error"); showPair(); } else msg(e.status ? e.message : "The PC does not answer: it may be off, or on another network.", "error");
  }
  function draw(again) {
    var r = route(), mine = ++turn;
    stop();
    document.querySelectorAll("nav a").forEach(function (a) {
      if (a.getAttribute("href") === "#/" + (r[0] === "area" ? "home" : r[0])) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    return PAGES[r[0]](r[1]).then(function (html) {
      if (mine !== turn) return;
      $("page").innerHTML = html;
      $("page").dataset.done = r.join("/");
      if (r[0] === "tools") filter();
      if (!again) { window.scrollTo(0, 0); $("page").focus({ preventScroll: true }); }
      if (r[0] === "activity") timer = setTimeout(function () { if (document.hidden) { stop(); return; } draw(true); }, busy ? 2000 : 10000);
    }).catch(failed);
  }

  function wait(id, button) {
    call("GET", "/phone/v1/runs/" + id).then(function (j) {
      if (j.active) { setTimeout(function () { wait(id, button); }, 2000); return; }
      var res = (j.results || [])[0] || {}, check = res.verify ? res.verify.after || res.verify.verdict : "";
      msg([I18N.t(STATUS[res.status] || "Finished"), I18N.t(res.note || ""), I18N.t(check || "")].filter(Boolean).join(" · "), res.status === "error" ? "error" : "ok");
      button.disabled = false;
      if (route()[0] !== "tools") draw(true);
    }).catch(function (e) { msg(e.message, "error"); button.disabled = false; });
  }
  function run(id, button, reason) {
    button.disabled = true;
    msg("Running on the PC…");
    call("POST", "/phone/v1/runs", reason ? { actions: [id], reason: reason } : { actions: [id] }).then(function (r) { wait(r.id, button); }).catch(function (e) {
      button.disabled = false;
      if (e.code !== "reason") { msg(e.message, "error"); return; }
      msg("");
      var why = window.prompt(I18N.t(e.message));
      if (why && why.trim().length > 2) run(id, button, why.trim()); else msg("Nothing was run.");
    });
  }
  function scan(area, button) {
    button.disabled = true;
    call("POST", "/phone/v1/scan", { area: area }).then(function () { location.hash = "#/activity"; }, function (e) { msg(e.message, "error"); button.disabled = false; });
  }

  function start() {
    $("pair").classList.add("hidden");
    $("app").classList.remove("hidden");
    PAGES.home().then(function () { draw(); }, failed);  // the name of the PC first, whatever page is asked
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.run) run(b.dataset.run, b);
    else if (b.dataset.scan) scan(b.dataset.scan, b);
    else if (b.id === "pair-go") pair();
    else if (b.id === "forget") { localStorage.removeItem(KEY); showPair(); }
  });
  $("msg") && $("msg").addEventListener("click", function () { msg(""); });
  document.addEventListener("input", function (e) { if (e.target.id === "q") { query = e.target.value; filter(); } });
  document.addEventListener("visibilitychange", function () { if (!document.hidden && saved() && route()[0] === "activity") draw(true); });
  window.addEventListener("hashchange", function () { if (saved()) { msg(""); draw(); } });
  if (document.getElementById("pair")) { if (saved()) start(); else showPair(); }
})();
