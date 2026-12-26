/* 2.21: three tabs of Network. Programs: the traffic of each one, now and in the month, and no internet for one of them.
   Connection: the way to a site step by step, encrypted DNS. At home: the speed between two PCs, turning on another PC,
   the Wi-Fi for the guests as a QR code. Each tab loads the first time it is shown. */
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
  function speed(b) { return b < 1000 ? "0" : UI.formatBytes(b) + "/s"; }
  function mbit(x) { return x.toLocaleString(I18N.locale(), { maximumFractionDigits: x < 100 ? 1 : 0 }) + " Mbit/s"; }
  function needsAdmin(text) { return note("info", "shield", "<span>" + text + "</span>"); }

  /* ---------- programs ---------- */
  var KIND = { store: "Store app", system: "Part of Windows", program: "" };
  function programs(host) {
    var days = 30, last = null;
    host.innerHTML = UI.card("Internet traffic of each program", '<div data-usage aria-live="polite">' + UI.loading() + "</div>",
      '<div class="segmented" role="radiogroup" aria-label="Period">' + [[1, "Last day"], [7, "7 days"], [30, "30 days"]].map(function (d) {
        return '<button type="button" role="radio" aria-checked="' + (d[0] === days) + '" data-days="' + d[0] + '">' + d[1] + "</button>"; }).join("") + "</div>") +
      '<div class="grid grid-2">' + UI.card("Right now", '<div data-now>' + UI.loading() + "</div>") + UI.card("Programs without internet", '<div data-blocked>' + UI.loading() + "</div>") + "</div>";
    var usage = host.querySelector("[data-usage]"), now = host.querySelector("[data-now]"), blocked = host.querySelector("[data-blocked]");
    function off(p) { return p && last.blocked.some(function (b) { return b.path.toLowerCase() === p.toLowerCase(); }); }
    function action(p) {
      if (!p.path || p.kind === "system" || p.exists === false || !can("run.network.moderate")) return "";
      return off(p.path) ? UI.button("Allow again", 'data-allow="' + esc(p.path) + '"', "btn-sm") : UI.button("Block internet", 'data-block="' + esc(p.path) + '" data-name="' + esc(p.name) + '"', "btn-sm btn-ghost", "lock");
    }
    function draw() {
      var top = Math.max(1, (last.programs[0] || {}).down + (last.programs[0] || {}).up || 1);
      usage.innerHTML = last.error ? UI.errorBox(new Error(last.error)) : last.reading && !last.at ? UI.loading() + '<p class="muted small">Windows takes about ten seconds to add up the traffic.</p>' :
        !last.programs.length ? note("info", "info", "<span>Windows has no traffic to show for this connection.</span>") :
          '<p class="modal-text"><strong>' + esc(UI.formatBytes(last.down)) + "</strong> <span>received</span> · <strong>" + esc(UI.formatBytes(last.up)) + "</strong> <span>sent</span> · <span>on the network</span> " + raw(last.network) + "</p>" +
          UI.table([{ title: "Program" }, { title: "Received", cls: "num" }, { title: "Sent", cls: "num" }, { title: "", cls: "net-share" }, { title: "" }], last.programs.slice(0, usage.all ? 100 : 12).map(function (p) {
            return ['<span class="cell-title" data-no-i18n>' + esc(p.name) + '</span><div class="cell-sub">' + (KIND[p.kind] ? "<span>" + KIND[p.kind] + "</span>" : raw(p.exe)) + (p.exists === false ? " · <span>no longer installed</span>" : "") +
              (off(p.path) ? ' · <span class="text-error">without internet</span>' : "") + "</div>", esc(UI.formatBytes(p.down)), esc(UI.formatBytes(p.up)),
              '<div class="net-bar" aria-hidden="true"><span style="width:' + Math.max(1, Math.round(100 * (p.down + p.up) / top)) + '%"></span></div>', action(p)];
          })) + (last.programs.length > 12 && !usage.all ? '<p class="page-actions">' + UI.button("Show all " + last.programs.length, "data-all", "btn-sm btn-ghost") + "</p>" : "");
      blocked.innerHTML = (last.firewall_off.length ? note("warning", "alert", "<strong>Windows Firewall is off</strong> (" + last.firewall_off.map(function (n) { return "<span>" + n + "</span>"; }).join(", ") + ")<br><span>On these networks a block does nothing: turn the firewall on in Security.</span>") : "") +
        (last.blocked.length ? UI.table([{ title: "Program" }, { title: "" }], last.blocked.map(function (b) {
          return ['<span class="cell-title" data-no-i18n>' + esc(b.name) + '</span><div class="cell-sub cell-mono" data-no-i18n>' + esc(b.path) + "</div>" + (b.exists ? "" : '<div class="cell-sub">The program is no longer there: the rule can be removed.</div>') +
            (b.on ? "" : '<div class="cell-sub text-error">Someone turned the rule off in Windows Firewall.</div>'), can("run.network.moderate") ? UI.button("Allow again", 'data-allow="' + esc(b.path) + '"', "btn-sm") : ""];
        })) : '<p class="modal-text">No program is blocked. A blocked program keeps working, but it neither sends nor receives anything: useful for programs that call home or show advertising.</p>') +
        (can("run.network.moderate") ? '<form class="sp-ask" data-path><label class="grow">A program that is not in the list<input name="path" required placeholder="C:\\Program Files\\…\\program.exe" autocomplete="off" spellcheck="false"></label><button class="btn" type="submit">Block internet</button></form>' : "");
    }
    function load() {
      return API.get("/network/usage?days=" + days).then(function (d) {
        if (d.days !== days) return true;
        last = d;
        draw();
        return d.reading;
      }, function (e) { usage.innerHTML = UI.errorBox(e); return false; });
    }
    function block(p, title) {
      UI.confirm("No internet for " + title, "The program stays installed and opens as before, but Windows Firewall stops everything it sends and receives. You can allow it again from here.", { ok: "Block internet", danger: true }).then(function (ok) {
        if (ok) send("/network/block", { path: p }).then(function (r) { told("This program has no internet now.", r); load(); }, fail);
      });
    }
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-days],[data-block],[data-allow],[data-all]");
      if (!b) return;
      if (b.hasAttribute("data-days")) {
        days = Number(b.getAttribute("data-days"));
        host.querySelectorAll("[data-days]").forEach(function (x) { x.setAttribute("aria-checked", x === b); });
        usage.innerHTML = UI.loading();
        Speed220.follow(usage, 1500, load);
      } else if (b.hasAttribute("data-all")) { usage.all = true; draw(); }
      else if (b.hasAttribute("data-block")) block(b.getAttribute("data-block"), b.getAttribute("data-name"));
      else { busy(b, true); send("/network/allow", { path: b.getAttribute("data-allow") }).then(function (r) { told("This program has internet again.", r); load(); }, function (err) { busy(b, false); fail(err); }); }
    });
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var p = e.target.path.value.trim().replace(/^"|"$/g, "");
      block(p, p.split("\\").pop());
    });
    Speed220.follow(usage, 1500, load);
    Speed220.follow(now, 2000, function () {
      if (document.hidden || !now.offsetParent) return Promise.resolve(true);
      return API.get("/network/now").then(function (d) {
        var rows = d.programs.slice(0, 10);
        now.innerHTML = (d.admin ? '<p class="modal-text"><strong>↓ ' + esc(speed(d.down)) + "</strong> · <strong>↑ " + esc(speed(d.up)) + '</strong></p>' : needsAdmin("As administrator the console also shows how fast each program is going.")) +
          UI.table([{ title: "Program" }].concat(d.admin ? [{ title: "Received", cls: "num" }, { title: "Sent", cls: "num" }] : []).concat([{ title: "Connections", cls: "num" }]), rows.map(function (p) {
            return ['<span class="cell-title" data-no-i18n>' + esc(p.name) + "</span>"].concat(d.admin ? [esc(speed(p.down)), esc(speed(p.up))] : []).concat([String(p.connections)]);
          }), "No program is connected to the internet.") + (d.admin ? '<p class="cell-sub">Part of videos and calls travels in a way that Windows does not count here.</p>' : "");
        return true;
      });
    });
  }

  /* ---------- connection ---------- */
  var ZONE = { home: "Home", provider: "Provider", internet: "Internet" };
  function steps(d) {
    var top = Math.max.apply(null, [20].concat(d.steps.map(function (p) { return p.delay || 0; })));
    return note(d.tone === "ok" ? "info" : d.tone, d.tone === "ok" ? "check" : "alert", "<strong>" + esc(d.text) + "</strong>") + '<ol class="net-path">' + d.steps.map(function (p) {
      return '<li class="' + (p.n === d.step ? "here" : "") + (p.ip ? "" : " quiet") + '"><span class="net-n" data-no-i18n>' + p.n + "</span><div><strong>" + (p.ip ? raw(p.arrived ? d.host : p.name || p.ip) : "<span>Does not answer</span>") + "</strong>" +
        (p.ip && (p.arrived || p.name) ? '<span class="cell-sub cell-mono" data-no-i18n>' + esc(p.ip) + "</span>" : "") + "</div>" + (p.zone && p.ip ? '<span class="badge net-' + p.zone + '">' + ZONE[p.zone] + "</span>" : '<span class="net-none"></span>') +
        '<div class="net-bar" aria-hidden="true"><span style="width:' + (p.ip ? Math.max(2, Math.round(100 * (p.delay || 0) / top)) : 0) + '%"></span></div><span class="num">' + (p.best == null ? "—" : p.best + " ms") + "</span></li>";
    }).join("") + '</ol><p class="muted small">Many routers answer slowly to these questions while they pass the traffic at full speed: a slow step counts only when all the ones after it are slow too.</p>';
  }
  function dns(host) {
    return API.get("/network/dns").then(function (d) {
      if (!d.supported) { host.innerHTML = note("info", "info", "<span>Encrypted DNS needs Windows 11.</span>"); return; }
      var on = d.adapters.length && d.adapters.every(function (a) { return a.encrypted; }), mine = on ? d.adapters[0].v4.service : "", name = (d.services.filter(function (s) { return s.id === mine; })[0] || {}).name;
      host.innerHTML = note(on ? "info" : "", on ? "check" : "info", on ? "<strong>On</strong>" + (name ? ": " + raw(name) : "") + "<br><span>" + (d.adapters[0].v4.strict ? "Names travel only encrypted." : "Names travel encrypted; if the service does not answer, Windows asks in the normal way.") + "</span>" :
        "<strong>Off</strong><br><span>The names of the sites you open can be read and changed by your provider and by whoever runs the Wi-Fi.</span>") +
        (d.adapters.length ? "" : note("warning", "alert", "<span>No connected network adapter was found.</span>")) +
        (d.company ? note("warning", "alert", "<span>This PC belongs to a company: its DNS is needed to find the servers of the company. Ask IT before changing it.</span>") : "") +
        (can("run.network.moderate") ? '<form data-doh><div class="net-choices" role="radiogroup" aria-label="Service">' + d.services.map(function (s, i) {
          return '<label class="net-choice"><input type="radio" name="service" value="' + s.id + '"' + (s.id === (mine || "cloudflare") ? " checked" : "") + "><div><strong data-no-i18n>" + esc(s.name) + "</strong><span>" + esc(s.about) + '</span><small class="cell-mono" data-no-i18n>' + esc(s.servers[0]) + "</small></div></label>";
        }).join("") + '</div><label class="check"><input type="checkbox" name="strict"' + (on && d.adapters[0].v4.strict ? " checked" : "") + '> <span>Only encrypted: without the service no site opens (not for a laptop that uses the Wi-Fi of hotels and trains)</span></label><p class="page-actions">' +
          '<button class="btn btn-primary" type="submit">' + (on ? "Apply" : "Turn on encrypted DNS") + "</button>" + (d.adapters.some(function (a) { return a.v4 && a.v4.servers.length; }) ? UI.button("Use the DNS of the router", "data-doh-off", "btn-ghost") : "") + "</p></form>" : "");
    }, function (e) { host.innerHTML = UI.errorBox(e); });
  }
  function connection(host) {
    host.innerHTML = UI.card("Where does the delay start?", '<p class="modal-text">Follows the way from this PC to a site, router by router, and says whether the delay is at home, at your provider or far away. It takes about six seconds.</p>' +
      '<form class="sp-ask" data-trace><label class="grow">Site or address<input name="host" required value="www.google.com" maxlength="253" autocomplete="off" spellcheck="false"></label><button class="btn btn-primary" type="submit"' + (can("run.network.safe") ? "" : " disabled") + ">" + UI.icon("search") +
      'Follow the way</button></form><div data-steps aria-live="polite"></div>') + UI.card("Encrypted DNS", "<div data-dns>" + UI.loading() + "</div>");
    var out = host.querySelector("[data-steps]"), box = host.querySelector("[data-dns]");
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target, b = f.querySelector("[type=submit]");
      if (f.hasAttribute("data-trace")) {
        busy(b, true);
        out.innerHTML = UI.loading();
        API.post("/network/path", { host: f.host.value.trim() }).then(function (d) { out.innerHTML = steps(d); busy(b, false); }, function (err) { out.innerHTML = UI.errorBox(err); busy(b, false); });
        return;
      }
      var service = f.service.value, strict = f.strict.checked;
      UI.confirm("Turn on encrypted DNS", "The DNS of the connected network changes. The console first checks that this network lets it through and then that the sites are still found: otherwise it puts everything back.", { ok: "Turn on" }).then(function (ok) {
        if (!ok) return;
        busy(b, true);
        send("/network/dns", { service: service, strict: strict }).then(function (r) { told("Encrypted DNS is on.", r); dns(box); }, function (err) { busy(b, false); fail(err); });
      });
    });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-doh-off]");
      if (!b) return;
      UI.confirm("Use the DNS of the router", "The names of the sites are asked again to the servers that the router gives, normally those of your provider.", { ok: "Use the router" }).then(function (ok) {
        if (!ok) return;
        busy(b, true);
        send("/network/dns", { service: "" }).then(function (r) { told("The DNS of the router is back.", r); dns(box); }, function (err) { busy(b, false); fail(err); });
      });
    });
    dns(box);
  }

  /* ---------- at home ---------- */
  var DO = { ping: "Measuring the delay…", down: "Receiving from the other PC…", up: "Sending to the other PC…" }, LINK = { cable: "cable", wifi: "Wi-Fi", other: "other connection" };
  function lan(host) {
    var measuring = false;
    host.innerHTML = '<p class="modal-text">Measures the network of the house without the internet: cables, router and Wi-Fi. The console must be open on both PCs, version 2.21 or later.</p><div class="net-two"><section><h3><span data-no-i18n>1</span> · <span>On one PC</span></h3><div data-wait></div></section>' +
      '<section><h3><span data-no-i18n>2</span> · <span>On the other PC</span></h3><form class="sp-ask" data-lan><label>Address<input name="address" required inputmode="decimal" placeholder="192.168.1.20" autocomplete="off" size="14"></label><label>Code<input name="code" required inputmode="numeric" maxlength="11" autocomplete="off" size="9"></label>' +
      '<button class="btn btn-primary" type="submit">Measure</button></form><div data-result aria-live="polite"></div></section></div>';
    var wait = host.querySelector("[data-wait]"), result = host.querySelector("[data-result]"), button = host.querySelector("[type=submit]");
    function draw(d) {
      var w = d.waiting, m = d.measure;
      var html = w.active ? '<p>Write these on the other PC:</p><dl class="net-code"><dt>Address</dt><dd data-no-i18n>' + d.addresses.map(esc).join("<br>") + "</dd><dt>Code</dt><dd data-no-i18n>" + esc(w.code.slice(0, 4) + " " + w.code.slice(4)) + "</dd></dl>" +
        '<p class="cell-sub"><span>' + esc("Waiting for " + Math.ceil(w.left / 60) + " more minutes") + "</span>" + (w.tests ? " · <span>" + esc(w.tests + " measure(s) made") + "</span>" : "") + "</p>" + UI.button("Stop waiting", "data-lan-stop", "btn-sm", "x") :
        (w.why ? note("warning", "info", "<span>" + esc(w.why) + "</span>") : "") + '<p class="cell-sub">Opens one port for ten minutes, only to the PCs of your network and only if Windows says it is a private network.</p>' +
        (!d.admin ? needsAdmin("Opening the port needs the console as administrator.") : can("run.network.moderate") ? UI.button("Wait for the other PC", "data-lan-wait", "", "play") : "");
      if (wait.innerHTML !== html) wait.innerHTML = html;
      busy(button, m.active);
      if (m.active) result.innerHTML = '<p class="net-doing">' + UI.loading() + "<span>" + DO[m.step] + "</span></p>";
      else if (m.error) result.innerHTML = note("error", "alert", "<span>" + esc(m.error) + "</span>");
      else if (m.result) {
        var r = m.result;
        result.innerHTML = note(r.verdict.tone === "ok" ? "info" : r.verdict.tone, r.verdict.tone === "ok" ? "check" : "alert", "<strong>" + esc(r.verdict.text) + "</strong>") +
          UI.definition([["Other PC", raw(r.name)], ["From there to here", esc(mbit(r.down))], ["From here to there", esc(mbit(r.up))], ["Delay", r.ms == null ? "—" : esc(r.ms.toLocaleString(I18N.locale()) + " ms")],
            ["This PC", "<span>" + LINK[r.here.kind] + "</span>" + (r.here.mbps ? " · " + r.here.mbps + " Mbit/s" : "")], ["The other PC", "<span>" + LINK[r.there.kind] + "</span>" + (r.there.mbps ? " · " + r.there.mbps + " Mbit/s" : "")]]);
      }
      return m.active || w.active;
    }
    function load() { return API.get("/network/lan-speed").then(function (d) { measuring = draw(d); return measuring; }, function (e) { wait.innerHTML = UI.errorBox(e); return false; }); }
    function watch() { Speed220.follow(host, 1500, load); }
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      busy(button, true);
      API.post("/network/lan-speed", { address: e.target.address.value.trim(), code: e.target.code.value }).then(watch, function (err) { busy(button, false); fail(err); });
    });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-lan-wait],[data-lan-stop]");
      if (!b) return;
      busy(b, true);
      (b.hasAttribute("data-lan-wait") ? send("/network/lan-speed/wait") : API.post("/network/lan-speed/stop", {})).then(function (r) { if (r.preview) UI.toast("Preview mode: nothing was changed.", "info"); watch(); }, function (err) { busy(b, false); fail(err); });
    });
    watch();
  }
  function wake(host) {
    var view = null;
    host.innerHTML = '<p class="modal-text">Sends the signal that turns on a PC that is off or asleep. It must be on this network, better with a cable, and set to accept it.</p><div data-wake-state aria-live="polite"></div><div class="net-two"><section><h3>The PCs of your network</h3><div data-wake-list>' + UI.loading() + "</div>" +
      '<form class="sp-ask" data-mac><label class="grow">Hardware address (MAC) of another PC<input name="mac" required maxlength="24" placeholder="1C-69-7A-12-34-56" autocomplete="off" spellcheck="false"></label><button class="btn" type="submit">Turn it on</button></form></section><section><h3>Can this PC be turned on like this?</h3><div data-wake-this>' + UI.loading() + "</div></section></div>";
    var state = host.querySelector("[data-wake-state]"), list = host.querySelector("[data-wake-list]"), own = host.querySelector("[data-wake-this]");
    function load() {
      return API.get("/network/wake").then(function (d) {
        var s = d.state, first = !view;
        view = d;
        state.innerHTML = !s.mac ? "" : s.active ? note("", "power", "<strong>Signal sent</strong> " + raw(s.name || s.mac) + "<br><span>" + esc("Waiting for it to answer (" + s.seconds + " s)") + "</span>") :
          !s.ip ? note("info", "check", "<strong>Signal sent</strong> " + raw(s.mac)) : s.answered ? note("info", "check", "<strong>It is on</strong> " + raw(s.name || s.ip) + "<br><span>" + esc("It answered after " + s.seconds + " s") + "</span>") :
            note("warning", "alert", "<strong>It did not answer</strong> " + raw(s.name || s.ip) + "<br><span>Check that Wake on LAN is on in its BIOS and in its network card. Some PCs are on but do not answer.</span>");
        if (first) list.innerHTML = d.devices.length ? UI.table([{ title: "Device" }, { title: "Address" }, { title: "" }], d.devices.map(function (x, i) {
          return ['<span class="cell-title" data-no-i18n>' + esc(x.name || x.mac) + '</span><div class="cell-sub">' + (x.type ? "<span>" + esc(x.type) + "</span>" : "") + (x.off ? " · <span>not seen in the last scan</span>" : "") + "</div>",
            '<span class="cell-mono" data-no-i18n>' + esc(x.ip) + "<br>" + esc(x.mac) + "</span>", UI.button("Turn it on", 'data-wake="' + i + '"', "btn-sm", "power")];
        })) : note("", "info", '<span>No PC is known yet: scan the network once while they are on.</span> <a href="#/netscan">Network scanner</a>');
        return s.active;
      }, function (e) { list.innerHTML = UI.errorBox(e); return false; });
    }
    function me() {
      return API.get("/network/wake/this").then(function (d) {
        own.innerHTML = UI.table([{ title: "Network card" }, { title: "Hardware address" }, { title: "" }], d.adapters.map(function (a) {
          return ['<span class="cell-title" data-no-i18n>' + esc(a.name) + '</span><div class="cell-sub" data-no-i18n>' + esc(a.description) + "</div>", '<span class="cell-mono" data-no-i18n>' + esc(a.mac) + "</span>",
            a.unknown ? '<span class="cell-sub">' + (d.admin ? "It does not support it" : "Known only as administrator") + "</span>" : !a.possible ? '<span class="cell-sub">It does not support it</span>' :
              '<label class="sp-switch"><span>' + (a.ready ? "Yes" : "No") + '</span><span class="switch"><input type="checkbox" data-wake-me="' + esc(a.name) + '" aria-label="Turn on from the network"' + (a.ready ? " checked" : "") + (can("run.network.moderate") ? "" : " disabled") + "><span></span></span></label>"];
        }), "No network card was found.") + (d.fast ? note("", "info", "<span>Fast startup is on: many PCs then wake from sleep but not when they are shut down.</span>") : "") +
          '<p class="muted small">In the BIOS the item is called Wake on LAN, or Power on by PCI-E.</p>';
      }, function (e) { own.innerHTML = UI.errorBox(e); });
    }
    function start(b, body) { busy(b, true); API.post("/network/wake", body).then(function () { busy(b, false); Speed220.follow(host, 2000, load); }, function (err) { busy(b, false); fail(err); }); }
    host.addEventListener("submit", function (e) { e.preventDefault(); start(e.target.querySelector("[type=submit]"), { mac: e.target.mac.value.trim() }); });
    host.addEventListener("click", function (e) {
      var b = e.target.closest("[data-wake]"), x = b && view.devices[Number(b.getAttribute("data-wake"))];
      if (x) start(b, { mac: x.mac, ip: x.ip, name: x.name });
    });
    host.addEventListener("change", function (e) {
      var i = e.target.closest("[data-wake-me]");
      if (!i) return;
      var on = i.checked;
      UI.confirm(on ? "Let the network turn on this PC" : "Do not let the network turn on this PC", "The setting of the network card changes and the connection drops for a few seconds.", { ok: on ? "Turn on" : "Turn off" }).then(function (ok) {
        if (!ok) { i.checked = !on; return; }
        busy(i, true);
        send("/network/wake/this", { name: i.getAttribute("data-wake-me"), on: on }).then(function (r) { told("Network card changed.", r); me(); }, function (err) { fail(err); me(); });
      });
    });
    Speed220.follow(host, 2000, load);
    me();
  }
  function wifi(host) {
    API.get("/network/wifi-card").then(function (d) {
      var usable = d.networks.filter(function (n) { return n.shareable; });
      host.innerHTML = '<p class="modal-text">Guests point the camera of the phone at the code and are connected, without the password being dictated.</p>' + (!usable.length ? note("", "info", "<span>This PC has no saved Wi-Fi network to share.</span>") :
        !can("run.network.moderate") ? note("", "info", "<span>Your role does not show the passwords of the Wi-Fi.</span>") : '<form class="sp-ask" data-wifi><label class="grow">Network<select name="profile" data-no-i18n>' + usable.map(function (n) {
          return '<option value="' + esc(n.profile) + '">' + esc(n.ssid + " · " + n.security) + "</option>"; }).join("") + '</select></label><button class="btn btn-primary" type="submit">Show the code</button></form><p class="cell-sub">Better a guest network, if your router has one: guests do not see your PCs.</p>');
    }, function (e) { host.innerHTML = note("info", "info", "<span>" + esc(e.message) + "</span>"); });
    host.addEventListener("submit", function (e) {
      e.preventDefault();
      var b = e.target.querySelector("[type=submit]");
      busy(b, true);
      API.post("/network/wifi-card", { profile: e.target.profile.value }).then(function (c) {
        busy(b, false);
        UI.modal("Wi-Fi for the guests", '<div class="net-card"><div class="net-qr" role="img" aria-label="Code to connect to the Wi-Fi">' + c.svg + "</div><h2 data-no-i18n>" + esc(c.ssid) + "</h2>" +
          (c.password ? '<p><span>Password</span> <strong class="cell-mono" data-no-i18n>' + esc(c.password) + "</strong></p>" : "<p>No password</p>") + "<p>Point the camera of the phone at the code.</p></div>",
          [{ label: "Close", cls: "btn-ghost" }, { label: "Print", cls: "btn-primary", value: function () { return "print"; } }]).then(function (v) {
          if (v !== "print") return;
          var paper = document.createElement("div");
          paper.className = "net-paper";
          paper.innerHTML = '<div class="net-card"><div class="net-qr">' + c.svg + "</div><h1>" + esc(c.ssid) + "</h1>" + (c.password ? "<p><span>Password</span> <strong>" + esc(c.password) + "</strong></p>" : "") + "<p>Point the camera of the phone at the code.</p></div>";
          document.body.appendChild(paper);
          document.body.classList.add("printing-card");
          setTimeout(function () { window.print(); document.body.classList.remove("printing-card"); paper.remove(); }, 60);  // after the texts are translated
        });
      }, function (err) { busy(b, false); fail(err); });
    });
  }
  function home(host) {
    host.innerHTML = UI.card("Speed between two PCs of the house", "<div data-lan-box></div>") + UI.card("Wi-Fi for the guests", "<div data-wifi-box>" + UI.loading() + "</div>") + UI.card("Turn on another PC", "<div data-wake-box></div>");
    lan(host.querySelector("[data-lan-box]"));
    if (!window.Auth || !Auth.canSee || Auth.canSee("netscan")) wake(host.querySelector("[data-wake-box]")); else host.querySelector("[data-wake-box]").closest(".card").remove();
    wifi(host.querySelector("[data-wifi-box]"));
  }

  window.Net221 = {
    TABS: [{ id: "programs", label: "Programs", icon: "apps" }, { id: "connection", label: "Connection", icon: "globe" }, { id: "home", label: "At home", icon: "home" }],
    html: ["programs", "connection", "home"].map(function (t) { return '<div class="sp-tab" data-tab-group="' + t + '" data-net="' + t + '"></div>'; }).join("") +
      '<div class="sp-tab" data-tab-group="connection" data-plus-host></div>',  // the step-by-step check of 2.12 (plus212.js)
    render: function (el) {
      [["programs", programs], ["connection", connection], ["home", home]].forEach(function (t) {
        var host = el.querySelector('[data-net="' + t[0] + '"]');
        Speed220.whenSeen(host, function () { t[1](host); });
      });
    }
  };
})();
