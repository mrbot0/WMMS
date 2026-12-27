/* 2.26: the language, asked once at the first start, before anything else (the sign-in too). The page arrives from the
   agent with data-lang-ask when nobody chose yet; the answer is kept by the agent, so every other browser, the phone, the
   icon next to the clock and the alerts speak it too. Settings › App changes it, Settings › Appearance only for this browser. */
(function () {
  "use strict";
  var root = document.documentElement, LANGS = [["it", "Italiano", "Usa la console in italiano"], ["en", "English", "Use the console in English"]];

  function here(lang) { try { localStorage.setItem("wmm.lang", JSON.stringify(lang)); } catch (e) { /* storage unavailable */ } }
  function save(lang) {
    if (!API.hasToken()) { here(lang); return Promise.resolve(); }  // a page opened without its key cannot write on the PC
    return API.post("/language", { lang: lang }).then(null, function (e) { if (e.status !== 409) here(lang); });
  }

  function ask(proposed) {
    return new Promise(function (resolve) {
      var box = document.createElement("div");
      box.className = "auth-overlay";
      box.id = "language-overlay";
      box.setAttribute("data-no-i18n", "");  // both languages, whatever the page speaks
      box.innerHTML = '<div class="auth-card lang-card" role="dialog" aria-modal="true" aria-labelledby="lang-title" aria-describedby="lang-later">' +
        '<div class="auth-brand">' + UI.icon("globe") + '<strong>Windows Maintenance Manager</strong></div>' +
        '<h2 id="lang-title"><span lang="it">Scegli la lingua</span><span lang="en">Choose your language</span></h2>' +
        '<div class="lang-choices">' + LANGS.map(function (l) {
          return '<button type="button" class="lang-choice" data-lang-choice="' + l[0] + '" lang="' + l[0] + '"><span class="lang-code" aria-hidden="true">' + l[0].toUpperCase() +
            "</span><span><strong>" + l[1] + "</strong><small>" + l[2] + "</small></span></button>";
        }).join("") + "</div>" +
        '<p id="lang-later" class="muted small"><span lang="it">Si cambia quando vuoi in Impostazioni › App.</span><br><span lang="en">Change it whenever you like in Settings › App.</span></p></div>';
      document.body.appendChild(box);
      var buttons = Array.from(box.querySelectorAll("button"));
      (box.querySelector('[data-lang-choice="' + proposed + '"]') || buttons[0]).focus();
      box.addEventListener("keydown", function (e) {
        var i = buttons.indexOf(document.activeElement), step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1, Tab: e.shiftKey ? -1 : 1 }[e.key];
        if (!step) return;
        e.preventDefault();  // the page behind is not there yet
        buttons[(i + step + buttons.length) % buttons.length].focus();
      });
      box.addEventListener("click", function (e) {
        var b = e.target.closest("[data-lang-choice]");
        if (!b || box.hasAttribute("data-saving")) return;
        var lang = b.getAttribute("data-lang-choice");
        box.setAttribute("data-saving", "");
        b.setAttribute("aria-busy", "true");
        save(lang).then(function () {
          if (lang !== I18N.lang()) { API.reload(); return; }
          root.removeAttribute("data-lang-ask");
          box.remove();
          resolve();
        });
      });
    });
  }

  window.Language = {
    ready: function () {
      var proposed = root.getAttribute("data-lang-ask");
      if (!proposed || root.classList.contains("pane")) return Promise.resolve();
      if (I18N.choice() === "auto") return ask(proposed);
      if (API.hasToken()) API.post("/language", { lang: I18N.choice() }).then(null, function () { /* asked again by the next browser */ });
      return Promise.resolve();  // this browser already chose, in Settings › Appearance
    }
  };
})();
