/* Client for the local agent API (/api/v1). Every write carries the session token. */
(function () {
  "use strict";
  // Buttons with data-api-download="/path" download through API.download (2.9: the session travels with it).
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-api-download]");
    if (!b) return;
    e.preventDefault();
    var path = b.getAttribute("data-api-download");
    window.API.download(path, "wmm" + path.replace(/[^\w.]+/g, "-")).catch(function (err) { if (window.UI) UI.toast(err.message, "error"); });
  });
  /* The page beside another one (2.24) keeps no key: it uses the connection of the big window. There is one key in one
     place, so a lock after a while without use, a sign-out or an update of the console stops both pages at once. */
  if (document.documentElement.classList.contains("pane")) { window.API = window.parent.API; return; }

  // The agent opens the console with #k=<token>; keep it for this tab and drop it from the address bar.
  var TOKEN = "";
  var found = /[#&]k=([0-9a-f]{32})/.exec(location.hash);
  var wanted = /&p=([a-z-]+(?:\?tab=[\w-]+)?)$/.exec(location.hash);  // the icon next to the clock opens a given page
  try {
    if (found) sessionStorage.setItem("wmm.token", found[1]);
    TOKEN = sessionStorage.getItem("wmm.token") || "";
  } catch (e) { /* storage unavailable */ }
  if (found) {
    TOKEN = TOKEN || found[1];
    history.replaceState(null, "", location.pathname + location.search + "#/" + (wanted ? wanted[1] : "dashboard"));
  }
  var BASE = "/api/v1";
  var GET_TIMEOUT_MS = 5 * 60 * 1000;
  // With accounts on (2.9) every request also carries the session of the signed-in user (kept for this tab).
  var SESSION = "";
  try { SESSION = sessionStorage.getItem("wmm.session") || ""; } catch (e) { /* storage unavailable */ }
  function setSession(value) {
    SESSION = value || "";
    try { if (SESSION) sessionStorage.setItem("wmm.session", SESSION); else sessionStorage.removeItem("wmm.session"); } catch (e) { /* storage unavailable */ }
  }
  function setToken(value) {
    TOKEN = value || "";
    try { if (TOKEN) sessionStorage.setItem("wmm.token", TOKEN); else sessionStorage.removeItem("wmm.token"); } catch (e) { /* storage unavailable */ }
  }

  /* While the console is replaced nobody is behind the port, and another program could take it: nothing secret is sent,
     and nothing secret stays where a page served by that program could read it. */
  var HELD = false;
  function hold() {
    HELD = true;
    try { sessionStorage.removeItem("wmm.token"); sessionStorage.removeItem("wmm.session"); } catch (e) { /* storage unavailable */ }
  }
  function release(token) {
    HELD = false;
    setToken(token);
    setSession(token ? SESSION : "");
  }
  /* Does the console on this address know the key? It answers a random question that only the key can solve. */
  function proves(key) {
    var hex = function (bytes) { return Array.prototype.map.call(new Uint8Array(bytes), function (b) { return ("0" + b.toString(16)).slice(-2); }).join(""); };
    var nonce = hex(crypto.getRandomValues(new Uint8Array(16))), text = new TextEncoder();
    return fetch(BASE + "/agent/proof?nonce=" + nonce, { cache: "no-store" }).then(function (r) {
      if (!r.ok) return false;
      return Promise.all([r.json(), crypto.subtle.importKey("raw", text.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]).then(function (k) {
        return crypto.subtle.sign("HMAC", k, text.encode("wmm-proof:" + nonce));
      })]).then(function (x) { return x[0].proof === hex(x[1]); });
    });
  }

  // Reads about people (permissions.py, PERSONAL) carry the key like a change does; the others never send it around.
  var PERSONAL = /^\/(usage|privacy\/uses|printers|agents)\b/;
  function request(method, path, body) {
    if (HELD) return Promise.reject(new Error("The console is being updated."));
    var options = { method: method, headers: { "Accept": "application/json" }, credentials: "same-origin" };
    if (method !== "GET" || PERSONAL.test(path)) options.headers["X-WMM-Token"] = TOKEN;
    if (SESSION) options.headers["X-WMM-Session"] = SESSION;
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    // A read that hangs (agent busy or stuck) ends with a clear message instead of a page that loads forever.
    var timer = null;
    if (method === "GET" && window.AbortController) {
      var abort = new AbortController();
      options.signal = abort.signal;
      timer = setTimeout(function () { abort.abort(); }, GET_TIMEOUT_MS);
    }
    return send(path, options, method === "GET" ? 1 : 0).then(function (response) {
      if (timer) clearTimeout(timer);
      return response.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
        if (!response.ok) {
          var message = (data && data.error) || ("Request failed (" + response.status + ")");
          // Permission problems open a guided dialog (request access / restart as administrator).
          if (response.status === 401 && !/\/auth\//.test(path)) {
            window.dispatchEvent(new CustomEvent("wmm-signin"));
          } else if (response.status === 403 && /token/i.test(message)) {
            setToken("");
            message = "This window is not connected to the agent. Use Request access to connect it.";
            window.dispatchEvent(new CustomEvent("wmm-unauthorized"));
          } else if (response.status === 409 && /administrator rights/i.test(message)) {
            window.dispatchEvent(new CustomEvent("wmm-need-admin"));
          } else if (data && data.error && response.status >= 404) {
            message += " (HTTP " + response.status + ")";  // helps support tell "not found" from an agent error
          }
          var error = new Error(message);
          error.status = response.status;
          throw error;
        }
        return data;
      });
    }, function (e) {
      if (timer) clearTimeout(timer);
      if (e && e.name === "AbortError") throw new Error("The agent did not answer within " + GET_TIMEOUT_MS / 60000 + " minutes. Try again or restart it.");
      throw new Error("The agent is not reachable. Make sure Windows Maintenance Manager is still running.");
    });
  }
  /* Reads are retried once after a network failure (the agent restarting, a dropped keep-alive connection);
     writes never are, so nothing runs twice. */
  function send(path, options, retries) {
    return fetch(BASE + path, options).catch(function (e) {
      if (!retries || (e && e.name === "AbortError")) throw e;
      return new Promise(function (resolve) { setTimeout(resolve, 800); }).then(function () { return send(path, options, retries - 1); });
    });
  }

  window.API = {
    hold: hold, release: release, proves: proves, held: function () { return HELD; },
    get: function (path) { return request("GET", path); },
    post: function (path, body) { return request("POST", path, body === undefined ? {} : body); },
    patch: function (path, body) { return request("PATCH", path, body); },
    put: function (path, body) { return request("PUT", path, body); },
    del: function (path) { return request("DELETE", path); },
    url: function (path) { return BASE + path; },
    hasToken: function () { return !!TOKEN; },
    reload: function () { location.reload(); },  // the whole window, also when the page beside asks
    setSession: setSession,
    // A file from the agent, with the session (a plain link would not carry it).
    // With a body it is a POST (2.11: the backup of the central server needs its password).
    download: function (path, name, body) {
      var headers = { "Accept": "*/*" };
      if (HELD) return Promise.reject(new Error("The console is being updated."));
      if (SESSION) headers["X-WMM-Session"] = SESSION;
      if (body !== undefined || PERSONAL.test(path)) headers["X-WMM-Token"] = TOKEN;
      var options = { headers: headers, credentials: "same-origin" };
      if (body !== undefined) {
        options.method = "POST";
        headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
      }
      return fetch(BASE + path, options).then(function (r) {
        if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(j.error || ("Download failed (" + r.status + ")")); });
        return r.blob();
      }).then(function (blob) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = name;
        document.body.appendChild(a);
        a.click();
        setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      });
    },
    setToken: setToken
  };
})();
