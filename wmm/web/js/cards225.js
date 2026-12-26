/* 2.25: the cards of every page can be moved and resized. Nothing is moved in the document, so the parts of a page that
   are drawn again keep working: the page becomes one grid of twelve columns, the boxes around the cards disappear from
   the layout, and each card gets its place as a style.
   2.25.1: a page is a list of rows, a row has columns, a column has one or more cards. The height of a row is up to the
   browser and never comes back into the calculation: in 2.25.0 it did, and a card that fills its place grew without end.
   While a card is dragged the page stands still: a line shows where the card goes, and things move when it is let go.
   Kept in this browser, page by page: { page: { rows: [[{ w: columns, c: [name…] }…]…], h: { card: pixels } } }. */
(function () {
  "use strict";
  var COLS = 12, MIN_W = 3, MAX_IN_ROW = 4, MIN_H = 120, store = Components.store;
  var HEAD = ".page-head, .page-actions, .page-tabs, .tabs, .guide-tip, .dash-toolbar, .section-title";
  var view = null;  // what is on the page: { sig, zone, nodes: { name: node }, names, native: rows, space, wide, gap, rows }

  function content() { return document.getElementById("content"); }
  function scroller() { return document.getElementById("scroller"); }
  function page() { return window.App ? App.current() : ""; }
  function layouts() { return store("cards") || {}; }
  function mine() { return layouts()[page()] || null; }
  function save(layout) {
    var all = layouts();
    if (layout) all[page()] = layout; else delete all[page()];
    store("cards", all);
  }
  function shown(n) { return n.getClientRects().length > 0; }
  function copy(x) { return JSON.parse(JSON.stringify(x)); }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
  function isCard(k) { return k.charAt(0) !== "="; }

  /* ---------- rows, columns, cards: only lists of names, nothing of the page ---------- */
  function flat(rows) { var out = []; rows.forEach(function (row) { row.forEach(function (col) { out = out.concat(col.c); }); }); return out; }
  function sum(row) { return row.reduce(function (s, c) { return s + c.w; }, 0); }
  function find(rows, k) {
    for (var r = 0; r < rows.length; r++) for (var c = 0; c < rows[r].length; c++) {
      var i = rows[r][c].c.indexOf(k);
      if (i >= 0) return { r: r, c: c, i: i, row: rows[r], col: rows[r][c] };
    }
    return null;
  }
  /* The columns of a row fill `to` twelfths and keep their proportions. */
  function scale(row, to) {
    var s = sum(row), exact = row.map(function (c) { return c.w / s * to; });
    row.forEach(function (c, i) { c.w = Math.max(2, Math.floor(exact[i])); });
    function pick(better) { var best = 0; row.forEach(function (c, i) { if (better(i, best)) best = i; }); return row[best]; }
    while (sum(row) < to) pick(function (i, b) { return exact[i] - row[i].w > exact[b] - row[b].w; }).w++;
    while (sum(row) > to) pick(function (i, b) { return row[i].w > row[b].w; }).w--;
    return row;
  }
  /* Only what is in `names`. What stays takes the room of what goes, so no hole is left. */
  function keep(rows, names) {
    return rows.map(function (row) {
      var full = sum(row) >= COLS, left = row.map(function (c) { return { w: c.w, c: c.c.filter(function (k) { return names.indexOf(k) >= 0; }) }; }).filter(function (c) { return c.c.length; });
      return left.length && full ? scale(left, COLS) : left;
    }).filter(function (row) { return row.length; });
  }
  /* Adds to `rows` what only `other` has, each thing after the one it follows there. */
  function merge(rows, other) {
    var out = copy(rows), have = flat(out), last = null;
    other.forEach(function (row) {
      var mine = flat([row]), mate = mine.filter(function (k) { return have.indexOf(k) >= 0; }).pop();
      var fresh = row.map(function (c) { return { w: c.w, c: c.c.filter(function (k) { return have.indexOf(k) < 0; }) }; }).filter(function (c) { return c.c.length; });
      if (fresh.length) {
        var at = mate || last ? find(out, mate || last) : null;
        if (mate && at.row.length + fresh.length <= MAX_IN_ROW && sum(at.row) + sum(fresh) <= COLS) at.row.push.apply(at.row, fresh);
        else out.splice(at ? at.r + 1 : 0, 0, sum(row) >= COLS ? scale(fresh, COLS) : fresh);
        have = have.concat(flat([fresh]));
      }
      last = mine[mine.length - 1];
    });
    return out;
  }
  /* A row with one column of two cards is two rows. */
  function tidy(rows) {
    var out = [];
    rows.forEach(function (row) { if (row.length === 1) row[0].c.forEach(function (k) { out.push([{ w: row[0].w, c: [k] }]); }); else if (row.length) out.push(row); });
    return out;
  }
  function take(rows, k) {
    var f = find(rows, k), full = sum(f.row) >= COLS;
    f.col.c.splice(f.i, 1);
    if (!f.col.c.length) { f.row.splice(f.c, 1); if (f.row.length && full) scale(f.row, COLS); }
    if (!f.row.length) rows.splice(f.r, 1);
  }
  /* The card k goes to a place beside another: left or right of its column, over or under it in the column (top, bottom),
     or in a row of its own over or under the row (above, below). */
  function drop(rows, k, spot) {
    rows = copy(rows);
    var f = find(rows, k), of = spot.of, after = spot.at === "right" || spot.at === "bottom" || spot.at === "below" ? 1 : 0, t;
    var alone = f.col.c.length === 1;
    if (of === k) {  // beside itself: only out of its own row or column
      if (spot.at === "top" || spot.at === "bottom" || (alone && (f.row.length === 1 || spot.at === "left" || spot.at === "right"))) return rows;
      of = (alone ? flat([f.row]) : f.col.c).filter(function (n) { return n !== k; })[0];
    }
    if (spot.at === "above" || spot.at === "below") {
      take(rows, k);
      rows.splice(find(rows, of).r + after, 0, [{ w: COLS, c: [k] }]);
    } else if (spot.at === "top" || spot.at === "bottom") {
      take(rows, k);
      t = find(rows, of);
      t.col.c.splice(t.i + after, 0, k);
    } else if (alone && find(rows, of).r === f.r) {  // along its row: every column keeps its width
      f.row.splice(f.c, 1);
      t = find(rows, of);
      t.row.splice(t.c + after, 0, f.col);
    } else {
      take(rows, k);
      t = find(rows, of);
      var free = COLS - sum(t.row), w = free >= slim() ? free : Math.round(COLS / (t.row.length + 1));
      if (free < slim()) scale(t.row, COLS - w);
      t.row.splice(t.c + after, 0, { w: w, c: [k] });
    }
    return tidy(rows);
  }
  function swap(rows, a, b) {
    rows = copy(rows);
    var x = find(rows, a), y = find(rows, b);
    x.col.c[x.i] = b;
    y.col.c[y.i] = a;
    return rows;
  }
  /* The right side of a column moves: the next one gives or takes the room; the last one takes what is free, then from the one before. */
  function setWidth(rows, k, w) {
    var f = find(rows, k), next = f.row[f.c + 1], before = f.row[f.c - 1], least = Math.min(slim(), f.col.w);
    var free = COLS - sum(f.row), other = next || before, spare = other ? Math.max(0, other.w - slim()) : 0;
    w = Math.max(least, Math.min(w, f.col.w + free + spare));
    var need = w - f.col.w;
    if (next) next.w -= need > 0 ? Math.max(0, need - free) : need;
    else if (before && need > free) before.w -= need - free;
    f.col.w = w;
  }
  /* On a smaller window the rows do what the grids of the pages do by themselves (app.css): four columns become two by two,
     then only two halves stay side by side, then every card is under the other. */
  function fit(rows) {
    var w = window.innerWidth, out = [];
    if (w > 1380) return rows;
    rows.forEach(function (row) {
      if (w <= 900 || (w <= 1200 && row.some(function (c) { return c.w < 5; }) && row.length < 4)) flat([row]).forEach(function (k) { out.push([{ w: COLS, c: [k] }]); });
      else if (row.length < 4) out.push(row);
      else for (var i = 0; i < row.length; i += 2) out.push(row.slice(i, i + 2).map(function (c) { return { w: COLS / Math.min(2, row.length - i), c: c.c }; }));
    });
    return tidy(out);
  }
  /* How many columns stay side by side in this window, and how narrow one can be: what `fit` does not fold. */
  function most() { var w = window.innerWidth; return w <= 900 ? 1 : w <= 1200 ? 2 : w <= 1380 ? 3 : MAX_IN_ROW; }
  function slim() { var w = window.innerWidth; return w <= 900 ? COLS : w <= 1200 ? 5 : MIN_W; }
  /* The rows of these cards become what is seen in this window, so a change is made on that and not on a hidden shape. */
  function unfold(rows, names) {
    var out = [];
    rows.forEach(function (row) { out.push.apply(out, names.some(function (k) { return flat([row]).indexOf(k) >= 0; }) ? fit([row]) : [row]); });
    return out;
  }

  /* ---------- what is on the page ---------- */
  /* "storage|Largest files (12)" stays the same card when there are 13. */
  function cardName(card) { return card.getAttribute("data-card").replace(/^[^|]*\|/, "").replace(/\d[\d.,]*/g, "#"); }
  function otherName(n) {
    var cls = Array.prototype.filter.call(n.classList, function (c) { return !/^(fx-|cards-|tab-hidden|open|active)/.test(c); }).slice(0, 2);
    return "=" + (n.id ? "#" + n.id : n.tagName.toLowerCase() + "." + cls.join("."));
  }
  function cardsOf(root) {
    return Array.prototype.filter.call(root.querySelectorAll(".card[data-card]"), function (c) { return shown(c) && !c.parentElement.closest(".card"); });
  }
  function zoneOf(cards) {
    var zone = cards[0].parentElement;
    while (!cards.every(function (c) { return zone.contains(c); })) zone = zone.parentElement;
    return zone;
  }
  /* The cards and the rest of the page (headings, tabs, rows of numbers), and the boxes that hold cards. */
  function pieces(zone, cards) {
    var out = { list: [], through: [], empty: [] }, seen = {};
    (function walk(box) {
      Array.prototype.forEach.call(box.children, function (n) {
        if (n.classList.contains("cards-note")) return;
        var card = cards.indexOf(n) >= 0;
        if (!card && cards.some(function (c) { return n.contains(c); })) { out.through.push(n); walk(n); return; }
        if (!shown(n) || /absolute|fixed/.test(getComputedStyle(n).position)) return;
        if (!n.offsetHeight) { out.empty.push(n); return; }
        var k = card ? cardName(n) : otherName(n);
        seen[k] = (seen[k] || 0) + 1;
        out.list.push({ k: seen[k] > 1 ? k + "~" + seen[k] : k, node: n });
      });
    })(zone);
    return out;
  }
  function bare(n) {
    n.classList.remove("cards-piece", "cards-through", "cards-own", "sized");
    ["order", "grid-column", "grid-row", "height", "align-self", "margin-top", "margin-bottom"].forEach(function (s) { n.style.removeProperty(s); });
  }
  function clean(root) {
    root.querySelectorAll(".cards-piece, .cards-through").forEach(bare);
    [root].concat(Array.prototype.slice.call(root.querySelectorAll(".cards-zone"))).forEach(function (n) { n.classList.remove("cards-zone"); n.style.removeProperty("grid-template-rows"); });
    var note = root.querySelector(".cards-note");
    if (note) note.remove();
    tall.disconnect();
  }

  /* The rows the page has by itself. The places are read without the effects of the page (they move and shrink what comes
     in) and with the tabs where they were before the page was scrolled. */
  function place(n) { var p = { l: 0, t: 0, w: n.offsetWidth, h: n.offsetHeight }; for (var m = n; m; m = m.offsetParent) { p.l += m.offsetLeft; p.t += m.offsetTop; } return p; }
  function measure(v, list) {
    var unit = (v.wide + v.gap) / COLS, bands = [], sticky = list.filter(function (p) { return getComputedStyle(p.node).position === "sticky"; });
    sticky.forEach(function (p) { p.node.style.position = "static"; });
    var all = list.map(function (p) { var x = place(p.node); x.k = p.k; return x; });
    sticky.forEach(function (p) { p.node.style.removeProperty("position"); });
    all.sort(function (a, b) { return a.t - b.t || a.l - b.l; }).forEach(function (x) {
      var band = bands[bands.length - 1];
      if (band && x.t < band.b - 4) { band.list.push(x); band.b = Math.max(band.b, x.t + x.h); } else bands.push({ t: x.t, b: x.t + x.h, list: [x] });
    });
    v.sticky = sticky.map(function (p) { return p.k; });
    v.space = {};
    v.whole = [];  // the cards that by themselves are as tall as the pile beside them
    v.native = bands.map(function (band, i) {
      var cols = [], prev = bands[i - 1], next = bands[i + 1], first = band.list[0].k;
      band.list.sort(function (a, b) { return a.l - b.l || a.t - b.t; }).forEach(function (x) {
        var col = cols[cols.length - 1];
        if (col && x.l < col.r - 4) { col.list.push(x); col.r = Math.max(col.r, x.l + x.w); } else cols.push({ l: x.l, r: x.l + x.w, list: [x] });
      });
      if (band.list.length === 1 && !isCard(first)) {  // a heading keeps its own distance from what is over and under it
        v.space[first] = [prev && isCard(prev.list[0].k) ? band.t - prev.b - v.gap : 0, next ? Math.min(80, next.t - band.b) : 0];
      }
      if (cols.some(function (c) { return c.list.length > 1; })) cols.forEach(function (c) { if (c.list.length === 1 && c.list[0].h > band.b - band.t - 8) v.whole.push(c.list[0].k); });
      var row = cols.map(function (col) {
        return { w: Math.max(2, Math.min(COLS, Math.round((col.r - col.l + v.gap) / unit))), c: col.list.sort(function (a, b) { return a.t - b.t; }).map(function (x) { return x.k; }) };
      });
      return sum(row) > COLS ? scale(row, COLS) : row;
    });
    v.native = tidy(v.native);
  }
  function look() {
    var root = content(), cards = cardsOf(root);
    if (!cards.length) return null;
    var v = { zone: zoneOf(cards), nodes: {} }, cs = getComputedStyle(v.zone);
    v.wide = v.zone.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    v.gap = parseFloat(getComputedStyle(document.body).getPropertyValue("--gap")) || 22;
    var found = pieces(v.zone, cards), sign = function () { return [page(), v.wide, v.gap].concat(found.list.map(function (p) { return p.k; })).join("|"); };
    v.sig = sign();
    if (view && view.sig === v.sig && v.zone.classList.contains("cards-zone")) ["native", "space", "sticky", "whole"].forEach(function (x) { v[x] = view[x]; });
    else {
      if (root.querySelector(".cards-piece")) { clean(root); found = pieces(v.zone, cards); v.sig = sign(); }
      measure(v, found.list);
    }
    found.list.forEach(function (p) { v.nodes[p.k] = p.node; });
    v.names = found.list.map(function (p) { return p.k; });
    v.through = found.through;
    v.empty = found.empty;
    v.rows = v.native;
    return v;
  }

  /* ---------- the page takes the shape of the rows ---------- */
  function noteOf(root) {
    var note = root.querySelector(".cards-note");
    if (!note) {
      note = document.createElement("p");
      note.className = "cards-note";
      note.innerHTML = "<span>You arranged the cards of this page.</span> <button type=\"button\" class=\"btn btn-sm btn-ghost\" data-cards-back>Put them back</button>";
      root.insertBefore(note, root.querySelector(":scope > .page-pager"));
    }
    return note;
  }
  function render(v, heights) {
    var root = content(), note = noteOf(root), nodes = Object.assign({}, v.nodes), rows = copy(fit(v.rows)), n = 0;
    if (v.zone === root) {
      nodes["=note"] = note;
      var pager = rows.findIndex(function (row) { return nodes[row[0].c[0]].classList.contains("page-pager"); });
      rows.splice(pager < 0 ? rows.length : pager, 0, [{ w: COLS, c: ["=note"] }]);
    }
    v.zone.classList.add("cards-zone");
    v.through.forEach(function (x) { bare(x); x.classList.add("cards-through"); });
    v.empty.forEach(function (x) { bare(x); x.classList.add("cards-piece"); x.style.gridColumn = x.style.gridRow = "1"; x.style.alignSelf = "start"; x.style.marginTop = x.style.marginBottom = "0"; });
    v.own = [];
    rows.forEach(function (row, r) {
      var piles = row.filter(function (c) { return c.c.length > 1; }).length, own = piles > 1, at = 1;
      row.forEach(function (col) {
        col.c.forEach(function (k, i) {
          var x = nodes[k], space = v.space[k], h = isCard(k) && heights[k];
          x.classList.remove("cards-through");
          x.classList.add("cards-piece");
          x.classList.toggle("sized", !!h);
          x.classList.toggle("cards-own", own || (piles > 0 && col.c.length < 2 && v.whole.indexOf(k) < 0));
          x.style.order = n++;
          x.style.gridColumn = at + " / span " + col.w;
          if (h) x.style.height = h + "px"; else x.style.removeProperty("height");
          x.style.marginTop = (space ? space[0] : 0) + "px";
          x.style.marginBottom = (r === rows.length - 1 && i === col.c.length - 1 ? 0 : space ? space[1] : v.gap) + "px";
          if (own) v.own.push(x);
        });
        at += col.w;
      });
    });
    v.lines = { rows: rows, nodes: nodes };
    lines(v);
    tall.disconnect();
    v.own.forEach(function (x) { tall.observe(x); });
  }
  /* Which lines of the grid each card goes from and to. The browser gives every row its height, except where two or more
     columns have more cards one under the other: there each column goes on by itself, so the lines are at the ends of
     the cards. The height of those cards does not depend on the lines, so this cannot chase itself. */
  function lines(v) {
    var tracks = [], stay = [], nodes = v.lines.nodes;
    v.lines.rows.forEach(function (row) {
      var from = tracks.length + 1, most = Math.max.apply(null, row.map(function (c) { return c.c.length; }));
      if (row.filter(function (c) { return c.c.length > 1; }).length > 1) {
        var ends = [], tops = row.map(function (col) {
          var y = 0;
          return col.c.map(function (k) { var x = nodes[k], top = y; y += x.offsetHeight + parseFloat(x.style.marginBottom); ends.push(y); return [top, y]; });
        });
        ends = ends.sort(function (a, b) { return a - b; }).filter(function (y, i, l) { return !i || y > l[i - 1]; });
        ends.forEach(function (y, i) { tracks.push(y - (ends[i - 1] || 0) + "px"); });
        row.forEach(function (col, c) { col.c.forEach(function (k, i) { nodes[k].style.gridRow = from + (tops[c][i][0] ? ends.indexOf(tops[c][i][0]) + 1 : 0) + " / " + (from + ends.indexOf(tops[c][i][1]) + 1); }); });
        return;
      }
      for (var i = 0; i < most; i++) tracks.push("auto");
      row.forEach(function (col) { col.c.forEach(function (k, i) { nodes[k].style.gridRow = col.c.length > 1 ? String(from + i) : from + " / span " + most; }); });
      var k = row[0].c[0];
      if (v.sticky.indexOf(k) >= 0) {  // the tabs stay in sight down to the end of the page: their place is the whole of it
        tracks[from - 1] = nodes[k].offsetHeight + parseFloat(nodes[k].style.marginTop) + parseFloat(nodes[k].style.marginBottom) + "px";
        stay.push([nodes[k], from]);
      }
    });
    stay.forEach(function (x) { x[0].style.gridRow = x[1] + " / " + (tracks.length + 1); x[0].style.alignSelf = "start"; });
    var t = tracks.join(" ");
    if (v.zone.style.gridTemplateRows !== t) v.zone.style.gridTemplateRows = t;
  }
  var tallDue = false, tall = new ResizeObserver(function () {
    if (tallDue) return;
    tallDue = true;
    requestAnimationFrame(function () { tallDue = false; if (view && view.own && view.own.length && view.zone.isConnected && view.zone.classList.contains("cards-zone")) lines(view); });
  });

  /* 2.25.0 kept one order for all the cards of a page: they take the places of the cards. */
  function modern(old, v) {
    var here = flat(v.native).filter(isCard), asked = (old.order || []).filter(function (k) { return here.indexOf(k) >= 0; }), at = 0;
    var next = here.map(function (k) { return asked.indexOf(k) >= 0 ? asked[at++] : k; }), h = {}, rows = v.native.map(function (row) {
      return row.map(function (col) { return { w: col.w, c: col.c.map(function (k) { return isCard(k) ? next[here.indexOf(k)] : k; }) }; });
    });
    Object.keys(old.size || {}).forEach(function (k) { if (old.size[k].h) h[k] = old.size[k].h; });
    return { rows: rows, h: h };
  }

  var busy = false, watcher = null;
  function apply() {
    var root = content(), layout = mine();
    if (!root || busy) return;
    busy = true;
    try {
      root.classList.toggle("cards-few", cardsOf(root).length < 2);
      if (!layout) { if (root.querySelector(".cards-piece")) clean(root); view = null; return; }
      var top = scroller().scrollTop, v = look();
      if (!v) return;
      if (!layout.rows) { layout = modern(layout, v); save(layout); }
      v.rows = merge(keep(layout.rows, v.names), v.native);
      if (same(v.rows, v.native) && !v.names.some(function (k) { return layout.h[k]; })) clean(root); else render(v, layout.h);
      view = v;
      if (scroller().scrollTop !== top) scroller().scrollTop = top;  // the page was short for a moment
    } finally {
      busy = false;
      if (watcher) watcher.takeRecords();  // what was just done here is not news
    }
  }
  function now() { return view && view.names.every(function (k) { return view.nodes[k].isConnected; }) && view.zone.classList.contains("cards-zone") ? view : (view = look()); }
  function nameOf(card) { var v = now(); return v && v.names.filter(function (k) { return v.nodes[k] === card; })[0]; }

  /* New rows for what is on screen. What is not (the other tabs of the page) keeps its place; a page as it was is forgotten. */
  function commit(rows, h) {
    var v = now(), old = mine() || {}, was = old.rows || [], left = flat(was).filter(function (k) { return v.names.indexOf(k) < 0; }), first = {};
    Object.keys(h).forEach(function (k) { if (!h[k]) delete h[k]; });
    v.names.forEach(function (k) { first[k] = v.nodes[k].getBoundingClientRect(); });
    if (same(rows, v.native) && !v.names.some(function (k) { return h[k]; })) save(left.some(isCard) ? { rows: keep(was, left), h: h } : null);
    else save({ rows: merge(rows, was), h: h });
    apply();
    settled();
    if (document.documentElement.getAttribute("data-fx") === "off" || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var box = scroller().getBoundingClientRect(), moving = [];
    v.names.forEach(function (k) {  // from where they were to where they are
      var n = v.nodes[k], a = first[k], b = n.getBoundingClientRect(), dx = a.left - b.left, dy = a.top - b.top;
      if ((Math.abs(dx) < 2 && Math.abs(dy) < 2) || Math.min(a.top, b.top) > box.bottom || Math.max(a.bottom, b.bottom) < box.top) return;
      moving.push(n.animate([{ transform: "translate(" + dx + "px," + dy + "px)" }, { transform: "none" }], { duration: 220, easing: "cubic-bezier(.2,.8,.2,1)" }).finished);
    });
    if (!moving.length) return;
    var turn = ++settling;  // a card that comes from the side does not make the page scroll sideways
    scroller().classList.add("cards-settling");
    Promise.allSettled(moving).then(function () { if (turn === settling) scroller().classList.remove("cards-settling"); });
  }
  var settling = 0;
  function heights() { return Object.assign({}, (mine() || {}).h); }
  function resize(k, w, h) {
    var rows = copy(w ? unfold(now().rows, [k]) : now().rows), all = heights();
    if (w) setWidth(rows, k, w);
    if (h) all[k] = Math.max(MIN_H, Math.round(h)); else if (h === 0) delete all[k];
    commit(rows, all);
  }
  function settled() { window.dispatchEvent(new Event("resize")); }  // the charts draw themselves again at the new width
  function back() {
    var was = copy(mine()), at = page();
    save(null);
    clean(content());
    view = null;
    settled();
    UI.toast("The cards are as before.", "ok", { label: "Undo", run: function () { var all = layouts(); all[at] = was; store("cards", all); apply(); settled(); } });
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

  /* ---------- with the mouse or a finger ---------- */
  function mark(cls) { var n = document.createElement("div"); n.className = cls; n.setAttribute("aria-hidden", "true"); n.setAttribute("data-no-i18n", ""); document.body.appendChild(n); return n; }
  function put(n, l, t, w, h) { n.style.transform = "translate(" + Math.round(l) + "px," + Math.round(t) + "px)"; if (w) { n.style.width = Math.round(w) + "px"; n.style.height = Math.round(h) + "px"; } }
  /* Follows the pointer until it is let go. The window listens, not the handle: a page drawn again takes the handle away. */
  function follow(e, on) {
    var x0 = e.clientX, y0 = e.clientY, x = x0, y = y0, id = e.pointerId, began = false, frame = 0;
    function tick() { frame = 0; if (on.move(x, y)) frame = requestAnimationFrame(tick); }
    function move(ev) {
      if (ev.pointerId !== id) return;
      x = ev.clientX; y = ev.clientY;
      if (!began && Math.abs(x - x0) + Math.abs(y - y0) < 6) return;
      if (!began) {
        began = true;
        try { document.body.setPointerCapture(id); } catch (err) { /* the pointer is already gone */ }
        document.body.classList.add("cards-dragging");
        on.start();
      }
      if (!frame) frame = requestAnimationFrame(tick);
    }
    function stop(done) {
      Object.keys(listen).forEach(function (n) { window.removeEventListener(n, listen[n], true); });
      cancelAnimationFrame(frame);
      document.body.classList.remove("cards-dragging");
      if (document.body.hasPointerCapture(id)) document.body.releasePointerCapture(id);
      if (began) on.end(done, x, y);
    }
    var listen = {
      pointermove: move, blur: function (ev) { if (ev.target === window) stop(false); },
      pointerup: function (ev) { if (ev.pointerId === id) { x = ev.clientX; y = ev.clientY; stop(true); } }, pointercancel: function (ev) { if (ev.pointerId === id) stop(false); },
      keydown: function (ev) { if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); stop(false); } }
    };
    Object.keys(listen).forEach(function (n) { window.addEventListener(n, listen[n], true); });
  }
  /* Where the card would go with the pointer here: { of: another piece, at: a side of it }, and the line that shows it. */
  function spotAt(v, k, x, y) {
    var r = {}, half = v.gap / 2, zone = v.zone.getBoundingClientRect(), cs = getComputedStyle(v.zone), seen = fit(v.rows), rows = seen.map(function (row) {
      var names = flat([row]), l = names.map(function (n) { return (r[n] = v.nodes[n].getBoundingClientRect()); });
      return { row: row, first: names[0], fixed: !isCard(names[0]), t: Math.min.apply(null, l.map(function (q) { return q.top; })), b: Math.max.apply(null, l.map(function (q) { return q.bottom; })) };
    });
    var left = zone.left + parseFloat(cs.paddingLeft), right = left + v.wide;
    function across(at, i) { return { of: rows[i].first, at: at, line: [left, (at === "above" ? rows[i].t - half : rows[i].b + half) - 2, right - left, 4] }; }
    var card = v.native.findIndex(function (row) { return isCard(row[0].c[0]); }), head = -1, tail = rows.length;
    v.native.slice(0, card).forEach(function (row) { if (v.nodes[row[0].c[0]].matches(HEAD)) head = Math.max(head, find(seen, row[0].c[0]).r); });
    rows.forEach(function (q, i) { if (v.nodes[q.first].classList.contains("page-pager")) tail = i; });
    var at = rows.findIndex(function (q, i) { return i > head && y < q.b + half; });
    if (at < 0 || at >= tail) return across("below", tail - 1);
    var q = rows[at];
    if (y < q.t - half) return across("above", at);
    if (q.fixed) return across(y < (q.t + q.b) / 2 ? "above" : "below", at);
    if (y < q.t + 10) return across("above", at);
    if (y > q.b - 10) return across("below", at);
    var col = q.row.filter(function (c) { return x < r[c.c[0]].right + half; })[0], name = null, side = "right";
    if (col) name = col.c.filter(function (n) { return y < r[n].bottom + half; })[0]; else name = q.row[q.row.length - 1].c[0];
    if (col && !name) { name = col.c[col.c.length - 1]; side = "bottom"; } else if (col) {
      var p = r[name], fx = (x - p.left) / p.width, fy = (y - p.top) / p.height, near = Math.min(fx, 1 - fx, fy, 1 - fy);
      side = near === fx ? "left" : near === 1 - fx ? "right" : near === fy ? "top" : "bottom";
      var f = find(seen, k);
      if (/left|right/.test(side) && q.row.length >= most() && !(f.r === at && f.col.c.length === 1)) side = fy < 0.5 ? "top" : "bottom";
    }
    if (q.row.length === 1 && /top|bottom/.test(side)) return across(side === "top" ? "above" : "below", at);
    var o = r[name];
    if (side === "left" || side === "right") return { of: name, at: side, line: [(side === "left" ? o.left - half : o.right + half) - 2, q.t, 4, q.b - q.t] };
    return { of: name, at: side, line: [o.left, (side === "top" ? o.top - half : o.bottom + half) - 2, o.width, 4] };
  }
  function drag(card, e) {
    var k = nameOf(card), ghost, line, spot = null, next;
    if (!k) return;
    function aim(x, y) {
      var v = now();
      spot = v && v.nodes[k] ? spotAt(v, k, x, y) : null;
      if (!spot) return v;
      var rows = unfold(v.rows, [k, spot.of]);
      next = drop(rows, k, spot);
      var box = scroller().getBoundingClientRect(), l = spot.line;
      if (same(next, rows) || l[1] + l[3] < box.top || l[1] > box.bottom) spot = null;  // it is already there, or the line is out of sight: no line, no move
      return v;
    }
    follow(e, {
      start: function () {
        var title = card.querySelector("h2");
        ghost = mark("card-ghost");
        ghost.innerHTML = UI.icon("grip");
        ghost.appendChild(document.createTextNode(title ? title.textContent.trim() : card.getAttribute("aria-label") || I18N.t(k)));
        line = mark("card-line");
      },
      move: function (x, y) {
        var box = scroller().getBoundingClientRect(), push = y < box.top + 50 ? -14 : y > box.bottom - 50 ? 14 : 0, was = scroller().scrollTop;
        if (push) scroller().scrollBy({ top: push, behavior: "instant" });
        var v = aim(x, y);
        put(ghost, x + 14, y + 12);
        if (v && v.nodes[k]) v.nodes[k].classList.add("card-moving");
        line.hidden = !spot;
        if (!line.hidden) { var t = Math.max(box.top, spot.line[1]); put(line, spot.line[0], t, spot.line[2], Math.min(box.bottom, spot.line[1] + spot.line[3]) - t); }
        return push && scroller().scrollTop !== was;
      },
      end: function (done, x, y) {
        if (done) aim(x, y);
        ghost.remove();
        line.remove();
        document.querySelectorAll(".card-moving").forEach(function (n) { n.classList.remove("card-moving"); });
        if (!done || !spot) return;
        commit(next, heights());
        var n = view && view.nodes[k];
        if (n) { n.scrollIntoView({ block: "nearest" }); n.classList.add("card-dropped"); setTimeout(function () { n.classList.remove("card-dropped"); }, 900); }
      }
    });
  }
  function stretch(card, e) {
    var k = nameOf(card), r = card.getBoundingClientRect(), body = card.querySelector(":scope > .card-body"), frame, w, h;
    if (!k) return;
    var v = now(), f = find(unfold(v.rows, [k]), k), unit = (v.wide + v.gap) / COLS, natural = r.height + (body ? body.scrollHeight - body.clientHeight : 0);
    var before = f.row.slice(0, f.c).reduce(function (s, c) { return s + c.w; }, 0), next = f.row[f.c + 1];
    var wide = next ? f.col.w + COLS - sum(f.row) + Math.max(0, next.w - slim()) : COLS - before, least = Math.min(slim(), f.col.w);
    follow(e, {
      start: function () { frame = mark("card-frame"); },
      move: function (x, y) {
        w = Math.abs(x - r.right) < 12 ? f.col.w : Math.max(least, Math.min(wide, Math.round((x - r.left + v.gap) / unit)));
        h = Math.abs(y - r.bottom) < 12 ? null : Math.abs(y - r.top - natural) < 14 ? 0 : Math.max(MIN_H, Math.round(y - r.top));
        var high = h === null ? r.height : h || natural;
        put(frame, r.left, r.top, w * unit - v.gap, high);
        frame.textContent = Math.round(w / COLS * 100) + "%" + (h ? " × " + h : "");
      },
      end: function (done, x, y) { if (done) this.move(x, y); frame.remove(); if (done && (w !== f.col.w || h !== null)) resize(k, w, h); }
    });
  }
  document.addEventListener("pointerdown", function (e) {
    if (e.button || !e.target.closest) return;
    var grip = e.target.closest(".card-grip"), size = e.target.closest(".card-size"), card = (grip || size) && (grip || size).closest(".card");
    if (grip) drag(card, e); else if (size) { e.preventDefault(); stretch(card, e); }
  });
  document.addEventListener("dblclick", function (e) {
    var size = e.target.closest && e.target.closest(".card-size"), k = size && nameOf(size.closest(".card"));
    if (k) resize(k, same(unfold(now().rows, [k]), now().rows) ? find(now().native, k).col.w : 0, 0);
  });
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-cards-back]")) back(); });

  /* ---------- with the keyboard ---------- */
  document.addEventListener("keydown", function (e) {
    var grip = e.target.classList && e.target.classList.contains("card-grip") ? e.target : null, side = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!grip || !side || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    e.stopPropagation();
    var card = grip.closest(".card"), k = nameOf(card), said;
    if (!k) return;
    if (!e.shiftKey) {  // it changes place with the card before or after it
      var row = flat(now().rows).filter(isCard), other = row[row.indexOf(k) + side];
      if (other) commit(swap(now().rows, k, other), heights());
      row = flat(now().rows).filter(isCard);
      said = "Card " + (row.indexOf(k) + 1) + " of " + row.length;
    } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      resize(k, find(unfold(now().rows, [k]), k).col.w + side, null);
      said = "Width " + Math.round(find(fit(now().rows), k).col.w / COLS * 100) + "%";
    } else {
      resize(k, 0, card.offsetHeight + side * 40);
      said = "Height " + card.offsetHeight + " pixels";
    }
    card.scrollIntoView({ block: "nearest" });
    grip.focus({ preventScroll: true });
    App.announce(I18N.t(said));
  }, true);

  var due = false;
  watcher = new MutationObserver(function (list) {
    if (due || busy || !list.some(function (m) {  // of the classes only the one of a tab that opens or closes
      return m.type === "childList" || m.attributeName === "hidden" || /\btab-hidden\b/.test(m.oldValue || "") !== m.target.classList.contains("tab-hidden");
    })) return;
    due = true;
    queueMicrotask(function () { due = false; dress(); apply(); });
  });
  watcher.observe(scroller(), { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "class"], attributeOldValue: true });
  var last = 0;
  new ResizeObserver(function (list) {
    var w = Math.round(list[0].contentRect.width);
    if (w === last) return;
    last = w;
    if (mine()) requestAnimationFrame(apply);  // the page may have fewer columns now
  }).observe(scroller());

  window.Cards225 = { apply: apply, back: back, arranged: function () { return !!mine(); }, forget: function () { store("cards", null); if (content()) clean(content()); view = null; }, any: function () { return Object.keys(layouts()).length > 0; } };
})();
