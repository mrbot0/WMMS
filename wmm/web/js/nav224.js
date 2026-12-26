/* 2.24: finding the way. A shorter menu (the pages opened rarely wait under "More"), what is running in one line on every page
   with the time left, and two pages side by side. The search is in search224.js. */
(function () {
  "use strict";
  var esc = UI.esc, store = Components.store;
  // This window is the page beside another one (an iframe of the same console): no menu, no tour, nothing written as "last page".
  var PANE = document.documentElement.classList.contains("pane");

  /* ---------- the menu ---------- */
  var RARE = ["events", "registry", "activity", "playbooks", "fleet", "enterprise", "scripts", "reports", "users"];
  function rare() { var mine = store("navRare"); return Array.isArray(mine) ? mine : RARE; }
  function choose() {
    var hidden = rare(), pages = Hubs.CATEGORIES.map(function (c) {
      return [c.title, c.pages.filter(function (p) { return Auth.canSee(p[0]) && ["dashboard", "settings"].indexOf(p[0]) < 0; })];
    });
    var body = '<p class="modal-text">A tick keeps the page in the menu. The others wait under More, and the search always finds them.</p><div class="nav-choice">' +
      pages.map(function (g) {
        return "<fieldset><legend>" + esc(g[0]) + "</legend>" + g[1].map(function (p) {
          return '<label class="check"><input type="checkbox" value="' + p[0] + '"' + (hidden.indexOf(p[0]) < 0 ? " checked" : "") + '><span class="check-text">' + esc(p[1]) + "</span></label>";
        }).join("") + "</fieldset>";
      }).join("") + "</div>";
    return UI.modal("Pages of the menu", body, [{ label: "Cancel", cls: "btn-ghost" }, { label: "As it was", value: function () { return "reset"; } },
      { label: "Save", cls: "btn-primary", value: function (w) {
        return Array.prototype.filter.call(w.querySelectorAll(".nav-choice input"), function (i) { return !i.checked; }).map(function (i) { return i.value; });
      } }]).then(function (v) {
      if (!v) return;
      store("navRare", v === "reset" ? null : v);
      App.renderNav();
      UI.toast("The menu has changed.", "ok");
    });
  }

  /* ---------- what is running, on every page ---------- */
  var ICON = { run: "play", scan: "search", list: "apps", move: "folder", stress: "gauge" }, before = [], ended = null;
  function timeLeft(s) {
    if (s == null) return "";
    if (s < 50) return "less than a minute left";
    var m = Math.max(1, Math.round(s / 60));
    return m < 60 ? "about " + m + " min left" : "about " + Math.floor(m / 60) + " h " + (m % 60) + " min left";
  }
  function name(p) {
    if (p.kind !== "run") return p.title;
    if (p.title === "restore_point") return "Creating a restore point";
    var a = p.title && App.action(p.title);
    return a ? a.title : p.title || "Starting…";
  }
  function line(p) {
    var many = p.total > 1 ? '<span class="dock-step">' + (p.done + 1 > p.total ? p.total : p.done + 1) + " of " + p.total + "</span>" : "";
    return '<div class="dock-line" data-dock="' + esc(p.id) + '"><span class="dock-icon">' + UI.icon(ICON[p.kind] || "play") + '</span><span class="dock-name" data-f="name"></span>' + many + '<span class="dock-what" data-f="what"></span><span class="progress dock-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"><span></span></span><span class="dock-pct" data-f="pct"></span><span class="dock-left" data-f="left"></span>' +
      '<button type="button" class="btn btn-sm btn-ghost" data-dock-open="' + esc(p.kind === "run" ? "drawer" : p.page) + '">Details</button></div>';
  }
  function put(el, text) { if (el.textContent !== text && el.getAttribute("data-en") !== text) { el.setAttribute("data-en", text); el.textContent = text; } }
  function patch(box, p) {
    var bar = box.querySelector(".dock-bar"), known = p.percent != null;
    put(box.querySelector('[data-f="name"]'), name(p));
    put(box.querySelector('[data-f="what"]'), p.step || "");
    put(box.querySelector('[data-f="pct"]'), known ? Math.round(p.percent) + "%" : "");
    put(box.querySelector('[data-f="left"]'), timeLeft(p.left));
    bar.classList.toggle("indeterminate", !known);
    bar.firstChild.style.width = known ? Math.max(2, p.percent) + "%" : "";
    if (known) bar.setAttribute("aria-valuenow", Math.round(p.percent)); else bar.removeAttribute("aria-valuenow");
    bar.setAttribute("aria-label", name(p));
  }
  function dock(list) {
    var box = document.getElementById("dock");
    if (!box || PANE) return;
    var shape = list.map(function (p) { return p.id + ":" + p.done + ":" + p.total; }).join("|");
    if (before.length && !list.length) {  // the end is said too: whoever looked away sees it for a few seconds
      box.innerHTML = '<div class="dock-line done"><span class="dock-icon">' + UI.icon("check") + '</span><span class="dock-name">Finished</span></div>';
      box.setAttribute("data-shape", "");
      clearTimeout(ended);
      ended = setTimeout(function () { box.hidden = true; }, 5000);
    } else if (list.length) {
      clearTimeout(ended);
      if (box.getAttribute("data-shape") !== shape) { box.innerHTML = list.slice(0, 3).map(line).join(""); box.setAttribute("data-shape", shape); }
      list.slice(0, 3).forEach(function (p, i) { patch(box.children[i], p); });
    }
    // The page Activity already shows all of it, bigger.
    box.hidden = App.current() === "activity" || (!list.length && !before.length && box.hidden);
    before = list;
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-dock-open]");
    if (!b) return;
    var where = b.getAttribute("data-dock-open");
    if (where === "drawer") App.openDrawer(); else location.hash = where;
  });

  /* ---------- two pages side by side ---------- */
  var split = document.getElementById("split"), MIN = 360, ROOM = 1100, narrow = null;
  function room() { return !PANE && window.innerWidth >= ROOM; }
  function frame() { return split.querySelector("iframe"); }
  function pageOf(hash) { return hash.replace(/^#\/?/, "").split("?")[0] || "dashboard"; }
  /* The rules written for a small window also serve a page that has only half of a big one. They are copied, not repeated
     by hand: every "max-width" that the page on the left no longer reaches. The menu and the dialogs keep the real width. */
  function squeeze() {
    var main = document.querySelector(".main"), width = split.hidden ? 0 : main.clientWidth, css = "";
    if (width) Array.prototype.forEach.call(document.styleSheets, function (sheet) {
      if (sheet.ownerNode === narrow) return;
      Array.prototype.forEach.call(sheet.cssRules, function (r) {
        var m = r.media && /^\(max-width: (\d+)px\)$/.exec(r.media.mediaText);
        if (!m || +m[1] < width || +m[1] >= window.innerWidth) return;
        Array.prototype.forEach.call(r.cssRules, function (x) { if (x.selectorText && !/sidebar|brand|nav|modal|drawer|palette|split|^body$/.test(x.selectorText)) css += x.cssText + "\n"; });
      });
    });
    if (!narrow) { narrow = document.createElement("style"); document.head.appendChild(narrow); }
    if (narrow.textContent !== css) narrow.textContent = css;
  }
  function setWidth(px, keep) {
    var max = window.innerWidth - (document.querySelector(".sidebar").offsetWidth || 0) - MIN;
    px = Math.round(Math.max(MIN, Math.min(max, px)));
    split.style.width = px + "px";
    var bar = split.querySelector(".split-bar");
    if (bar) { bar.setAttribute("aria-valuemin", MIN); bar.setAttribute("aria-valuemax", max); bar.setAttribute("aria-valuenow", px); }
    if (keep) store("splitWidth", px);
    squeeze();
  }
  function options(selected) {
    return Hubs.CATEGORIES.map(function (c) {
      var pages = c.pages.filter(function (p) { return Auth.canSee(p[0]); });
      return pages.length ? '<optgroup label="' + esc(c.title) + '">' + pages.map(function (p) {
        return '<option value="' + p[0] + '"' + (p[0] === selected ? " selected" : "") + ">" + esc(p[1]) + "</option>";
      }).join("") + "</optgroup>" : "";
    }).join("");
  }
  function open(hash) {
    if (!room()) { UI.toast("Two pages need a wider window.", "info"); return; }
    hash = "#/" + String(hash || (store("recentPages") || []).filter(function (p) { return p !== App.current() && window.Pages[p]; })[0] || "dashboard").replace(/^#\/?/, "");
    store("split", hash);
    if (!split.hidden) { frame().contentWindow.location.hash = hash; return; }
    split.innerHTML = '<div class="split-bar" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Width of the second page"></div><div class="split-body"><div class="split-head">' +
      '<select aria-label="Second page">' + options(pageOf(hash)) + "</select>" +
      '<span class="grow"></span><button type="button" class="icon-btn" data-split="swap" title="Swap the two pages" aria-label="Swap the two pages">' + UI.icon("swap") + "</button>" +
      '<button type="button" class="icon-btn" data-split="close" title="Close the second page" aria-label="Close the second page">' + UI.icon("x") + '</button></div><iframe title="Second page"></iframe></div>';
    split.hidden = false;
    document.body.classList.add("split-on");
    setWidth(store("splitWidth") || (window.innerWidth - document.querySelector(".sidebar").offsetWidth) / 2);
    var f = frame();
    f.addEventListener("load", function () {
      var w = f.contentWindow;
      w.addEventListener("hashchange", function () {
        store("split", w.location.hash);
        var s = split.querySelector("select");
        if (s) s.value = pageOf(w.location.hash);
      });
    });
    f.src = "/?pane=1" + hash;
    pressed();
  }
  function close() {
    split.hidden = true;
    split.innerHTML = "";
    store("split", null);
    document.body.classList.remove("split-on");
    squeeze();
    pressed();
  }
  function pressed() {
    var b = document.getElementById("btn-split");
    if (b) b.setAttribute("aria-pressed", String(!split.hidden));
  }
  if (split && !PANE) {
    split.addEventListener("click", function (e) {
      var b = e.target.closest("[data-split]");
      if (!b) return;
      if (b.getAttribute("data-split") === "close") { close(); document.getElementById("btn-split").focus(); return; }
      var right = frame().contentWindow.location.hash, left = location.hash || "#/" + App.current();
      frame().contentWindow.location.hash = left;
      location.hash = right;
    });
    split.addEventListener("change", function (e) { if (e.target.tagName === "SELECT") frame().contentWindow.location.hash = "#/" + e.target.value; });
    split.addEventListener("pointerdown", function (e) {
      var bar = e.target.closest(".split-bar");
      if (!bar) return;
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      split.classList.add("dragging");  // the page inside must not take the pointer
      var right = split.getBoundingClientRect().right, move = function (m) { setWidth(right - m.clientX); };
      var up = function () {
        bar.removeEventListener("pointermove", move);
        split.classList.remove("dragging");
        setWidth(split.offsetWidth, true);
      };
      bar.addEventListener("pointermove", move);
      bar.addEventListener("pointerup", up, { once: true });
      bar.addEventListener("pointercancel", up, { once: true });
    });
    split.addEventListener("keydown", function (e) {
      if (!e.target.closest(".split-bar") || ["ArrowLeft", "ArrowRight"].indexOf(e.key) < 0) return;
      e.preventDefault();
      e.stopPropagation();
      setWidth(split.offsetWidth + (e.key === "ArrowLeft" ? 40 : -40), true);
    });
    document.getElementById("btn-split").addEventListener("click", function () { if (split.hidden) open(); else close(); });
    window.addEventListener("resize", function () { if (split.hidden) return; if (room()) setWidth(split.offsetWidth); else close(); });
    new MutationObserver(function () { if (!split.hidden) squeeze(); }).observe(document.body, { attributes: true, attributeFilter: ["class"] });  // the menu made narrow or wide
  }

  window.Nav224 = { PANE: PANE, rare: rare, choose: choose, dock: dock, timeLeft: timeLeft, split: open, unsplit: close, room: room,
    restore: function () { if (store("split") && room()) open(store("split")); } };
})();
