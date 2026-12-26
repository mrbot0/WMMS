/* 2.24: a page that comes at once. While it is read again, the page as it was the last time stays on screen (it can be read,
   not used); the first time there are grey blocks in the shape it had, and after some seconds it says why it takes long. */
(function () {
  "use strict";
  var KEEP = 8, NOTE_AFTER = 3500, store = Components.store;
  var kept = {}, order = [], timer = null, watcher = null;

  function scroller() { return document.getElementById("scroller"); }
  function jump(top) { scroller().scrollTo({ top: top, behavior: "instant" }); }  // the scroller glides by itself: not here
  function box(from) {
    var old = document.createElement("div");
    old.className = "content page-stale" + (from.classList.contains("cards-zone") ? " cards-zone" + ["cards-one", "cards-columns"].filter(function (c) { return from.classList.contains(c); }).map(function (c) { return " " + c; }).join("") : "");
    old.inert = true;
    old.setAttribute("aria-hidden", "true");
    while (from.firstChild) old.appendChild(from.firstChild);
    return old;
  }
  /* The page that is left, when it had finished: the last few are enough. */
  function keep(name, content) {
    if (!name || content.getAttribute("data-done") !== name) return;
    kept[name] = content;
    order = order.filter(function (n) { return n !== name; }).concat(name);
    while (order.length > KEEP) delete kept[order.shift()];
  }

  function shapeOf(content) {
    var rows = [], used = 0;
    Array.prototype.some.call(content.children, function (n) {
      if (!n.offsetHeight || n.classList.contains("guide-tip") || n.classList.contains("page-pager")) return false;
      var row = /grid|flex/.test(getComputedStyle(n).display) && n.children.length > 1 && !n.classList.contains("page-head") && !n.classList.contains("page-tabs") ? n.children : [n], top = null;
      var cells = Array.prototype.filter.call(row, function (c) {
        if (!c.offsetHeight) return false;
        if (top == null) top = c.offsetTop;
        return Math.abs(c.offsetTop - top) < 8;
      }).slice(0, 8).map(function (c) { return [c.offsetWidth, Math.min(420, c.offsetHeight)]; });
      if (cells.length) { rows.push(cells); used += Math.max.apply(null, cells.map(function (c) { return c[1]; })); }
      return used > 1100 || rows.length > 9;
    });
    return rows;
  }
  function remember(name, content, ms) {
    var all = store("pageShapes") || {}, was = all[name];
    all[name] = { rows: shapeOf(content), ms: Math.round(was ? was.ms * 0.6 + ms * 0.4 : ms) };
    store("pageShapes", all);
  }

  function note(name) {
    var was = (store("pageShapes") || {})[name], usual = was && was.ms > 3000 ? "It usually takes about " + Math.round(was.ms / 1000) + " s." : "";
    var p = document.createElement("p");
    p.className = "load-note";
    p.setAttribute("role", "status");
    ["Windows is still collecting the data of this page.", usual].forEach(function (text) {  // two pieces: each one has its translation
      var s = document.createElement("span");
      s.textContent = text;
      p.appendChild(s);
      p.appendChild(document.createTextNode(" "));
    });
    document.getElementById("content").insertAdjacentElement("beforebegin", p);
  }
  function clear(keepNote) {
    if (watcher) { watcher.disconnect(); watcher = null; }
    document.querySelectorAll(".page-stale").forEach(function (n) { n.remove(); });
    if (keepNote) return;
    clearTimeout(timer);
    document.querySelectorAll(".load-note").forEach(function (n) { n.remove(); });
  }

  /* Starts the wait of a page. `moved` hears where the reader has scrolled in the meantime. */
  function begin(name, content, arriving, top, moved) {
    clear();
    var started = performance.now(), old = null;
    if (!arriving && content.getAttribute("data-done") === name) old = box(content);
    else if (arriving && kept[name]) { old = box(kept[name]); delete kept[name]; }
    content.removeAttribute("data-done");
    content.setAttribute("aria-busy", "true");
    if (old) {
      content.innerHTML = "";
      content.classList.add("waiting");
      content.insertAdjacentElement("afterend", old);  // after: a search by id must find the new page first
      jump(top);
      watcher = new MutationObserver(function () {
        if (!content.firstElementChild) return;
        var where = scroller().scrollTop;  // before anything moves: the browser follows the text that shifts
        moved(where);
        content.classList.remove("waiting");
        clear(true);
        jump(where);
      });
      watcher.observe(content, { childList: true });
    } else {
      content.innerHTML = Components.skeleton(((store("pageShapes") || {})[name] || {}).rows);
    }
    timer = setTimeout(function () { if (content.isConnected && content.getAttribute("aria-busy")) note(name); }, NOTE_AFTER);
    var over = function () { clear(); content.classList.remove("waiting"); content.removeAttribute("aria-busy"); };
    return {
      stale: !!old,
      fail: over,
      end: function () {
        over();
        content.setAttribute("data-done", name);
        requestAnimationFrame(function () { if (content.isConnected && !content.querySelector(".skeleton")) remember(name, content, performance.now() - started); });
      }
    };
  }

  window.Loading224 = { begin: begin, keep: keep, jump: jump };
})();
