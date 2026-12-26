/* 2.25: the whole console with the keyboard, with a screen reader and on a phone. What is here holds for every page: the
   dialog keeps the focus, arrows move inside tabs and choices, the menu opens over the page, tables become lists. */
(function () {
  "use strict";
  var small = window.matchMedia("(max-width: 700px)"), narrow = window.matchMedia("(max-width: 900px)");
  var CAN = 'a[href], button:not(:disabled), input:not(:disabled):not([type="hidden"]), select:not(:disabled), textarea:not(:disabled), summary, [tabindex]:not([tabindex="-1"])';

  function reachable(root) {
    return Array.prototype.filter.call(root.querySelectorAll(CAN), function (n) { return n.getClientRects().length && getComputedStyle(n).visibility !== "hidden"; });
  }
  function shell() { return document.querySelector(".shell"); }

  /* ---------- dialogs: Tab goes round inside, the page behind cannot be reached ---------- */
  function dialogs() { return document.querySelectorAll("#modal-root > .modal-backdrop"); }
  function still() { shell().inert = dialogs().length > 0; }  // UI.modal calls it when a dialog opens or closes
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Tab") return;
    var open = dialogs(), box = open.length ? open[open.length - 1].querySelector(".modal") : document.body.classList.contains("menu-open") ? document.querySelector(".sidebar") : null;
    if (!box) return;
    var list = reachable(box), first = list[0], last = list[list.length - 1], at = document.activeElement;
    if (!first) { e.preventDefault(); box.focus(); return; }
    if (!box.contains(at) || at === (e.shiftKey ? first : last) || at === box) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
  });

  /* ---------- arrows in tabs and in choices of which one is on ---------- */
  document.addEventListener("keydown", function (e) {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    var one = e.target.closest && e.target.closest('[role="tab"], [role="radio"]');
    var group = one && one.closest(one.getAttribute("role") === "tab" ? '[role="tablist"]' : '[role="radiogroup"]');
    if (!group || one !== e.target) return;
    var role = one.getAttribute("role"), list = reachable(group).filter(function (n) { return n.getAttribute("role") === role; }), i = list.indexOf(one);
    var to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: list.length - 1 }[e.key];
    if (to == null || list.length < 2) return;
    e.preventDefault();
    var next = list[(to + list.length) % list.length], label = group.getAttribute("aria-label"), text = next.textContent;
    next.focus();
    next.click();
    setTimeout(function () {  // the page may have drawn the group again
      if (document.activeElement && document.activeElement !== document.body) return;
      Array.prototype.some.call(document.querySelectorAll('[role="' + role + '"]'), function (n) {
        var g = n.closest('[role="tablist"], [role="radiogroup"]');
        if (n.textContent !== text || !g || g.getAttribute("aria-label") !== label) return false;
        n.focus();
        return true;
      });
    }, 60);
  });

  /* ---------- the same place after the page is read again ---------- */
  function where(content) {
    var at = document.activeElement;
    if (!at || at === content || !content.contains(at)) return null;
    if (at.id) return "#" + CSS.escape(at.id);
    var keys = Array.prototype.filter.call(at.attributes, function (a) { return /^(data-(?!tip)|name$|href$|aria-label$)/.test(a.name) && a.value.length < 200; });
    return at.tagName.toLowerCase() + keys.map(function (a) { return "[" + a.name + '="' + CSS.escape(a.value) + '"]'; }).join("");
  }
  function back(place, content) {
    if (!place || (document.activeElement && document.activeElement !== document.body)) return;
    var n = null;
    try { n = content.querySelector(place); } catch (e) { /* a name that cannot be looked for */ }
    (n || content).focus({ preventScroll: true });
  }

  /* ---------- how many rows a search leaves ---------- */
  var said = null;
  document.addEventListener("input", function (e) {
    var box = e.target.closest && e.target.closest(".dt-search");
    if (!box) return;
    var host = box.closest(".dt-bar") && box.closest(".dt-bar").parentElement;
    clearTimeout(said);
    if (host) said = setTimeout(function () {
      var foot = host.querySelector(".dt-foot span"), empty = host.querySelector("tbody .empty");
      App.announce(empty ? empty.textContent : foot ? foot.textContent : I18N.t(host.querySelectorAll("tbody tr").length + " results"));
    }, 700);
  });

  /* ---------- the menu over the page ---------- */
  function menu(open) {
    var button = document.getElementById("btn-menu"), was = document.body.classList.contains("menu-open");
    if (!button || open === was) return;
    document.body.classList.toggle("menu-open", open);
    button.setAttribute("aria-expanded", String(open));
    document.querySelector(".main").inert = open;
    if (open) (document.querySelector("#nav .active") || document.querySelector("#nav a")).focus(); else button.focus({ preventScroll: true });
  }
  document.addEventListener("click", function (e) {
    if (!e.target.closest) return;
    if (e.target.closest("#btn-menu")) menu(!document.body.classList.contains("menu-open"));
    else if (e.target.closest(".menu-shade") || (narrow.matches && e.target.closest(".sidebar a[href]"))) menu(false);
    else if (e.target.closest('a[href="#content"]')) {  // the address of a page starts with # too: only the focus moves
      e.preventDefault();
      document.getElementById("content").focus();
    }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && document.body.classList.contains("menu-open")) { e.stopImmediatePropagation(); menu(false); } }, true);
  narrow.addEventListener("change", function () { if (!narrow.matches) menu(false); });

  /* ---------- on a phone: tables as lists, and the buttons of a page behind one ---------- */
  function lists() {
    if (!small.matches) return;
    document.querySelectorAll("#content .table, .modal .table, .drawer .table").forEach(function (table) {
      var names = Array.prototype.map.call(table.querySelectorAll("thead th"), function (th) {
        return Array.prototype.filter.call(th.childNodes, function (n) { return n.nodeType === 3; }).map(function (n) { return n.nodeValue; }).join("").trim();
      });
      if (!names.length) return;
      table.classList.add("as-list");
      table.querySelectorAll("tbody tr").forEach(function (tr) {
        var at = 0, name = tr.querySelector(".cell-title"), title = name && name.closest("td");
        Array.prototype.forEach.call(tr.children, function (td) {
          var label = names[at];
          at += td.colSpan || 1;
          if (td.classList.contains("dt-sel") || td.classList.contains("actions") || td.colSpan > 1) return;
          if (!title) title = td;
          if (td === title) td.classList.add("as-title");
          else if (label && td.getAttribute("data-label") !== label) td.setAttribute("data-label", label);
        });
      });
    });
  }
  function fold() {
    document.querySelectorAll("#content .page-actions").forEach(function (bar) {
      if (bar.querySelector(":scope > .more-actions")) return;
      var rest = bar.querySelectorAll(":scope > :not(.btn-primary):not(.pin-page)");
      if (rest.length < 2) return;
      bar.classList.add("folded");
      bar.insertAdjacentHTML("beforeend", '<button type="button" class="btn more-actions" aria-expanded="false" aria-label="Other commands of this page" title="Other commands of this page">' + UI.icon("more") + "</button>");
      bar.lastElementChild.addEventListener("click", function () {
        var open = bar.classList.toggle("open");
        this.setAttribute("aria-expanded", String(open));
      });
    });
  }
  var due = false;
  function tidy() {
    if (due) return;
    due = true;
    queueMicrotask(function () { due = false; fold(); lists(); });
  }
  new MutationObserver(tidy).observe(document.body, { childList: true, subtree: true });
  small.addEventListener("change", function () {
    if (small.matches) lists(); else document.querySelectorAll(".table.as-list").forEach(function (t) { t.classList.remove("as-list"); });
  });
  tidy();

  window.Access = { still: still, where: where, back: back, menu: menu, reachable: reachable };
})();
