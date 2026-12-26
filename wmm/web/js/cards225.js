/* 2.25: the cards of every page can be moved and resized. Nothing is moved in the document: the page becomes one grid of
   twelve columns, the boxes around the cards disappear from the layout, and each card has its place and its size as a
   style. So a part of a page that is drawn again finds its place by itself, and "put them back" only takes the styles away.
   Kept in this browser, page by page: { page: { order: [card…], size: { card: { w: columns, h: pixels } } } }. */
(function () {
  "use strict";
  var COLS = 12, MIN_W = 3, MIN_H = 120, usual = {}, store = Components.store;

  function content() { return document.getElementById("content"); }
  function page() { return window.App ? App.current() : ""; }
  function layouts() { return store("cards") || {}; }
  function mine() { return layouts()[page()] || null; }
  function save(layout) {
    var all = layouts();
    if (layout && (layout.order.length || Object.keys(layout.size).length)) all[page()] = layout; else delete all[page()];
    store("cards", all);
  }
  function shown(n) { return n.getClientRects().length > 0; }
  /* "storage|Largest files (12)" stays the same card when there are 13. */
  function keyOf(card) { return card.getAttribute("data-card").replace(/^[^|]*\|/, "").replace(/\d[\d.,]*/g, "#"); }
  function cardsOf(root) {
    return Array.prototype.filter.call(root.querySelectorAll(".card[data-card]"), function (c) { return shown(c) && !c.parentElement.closest(".card"); });
  }
  function zoneOf(cards) {
    var zone = cards[0].parentElement;
    while (!cards.every(function (c) { return zone.contains(c); })) zone = zone.parentElement;
    return zone;
  }

  /* What is in the page, in order: cards, and the rest that stays where it is. */
  function pieces(zone, cards) {
    var out = [];
    (function walk(box, deep) {
      Array.prototype.forEach.call(box.children, function (n) {
        if (n.classList.contains("cards-note")) return;
        if (cards.indexOf(n) >= 0) out.push({ node: n, card: true });
        else if (cards.some(function (c) { return n.contains(c); })) { out.push({ node: n, through: true, deep: deep }); walk(n, true); }
        else out.push({ node: n });
      });
    })(zone);
    return out;
  }
  function name(card, list) {  // two cards with one title: the second is "title~2"
    var k = keyOf(card), same = list.filter(function (c) { return keyOf(c) === k; });
    return same.length > 1 && same.indexOf(card) ? k + "~" + (same.indexOf(card) + 1) : k;
  }

  function bare(n) {
    n.classList.remove("cards-piece", "cards-through", "sized");
    ["order", "grid-column", "grid-row", "height"].forEach(function (s) { n.style.removeProperty(s); });
  }
  /* A page with columns of cards (a long one beside three short ones) keeps them: rows of 4 pixels, every card as many as
     it is tall, so the next card goes under the short one and not under the long one. */
  var ROW = 4, tall = new ResizeObserver(function (list) { list.forEach(function (x) { rows(x.target); }); });
  function rows(n) {
    var zone = n.closest(".cards-columns");
    if (!zone || !n.classList.contains("cards-piece")) return tall.unobserve(n);
    var span = "span " + Math.max(1, Math.ceil((n.offsetHeight + parseFloat(getComputedStyle(zone).columnGap)) / ROW));
    if (n.offsetHeight && n.style.gridRow !== span) n.style.gridRow = span;
  }
  function clean(root) {
    root.querySelectorAll(".cards-piece, .cards-through").forEach(bare);
    [root].concat(Array.prototype.slice.call(root.querySelectorAll(".cards-zone"))).forEach(function (n) { n.classList.remove("cards-zone", "cards-columns"); });
    var note = root.querySelector(".cards-note");
    if (note) note.remove();
  }

  var busy = false, watcher = null;
  function apply() {
    var root = content(), layout = mine();
    if (!root || busy) return;
    busy = true;
    try {
      var cards = cardsOf(root);
      root.classList.toggle("cards-few", cards.length < 2);
      if (!layout || !cards.length) { if (root.querySelector(".cards-piece")) clean(root); return; }
      var names = cards.map(function (c) { return name(c, cards); }), known = usual[page()] = usual[page()] || {};
      var zone = zoneOf(cards), list = pieces(zone, cards);
      // The width every piece has by itself, read before the page becomes one grid: again when something new is there.
      if (!zone.classList.contains("cards-zone") || list.some(function (p) { return p.card ? !known[names[cards.indexOf(p.node)]] : !p.through && shown(p.node) && !p.node.dataset.cardsWidth; })) {
        clean(root);
        list = pieces(zone, cards);
      }
      var wide = zone.clientWidth - parseFloat(getComputedStyle(zone).paddingLeft) - parseFloat(getComputedStyle(zone).paddingRight);
      list.forEach(function (p) {
        if (p.through || zone.classList.contains("cards-zone") || !shown(p.node)) return;
        var w = Math.max(MIN_W, Math.min(COLS, Math.round(p.node.offsetWidth / wide * COLS)));
        if (p.card) known[names[cards.indexOf(p.node)]] = w; else p.node.dataset.cardsWidth = w;
      });
      // The cards take the places of the cards: the ones never moved keep theirs.
      var asked = layout.order.filter(function (k) { return names.indexOf(k) >= 0; }), slots = [], at = 0;
      list.forEach(function (p, i) { p.at = i; if (p.card) slots.push(i); });
      var row = names.map(function (k) { return asked.indexOf(k) >= 0 ? asked[at++] : k; });
      zone.classList.add("cards-zone");
      zone.classList.toggle("cards-one", wide < 700);
      var columns = list.some(function (p) { return p.through && p.deep; });
      zone.classList.toggle("cards-columns", columns);
      list.forEach(function (p) {
        var n = p.node;
        if (p.through) { bare(n); n.classList.add("cards-through"); return; }
        n.classList.remove("cards-through");
        n.classList.add("cards-piece");
        var k = p.card ? names[cards.indexOf(n)] : "", own = layout.size[k] || {}, w = p.card ? own.w || known[k] || COLS : Number(n.dataset.cardsWidth) || COLS;
        n.style.order = p.card ? slots[row.indexOf(k)] : p.at;
        n.style.gridColumn = "span " + (wide < 1000 && w < 6 ? 6 : w);
        n.classList.toggle("sized", !!own.h);
        if (own.h) n.style.height = own.h + "px"; else n.style.removeProperty("height");
        if (columns) { rows(n); tall.observe(n); }
      });
      var note = root.querySelector(".cards-note");
      if (!note) {
        note = document.createElement("p");
        note.className = "cards-note";
        note.innerHTML = "<span>You arranged the cards of this page.</span> <button type=\"button\" class=\"btn btn-sm btn-ghost\" data-cards-back>Put them back</button>";
        root.insertBefore(note, root.querySelector(":scope > .page-pager"));
      }
      note.classList.toggle("cards-piece", zone === root);
      if (zone === root) { note.style.gridColumn = "span 12"; note.style.order = list.length; if (columns) { rows(note); tall.observe(note); } }
    } finally {
      busy = false;
      if (watcher) watcher.takeRecords();  // what was just done here is not news
    }
  }

  /* ---------- the handles ---------- */
  function dress() {
    var root = content();
    if (!root) return;
    root.querySelectorAll(".card[data-card]:not(.has-grip)").forEach(function (card) {
      if (card.parentElement.closest(".card")) return;
      card.classList.add("has-grip");
      var grip = document.createElement("button"), tools = card.querySelector(":scope > .card-head > .card-tools");
      grip.type = "button";
      grip.className = "card-grip";
      grip.title = "Drag to move this card. With the keyboard: arrows move it, Shift and arrows change its size.";
      grip.setAttribute("aria-label", "Move or resize this card");
      grip.innerHTML = UI.icon("grip");
      if (tools) tools.insertBefore(grip, tools.querySelector(".collapse-card")); else { grip.classList.add("card-grip-free"); card.appendChild(grip); }
      var size = document.createElement("span");
      size.className = "card-size";
      size.setAttribute("aria-hidden", "true");
      size.title = "Drag to change the size. Double click: as before.";
      card.appendChild(size);
    });
  }

  function state() {
    var cards = cardsOf(content()), names = cards.map(function (c) { return name(c, cards); }), layout = mine() || { order: [], size: {} };
    var row = names.slice();
    if (content().querySelector(".cards-piece")) {
      row = cards.slice().sort(function (a, b) { return Number(a.style.order) - Number(b.style.order); }).map(function (c) { return names[cards.indexOf(c)]; });
    }
    return { cards: cards, names: names, layout: layout, row: row, of: function (card) { return names[cards.indexOf(card)]; } };
  }
  function put(s) {
    // The order of the cards of the other tabs is kept: only the ones on screen change place among themselves.
    s.layout.order = s.layout.order.filter(function (k) { return s.names.indexOf(k) < 0; }).concat(s.row);
    save(s.layout);
    apply();
  }
  function move(card, to) {
    var s = state(), k = s.of(card), from = s.row.indexOf(k);
    to = Math.max(0, Math.min(s.row.length - 1, to));
    if (from < 0 || from === to) return false;
    s.row.splice(from, 1);
    s.row.splice(to, 0, k);
    put(s);
    return true;
  }
  function resize(card, w, h) {
    var s = state(), k = s.of(card), own = s.layout.size[k] || {};
    if (w === null && h === null) delete s.layout.size[k];
    else {
      if (w) own.w = Math.max(MIN_W, Math.min(COLS, w));
      if (h) own.h = Math.max(MIN_H, Math.round(h)); else if (h === 0) delete own.h;
      if (own.w || own.h) s.layout.size[k] = own; else delete s.layout.size[k];
    }
    save(s.layout);
    apply();
  }
  function widthOf(card) { var m = /span (\d+)/.exec(card.style.gridColumn); return m ? Number(m[1]) : Math.max(MIN_W, Math.min(COLS, Math.round(card.offsetWidth / zoneOf(cardsOf(content())).clientWidth * COLS))); }
  function settled() { window.dispatchEvent(new Event("resize")); }  // the charts draw themselves again at the new width
  function back() {
    var was = JSON.parse(JSON.stringify(mine())), at = page();
    save(null);
    clean(content());
    settled();
    UI.toast("The cards are as before.", "ok", { label: "Undo", run: function () { var all = layouts(); all[at] = was; store("cards", all); apply(); settled(); } });
  }

  /* ---------- with the mouse or a finger ---------- */
  function drag(card, grip, e) {
    var x0 = e.clientX, y0 = e.clientY, on = false, over = null, before = JSON.stringify(mine()), x = x0, y = y0, frame = 0, scroller = document.getElementById("scroller");
    grip.setPointerCapture(e.pointerId);
    function step() {
      frame = 0;
      var box = scroller.getBoundingClientRect(), push = y < box.top + 50 ? -14 : y > box.bottom - 50 ? 14 : 0;
      if (push) { scroller.scrollBy({ top: push, behavior: "instant" }); frame = requestAnimationFrame(step); }
      var hit = document.elementFromPoint(x, y), target = hit && hit.closest("#content .card[data-card]");
      while (target && target.parentElement.closest(".card[data-card]")) target = target.parentElement.closest(".card[data-card]");
      if (!target || target === card) { over = null; return; }
      if (target === over) return;  // it has just given its place: wait until the pointer leaves it
      over = target;
      var s = state();
      move(card, s.row.indexOf(s.of(target)));
    }
    function moved(ev) {
      x = ev.clientX; y = ev.clientY;
      if (!on && Math.abs(x - x0) + Math.abs(y - y0) < 6) return;
      if (!on) { on = true; card.classList.add("card-moving"); document.body.classList.add("cards-dragging"); }
      if (!frame) frame = requestAnimationFrame(step);
    }
    function end(ev) {
      grip.removeEventListener("pointermove", moved);
      cancelAnimationFrame(frame);
      card.classList.remove("card-moving");
      document.body.classList.remove("cards-dragging");
      if (ev.type === "pointercancel") { save(JSON.parse(before)); if (before === "null") clean(content()); else apply(); }
      if (on) settled();
    }
    grip.addEventListener("pointermove", moved);
    grip.addEventListener("pointerup", end, { once: true });
    grip.addEventListener("pointercancel", end, { once: true });
  }
  function stretch(card, handle, e) {
    var r = card.getBoundingClientRect(), w0 = widthOf(card), unit = r.width / w0, body = card.querySelector(":scope > .card-body");
    var natural = r.height + (body ? body.scrollHeight - body.clientHeight : 0);
    handle.setPointerCapture(e.pointerId);
    document.body.classList.add("cards-dragging");
    function moved(ev) {
      var w = Math.round((ev.clientX - r.left) / unit), h = ev.clientY - r.top;
      resize(card, Math.abs(ev.clientX - r.right) < 12 ? 0 : w, Math.abs(ev.clientY - r.bottom) < 12 ? null : Math.abs(h - natural) < 14 ? 0 : h);
    }
    handle.addEventListener("pointermove", moved);
    ["pointerup", "pointercancel"].forEach(function (n) {
      handle.addEventListener(n, function () { handle.removeEventListener("pointermove", moved); document.body.classList.remove("cards-dragging"); settled(); }, { once: true });
    });
  }
  document.addEventListener("pointerdown", function (e) {
    if (e.button || !e.target.closest) return;
    var grip = e.target.closest(".card-grip"), size = e.target.closest(".card-size"), card = (grip || size) && (grip || size).closest(".card");
    if (grip) drag(card, grip, e); else if (size) { e.preventDefault(); stretch(card, size, e); }
  });
  document.addEventListener("dblclick", function (e) {
    var size = e.target.closest && e.target.closest(".card-size");
    if (size) { resize(size.closest(".card"), null, null); settled(); }
  });
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-cards-back]")) back(); });

  /* ---------- with the keyboard ---------- */
  document.addEventListener("keydown", function (e) {
    var grip = e.target.classList && e.target.classList.contains("card-grip") ? e.target : null, side = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!grip || !side || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    e.stopPropagation();
    var card = grip.closest(".card"), s = state(), said;
    if (!e.shiftKey) {
      move(card, s.row.indexOf(s.of(card)) + side);
      s = state();
      said = "Card " + (s.row.indexOf(s.of(card)) + 1) + " of " + s.row.length;
    } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      resize(card, widthOf(card) + side, null);
      said = "Width " + Math.round(widthOf(card) / COLS * 100) + "%";
    } else {
      resize(card, 0, card.offsetHeight + side * 40);
      said = "Height " + card.offsetHeight + " pixels";
    }
    card.scrollIntoView({ block: "nearest" });
    grip.focus({ preventScroll: true });
    App.announce(I18N.t(said));
    settled();
  }, true);

  var due = false;
  watcher = new MutationObserver(function (list) {
    if (due || busy || !list.some(function (m) {  // of the classes only the one of a tab that opens or closes
      return m.type === "childList" || m.attributeName === "hidden" || /\btab-hidden\b/.test(m.oldValue || "") !== m.target.classList.contains("tab-hidden");
    })) return;
    due = true;
    queueMicrotask(function () { due = false; dress(); apply(); });
  });
  watcher.observe(document.getElementById("scroller"), { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "class"], attributeOldValue: true });
  var last = 0;
  new ResizeObserver(function (list) {
    var w = Math.round(list[0].contentRect.width);
    if (w === last) return;
    last = w;
    usual = {};  // the widths of before: read again, the page may have fewer columns now
    if (mine()) requestAnimationFrame(apply);
  }).observe(document.getElementById("scroller"));

  window.Cards225 = { apply: apply, back: back, arranged: function () { return !!mine(); }, forget: function () { store("cards", null); if (content()) clean(content()); }, any: function () { return Object.keys(layouts()).length > 0; } };
})();
