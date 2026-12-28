/* 2.29: Settings › This agent › Uninstall. What goes and what stays is read from the PC before anything is asked; the data
   goes only with its own box, never ticked by itself. wmm/uninstall.py does the work, after this console has closed. */
window.Removal = (function () {
  "use strict";
  var esc = UI.esc;

  function list(items) { return '<ul class="removal-list">' + items.filter(Boolean).map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>"; }
  function part(title, items) { return "<h3>" + title + "</h3>" + list(items); }

  function text(f) {
    return '<div class="removal"><p class="modal-text">This console closes and the program is removed from this PC.</p>' +
      part("What goes", ["The program, its shortcuts and its line in Windows › Installed apps",
        f.tasks.length ? "<span>" + f.tasks.length + " tasks in Task Scheduler</span> <span class=\"muted small\">" + esc(f.tasks.join(", ")) + "</span>" : "",
        "The firewall rules of the phone console and of PC sharing", f.decoys ? f.decoys + " decoy files of the ransomware protection" : ""]) +
      part("What stays", ["The changes made to Windows: undo first, from History, the ones you do not want to keep", "Python, because other programs may use it"]) +
      (f.blocked.length ? '<div class="callout callout-warning">' + UI.icon("alert") + "<div><strong>These programs stay without internet.</strong> <span>Give it back first, in Network › Programs, if you still need it:</span> <span>" +
        esc(f.blocked.join(", ")) + "</span></div></div>" : "") +
      '<label class="check removal-data"><input type="checkbox" data-removal-data><span><strong>Delete history, settings and backups too</strong><span class="cell-sub">' +
      "<span>" + esc(UI.formatBytes(f.data_size)) + '</span> · <span class="cell-mono sensitive">' + esc(f.data_dir) + "</span></span>" +
      '<span class="cell-sub">Without them the changes made to Windows can no longer be undone from the console, not even after installing it again.</span></span></label></div>';
  }

  function start(data) {
    return Auth.runExtras([{ risk: data ? "high" : "moderate", kind: "fix" }], App.state.info).then(function (extra) {
      return API.post("/agent/uninstall", Object.assign({ confirmed: true, delete_data: data }, extra));
    }).then(function (r) {
      if (r.preview) { UI.toast("Preview mode: the uninstall was simulated, nothing changed.", "info"); return; }
      (window.Nav224 && Nav224.PANE ? window.parent : window).App.goodbye("Windows Maintenance Manager is being removed", r.kind === "copy" ? "A message says when it is done. You can close this tab."
        : "Windows shows how it goes. You can close this tab.");
    });
  }

  function ask() {
    return API.get("/agent/uninstall").then(function (f) {
      if (f.refusal) return UI.modal("Uninstall Windows Maintenance Manager", '<p class="modal-text">' + esc(f.refusal) + '</p><p class="cell-mono sensitive">' + esc(f.root) + "</p>", [{ label: "Close", cls: "btn-primary" }]);
      return UI.modal("Uninstall Windows Maintenance Manager", text(f), [{ label: "Cancel", cls: "btn-ghost" },
        { label: "Uninstall", cls: "btn-danger", value: function (wrap) { return { data: wrap.querySelector("[data-removal-data]").checked }; } }]).then(function (scelta) { return scelta ? start(scelta.data) : null; });
    }).catch(function (e) { if (e.message !== "cancelled") UI.toast(e.message, "error"); });
  }

  function mount(box) {
    if (!box) return;
    box.innerHTML = '<p class="muted" style="margin-top:0">Removes the program, its schedules and its firewall rules from this PC. The history, the settings and the backups stay, unless you ask to delete them.</p>' +
      UI.button("Uninstall…", "data-removal", "btn-danger", "x");
    box.querySelector("[data-removal]").addEventListener("click", function (e) {
      var b = e.currentTarget;
      b.disabled = true;
      b.classList.add("busy");  // the tasks are read from Windows: a few seconds
      ask().then(function () { b.disabled = false; b.classList.remove("busy"); });
    });
  }

  function allowed() { return !window.Auth || (Auth.can("agent.control") && Auth.can("settings.security")); }
  return { mount: mount, ask: ask, allowed: allowed };
})();
