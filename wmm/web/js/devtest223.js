/* 2.23, Hardware › Try the devices: screen, keyboard, speakers, microphone, webcam, mouse and touch. Everything happens in
   this page: sound and pictures are never sent to the agent, and stop when the test is closed. What you answer is kept in this
   browser, to copy it when you sell the PC or ask for a repair. */
(function () {
  "use strict";
  var esc = UI.esc;
  function note(tone, icon, text) { return '<div class="callout ' + (tone ? "callout-" + tone : "") + '">' + UI.icon(icon) + "<div>" + text + "</div></div>"; }
  var WHY = { NotAllowedError: "The browser has no permission: choose Allow next to the address of this page, then try again. If it is already allowed look in Settings › Privacy of Windows.",
    NotFoundError: "No device was found: connect it, or look for it in the components of this page.", NotReadableError: "Another program is using it: close it, then try again." };
  function why(e) { return note("warning", "alert", esc(WHY[e && e.name] || "The device cannot be read: " + ((e && e.message) || e))); }
  function media(what) { return navigator.mediaDevices && navigator.mediaDevices.getUserMedia ? navigator.mediaDevices.getUserMedia(what) : Promise.reject(new Error("this browser has no access to devices")); }

  /* ---------- screen ---------- */
  var COLORS = [["#fff", "White"], ["#000", "Black"], ["#f00", "Red"], ["#0f0", "Green"], ["#00f", "Blue"], ["#808080", "Gray"], ["linear-gradient(90deg,#000,#fff)", "From black to white"],
    ["repeating-linear-gradient(0deg,#fff 0 1px,transparent 1px 40px),repeating-linear-gradient(90deg,#fff 0 1px,transparent 1px 40px),#000", "Grid"]];
  function screen(box, onEnd) {
    box.innerHTML = '<p class="modal-text">The whole screen shows one color at a time. Look for dots that stay dark or lit, stains and lines. On the gradient there must be no steps, on the grid the lines must be straight.</p>' + UI.button("Show the colors", "data-go", "btn-primary", "monitor");
    var over = null, i = 0;
    function paint() { over.style.background = COLORS[i][0]; over.querySelector("span").textContent = I18N.t(COLORS[i][1]); over.classList.toggle("light", i === 0 || i === 3); }
    function close() {
      if (!over) return;
      document.removeEventListener("keydown", key, true);
      document.removeEventListener("fullscreenchange", left);
      if (document.fullscreenElement) document.exitFullscreen();
      over.remove();
      over = null;
      var b = box.querySelector("[data-go]");
      if (b) b.focus();
    }
    function left() { if (!document.fullscreenElement) close(); }
    function next(step) { i += step; if (i >= COLORS.length) { close(); return; } i = Math.max(0, i); paint(); }
    function key(e) { e.preventDefault(); e.stopPropagation(); if (e.key === "Escape") close(); else next(e.key === "ArrowLeft" ? -1 : 1); }
    box.querySelector("[data-go]").addEventListener("click", function () {
      i = 0;
      over = document.createElement("div");
      over.className = "dt-screen";
      over.setAttribute("role", "dialog");
      over.setAttribute("aria-label", "Test of the screen");
      over.innerHTML = '<p><span></span><small>Click or press a key for the next one, Esc to stop.</small></p>';
      document.body.appendChild(over);
      paint();
      over.addEventListener("click", function () { next(1); });
      document.addEventListener("keydown", key, true);
      if (over.requestFullscreen) over.requestFullscreen().then(function () { document.addEventListener("fullscreenchange", left); }, function () { /* the window is enough */ });
    });
    onEnd(close);
  }

  /* ---------- keyboard ---------- */
  var ROWS = [["Escape:Esc", "", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12"],
    ["Backquote:`", "Digit1:1", "Digit2:2", "Digit3:3", "Digit4:4", "Digit5:5", "Digit6:6", "Digit7:7", "Digit8:8", "Digit9:9", "Digit0:0", "Minus:-", "Equal:=", "Backspace:⌫:2"],
    ["Tab:Tab:1.5", "KeyQ:Q", "KeyW:W", "KeyE:E", "KeyR:R", "KeyT:T", "KeyY:Y", "KeyU:U", "KeyI:I", "KeyO:O", "KeyP:P", "BracketLeft:[", "BracketRight:]", "Enter:↵:1.5"],
    ["CapsLock:Caps:1.7", "KeyA:A", "KeyS:S", "KeyD:D", "KeyF:F", "KeyG:G", "KeyH:H", "KeyJ:J", "KeyK:K", "KeyL:L", "Semicolon:;", "Quote:'", "Backslash:\\:1.3"],
    ["ShiftLeft:Shift:1.3", "IntlBackslash:<", "KeyZ:Z", "KeyX:X", "KeyC:C", "KeyV:V", "KeyB:B", "KeyN:N", "KeyM:M", "Comma:,", "Period:.", "Slash:/", "ShiftRight:Shift:2.7"],
    ["ControlLeft:Ctrl:1.4", "AltLeft:Alt:1.4", "Space: :7", "AltRight:Alt Gr:1.4", "ControlRight:Ctrl:1.4", "ArrowLeft:←", "ArrowUp:↑", "ArrowDown:↓", "ArrowRight:→"]];
  function keyboard(box, onEnd) {
    box.innerHTML = '<p class="modal-text">Press every key: it lights up when it works. The keys Windows, Fn and Print Screen are not seen by a page, and some keyboards do not have all of these.</p><div class="dt-keys" tabindex="0" role="group" aria-label="Keys to press" data-no-i18n>' + ROWS.map(function (r) {
      return "<div>" + r.map(function (k) { var p = k.split(":"); return k ? '<kbd data-code="' + esc(p[0]) + '" style="flex-grow:' + (p[2] || 1) + '">' + esc(p[1] || p[0]) + "</kbd>" : "<i></i>"; }).join("") + "</div>"; }).join("") +
      '</div><p class="dt-count" aria-live="polite"></p><p class="cell-sub">To leave the keyboard to the page again press Esc twice.</p>';
    var keys = box.querySelector(".dt-keys"), count = box.querySelector(".dt-count"), all = keys.querySelectorAll("kbd").length, escapes = 0;
    function tell() { var n = keys.querySelectorAll(".hit").length; count.textContent = n + " of " + all + " keys"; }
    function down(e) {
      if (document.activeElement !== keys) return;
      e.preventDefault();
      e.stopPropagation();
      escapes = e.code === "Escape" && !e.repeat ? escapes + 1 : 0;
      var k = keys.querySelector('[data-code="' + e.code + '"]');
      if (k) k.classList.add("hit", "now");
      tell();
      if (escapes > 1) { keys.blur(); escapes = 0; }
    }
    function up(e) {
      var k = keys.querySelector('[data-code="' + e.code + '"]');
      if (k) k.classList.remove("now");
      if (document.activeElement === keys) { e.preventDefault(); e.stopPropagation(); }
    }
    document.addEventListener("keydown", down, true);
    document.addEventListener("keyup", up, true);
    onEnd(function () { document.removeEventListener("keydown", down, true); document.removeEventListener("keyup", up, true); });
    // The letters of the real keyboard (Italian, German…), where the browser knows them.
    if (navigator.keyboard && navigator.keyboard.getLayoutMap) navigator.keyboard.getLayoutMap().then(function (m) {
      keys.querySelectorAll("kbd").forEach(function (k) { var l = m.get(k.getAttribute("data-code")); if (l) k.textContent = l.toUpperCase(); });
    }, function () {});
    tell();
    keys.focus();
  }

  /* ---------- speakers ---------- */
  function speakers(box, onEnd) {
    var audio = null;
    box.innerHTML = '<p class="modal-text">Turn the volume down a little, then listen: the sound must come only from the side you choose, clean, without crackling.</p><div class="page-actions">' + UI.button("Left", 'data-side="-1"', "", "speaker") + UI.button("Right", 'data-side="1"', "", "speaker") +
      UI.button("Both", 'data-side="0"', "", "speaker") + UI.button("From low to high", "data-sweep", "", "activity") + '</div><p class="cell-sub" data-out aria-live="polite"></p>';
    function tone(side, sweep, b) {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      audio.resume();
      var o = audio.createOscillator(), g = audio.createGain(), p = audio.createStereoPanner(), t = audio.currentTime, long = sweep ? 6 : 1.4;
      o.frequency.setValueAtTime(sweep ? 60 : 440, t);
      if (sweep) o.frequency.exponentialRampToValueAtTime(12000, t + long);
      p.pan.value = side;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.18, t + 0.05);
      g.gain.setValueAtTime(0.18, t + long - 0.1);
      g.gain.linearRampToValueAtTime(0, t + long);
      o.connect(p); p.connect(g); g.connect(audio.destination);
      o.start(t); o.stop(t + long);
      b.classList.add("playing");
      box.querySelector("[data-out]").textContent = "Playing…";
      o.onended = function () { b.classList.remove("playing"); if (!box.querySelector(".playing")) { var out = box.querySelector("[data-out]"); if (out) out.textContent = ""; } };
    }
    function click(e) {
      var b = e.target.closest("[data-side],[data-sweep]");
      if (b) tone(Number(b.getAttribute("data-side") || 0), b.hasAttribute("data-sweep"), b);
    }
    box.addEventListener("click", click);
    onEnd(function () { box.removeEventListener("click", click); if (audio) audio.close(); });
  }

  /* ---------- microphone and webcam ---------- */
  function devices(kind, box, current, use) {
    navigator.mediaDevices.enumerateDevices().then(function (list) {
      var found = list.filter(function (d) { return d.kind === kind && d.deviceId; }), sel = box.querySelector("select");
      if (!sel) return;
      sel.innerHTML = found.map(function (d) { return '<option value="' + esc(d.deviceId) + '"' + (d.deviceId === current ? " selected" : "") + ">" + esc(d.label || "Device") + "</option>"; }).join("");
      sel.closest("label").hidden = found.length < 2;
      sel.onchange = function () { use(sel.value); };
    }, function () {});
  }
  function microphone(box, onEnd) {
    var stream = null, audio = null, over = false, frame = 0, url = "";
    box.innerHTML = '<p class="modal-text">Speak: the bar must move. Then record five seconds and listen to yourself. The recording stays in this page and disappears when you close the test.</p><div data-body>' + UI.loading("The browser asks for your permission…") + "</div>";
    var body = box.querySelector("[data-body]");
    function stop() { cancelAnimationFrame(frame); if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); if (audio) audio.close(); stream = audio = null; }
    function open(id) {
      stop();
      media({ audio: id ? { deviceId: { exact: id } } : true }).then(function (s) {
        if (over) { s.getTracks().forEach(function (t) { t.stop(); }); return; }
        stream = s;
        body.innerHTML = '<label class="dt-pick" hidden>Microphone<select data-no-i18n></select></label><div class="dt-level" role="meter" aria-label="Level of the sound" aria-valuemin="0" aria-valuemax="100"><span></span></div>' +
          '<div class="page-actions">' + UI.button("Record five seconds", "data-rec", "btn-primary", "mic") + '</div><audio controls hidden></audio>';
        audio = new (window.AudioContext || window.webkitAudioContext)();
        var node = audio.createAnalyser(), data = new Uint8Array(512), bar = body.querySelector(".dt-level"), said = -1;
        node.fftSize = 1024;
        audio.createMediaStreamSource(s).connect(node);
        (function look() {
          if (!stream || !document.body.contains(bar)) return;
          node.getByteTimeDomainData(data);
          var top = 0;
          data.forEach(function (v) { top = Math.max(top, Math.abs(v - 128)); });
          var level = Math.min(100, Math.round(top / 1.28));
          bar.firstChild.style.width = level + "%";
          if (Math.abs(level - said) > 4) { said = level; bar.setAttribute("aria-valuenow", level); }
          frame = requestAnimationFrame(look);
        })();
        devices("audioinput", body, s.getAudioTracks()[0].getSettings().deviceId, open);
      }, function (e) { if (!over) body.innerHTML = why(e) + UI.button("Try again", "data-retry", "btn-sm"); });
    }
    function click(e) {
      if (e.target.closest("[data-retry]")) { body.innerHTML = UI.loading(); open(); return; }
      var b = e.target.closest("[data-rec]");
      if (!b || !stream || !window.MediaRecorder) return;
      var rec = new MediaRecorder(stream), parts = [], left = 5;
      b.disabled = true;
      b.lastChild.textContent = "Recording: 5";
      var tick = setInterval(function () { left -= 1; if (left > 0) b.lastChild.textContent = "Recording: " + left; }, 1000);
      rec.ondataavailable = function (x) { parts.push(x.data); };
      rec.onstop = function () {
        clearInterval(tick);
        if (over || !document.body.contains(b)) return;
        b.disabled = false;
        b.lastChild.textContent = "Record five seconds";
        if (url) URL.revokeObjectURL(url);
        url = URL.createObjectURL(new Blob(parts, { type: rec.mimeType }));
        var player = body.querySelector("audio");
        player.src = url;
        player.hidden = false;
        player.play().catch(function () { /* the person presses play */ });
      };
      rec.start();
      setTimeout(function () { if (rec.state !== "inactive") rec.stop(); }, 5000);
    }
    box.addEventListener("click", click);
    onEnd(function () { over = true; box.removeEventListener("click", click); stop(); if (url) URL.revokeObjectURL(url); });
    open();
  }
  function webcam(box, onEnd) {
    var stream = null, over = false;
    box.innerHTML = '<p class="modal-text">You must see yourself, sharp and without stains. The picture stays in this page: nothing is recorded or sent.</p><div data-body>' + UI.loading("The browser asks for your permission…") + "</div>";
    var body = box.querySelector("[data-body]");
    function stop() { if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    function open(id) {
      stop();
      media({ video: id ? { deviceId: { exact: id } } : { width: { ideal: 1920 } } }).then(function (s) {
        if (over) { s.getTracks().forEach(function (t) { t.stop(); }); return; }
        stream = s;
        body.innerHTML = '<label class="dt-pick" hidden>Webcam<select data-no-i18n></select></label><video class="dt-video" autoplay playsinline muted aria-label="What the webcam sees"></video><p class="cell-sub" data-size data-no-i18n></p>';
        var v = body.querySelector("video"), set = s.getVideoTracks()[0].getSettings();
        v.srcObject = s;
        v.onloadedmetadata = function () { var p = body.querySelector("[data-size]"); if (p) p.textContent = v.videoWidth + " × " + v.videoHeight + (set.frameRate ? " · " + Math.round(set.frameRate) + " fps" : ""); };
        devices("videoinput", body, set.deviceId, open);
      }, function (e) { if (!over) body.innerHTML = why(e) + UI.button("Try again", "data-retry", "btn-sm"); });
    }
    function click(e) { if (e.target.closest("[data-retry]")) { body.innerHTML = UI.loading(); open(); } }
    box.addEventListener("click", click);
    onEnd(function () { over = true; box.removeEventListener("click", click); stop(); });
    open();
  }

  /* ---------- mouse and touch ---------- */
  var MOUSE = [["b0", "Left button"], ["b1", "Wheel pressed"], ["b2", "Right button"], ["up", "Wheel up"], ["down", "Wheel down"], ["double", "Double click"], ["touch", "Touch"]];
  function mouse(box) {
    box.innerHTML = '<p class="modal-text">Use every button and the wheel inside the area; on a touch screen draw with a finger up to the edges. The line must not break.</p><div class="dt-mouse" tabindex="0"><canvas></canvas></div><div class="care-chips">' + MOUSE.map(function (m) { return '<span class="badge" data-m="' + m[0] + '">' + m[1] + "</span>"; }).join("") + "</div>";
    var area = box.querySelector(".dt-mouse"), c = area.querySelector("canvas"), last = {};
    function hit(id) { var b = box.querySelector('[data-m="' + id + '"]'); if (b) b.className = "badge badge-status-ok"; }
    c.width = area.clientWidth || 600;
    c.height = area.clientHeight || 220;
    var pen = c.getContext("2d");
    pen.lineWidth = 3;
    pen.lineCap = "round";
    pen.strokeStyle = getComputedStyle(area).color;
    area.addEventListener("pointerdown", function (e) { e.preventDefault(); area.focus(); if (e.pointerType === "touch" || e.pointerType === "pen") hit("touch"); else hit("b" + e.button); last[e.pointerId] = [e.offsetX, e.offsetY]; c.setPointerCapture(e.pointerId); });
    area.addEventListener("pointermove", function (e) {
      var p = last[e.pointerId];
      if (!p) return;
      var x = e.offsetX, y = e.offsetY;
      pen.beginPath(); pen.moveTo(p[0], p[1]); pen.lineTo(x, y); pen.stroke();
      last[e.pointerId] = [x, y];
    });
    ["pointerup", "pointercancel"].forEach(function (n) { area.addEventListener(n, function (e) { delete last[e.pointerId]; }); });
    area.addEventListener("wheel", function (e) { e.preventDefault(); hit(e.deltaY < 0 ? "up" : "down"); }, { passive: false });
    area.addEventListener("dblclick", function () { hit("double"); });
    area.addEventListener("contextmenu", function (e) { e.preventDefault(); });
    area.addEventListener("auxclick", function (e) { e.preventDefault(); });
  }

  /* ---------- the list ---------- */
  var TESTS = [["screen", "Screen", "monitor", "Dots that do not work, stains, colors", screen], ["keyboard", "Keyboard", "keyboard", "Every key, one by one", keyboard], ["speakers", "Speakers and headphones", "speaker", "Left, right, low and high sounds", speakers],
    ["microphone", "Microphone", "mic", "Level, recording and playback", microphone], ["webcam", "Webcam", "camera", "What it sees, and how sharp it is", webcam], ["mouse", "Mouse and touch", "mouse", "Buttons, wheel, double click, finger", mouse]];
  function render(host, App) {
    var ends = [], open = "";
    function results() { return Components.store("deviceTests") || {}; }
    function end() { ends.splice(0).forEach(function (f) { f(); }); }
    function state(id) {
      var r = results()[id];
      return r ? '<span class="badge badge-status-' + (r.ok ? "ok" : "error") + '">' + (r.ok ? "Works" : "Has a problem") + '</span> <span class="cell-sub">' + esc(UI.formatDate(r.at, false)) + "</span>" : '<span class="cell-sub">Not tried yet</span>';
    }
    function head() {
      var r = results(), n = TESTS.filter(function (t) { return r[t[0]]; }).length;
      host.querySelector("[data-sum]").textContent = n + " of " + TESTS.length + " tried";
      host.querySelector("[data-copy]").disabled = !n;
      TESTS.forEach(function (t) { host.querySelector('[data-state="' + t[0] + '"]').innerHTML = state(t[0]); });
    }
    host.innerHTML = UI.card("Try the devices", '<p class="modal-text">Useful before buying or selling a used PC, after a repair, or when a call does not work. The tests use the devices of the PC where you see this page.</p><ul class="hp-list dt-list">' + TESTS.map(function (t) {
      return '<li><div class="hp-head">' + UI.icon(t[2]) + '<div class="grow"><strong>' + t[1] + '</strong><div class="cell-sub">' + t[3] + '</div></div><span data-state="' + t[0] + '"></span>' + UI.button("Try", 'data-test="' + t[0] + '" aria-expanded="false" aria-label="Try: ' + t[1] + '"', "btn-sm") + '</div><div class="dt-box" data-box="' + t[0] + '" hidden></div></li>';
    }).join("") + "</ul>", '<span class="muted small" data-sum></span>' + UI.button("Copy the results", "data-copy", "btn-sm", "copy"));
    head();
    function show(id) {
      end();
      if (open) {
        var old = host.querySelector('[data-box="' + open + '"]'), was = host.querySelector('[data-test="' + open + '"]');
        old.hidden = true; old.innerHTML = "";
        was.setAttribute("aria-expanded", "false"); was.lastChild.textContent = "Try";
      }
      open = open === id ? "" : id;
      if (!open) return;
      var box = host.querySelector('[data-box="' + id + '"]'), b = host.querySelector('[data-test="' + id + '"]'), test = TESTS.filter(function (t) { return t[0] === id; })[0];
      b.setAttribute("aria-expanded", "true"); b.lastChild.textContent = "Close";
      box.hidden = false;
      box.innerHTML = '<div data-inner></div><div class="dt-answer"><span>How did it go?</span>' + UI.button("It works", "data-ok=\"1\"", "btn-sm", "check") + UI.button("There is a problem", "data-ok=\"0\"", "btn-sm", "alert") + "</div>";
      test[4](box.firstChild, function (f) { ends.push(f); });
    }
    host.addEventListener("click", function (e) {
      var t = e.target.closest("[data-test]"), a = e.target.closest("[data-ok]");
      if (t) show(t.getAttribute("data-test"));
      else if (a && open) {
        var r = results(), id = open;
        r[id] = { ok: a.getAttribute("data-ok") === "1", at: new Date().toISOString() };
        Components.store("deviceTests", r);
        show(id);
        head();
        host.querySelector('[data-test="' + id + '"]').focus();
      } else if (e.target.closest("[data-copy]")) {
        var all = results(), tr = I18N.t;
        App.copyText(TESTS.filter(function (x) { return all[x[0]]; }).map(function (x) { return tr(x[1]) + ": " + tr(all[x[0]].ok ? "Works" : "Has a problem") + " (" + UI.formatDate(all[x[0]].at, false) + ")"; }).join("\n"), "Results");
      }
    });
    App.onLeave(end);
  }

  window.Devices223 = { TAB: { id: "try", label: "Try the devices", icon: "check" }, html: '<div class="sp-tab" data-tab-group="try" data-devices></div>', render: function (el, App) {
    var host = el.querySelector("[data-devices]");
    Speed220.whenSeen(host, function () { render(host, App); });
  } };
})();
