/* 2.29: Settings › This agent › Uninstall, in Italian, against an agent in preview mode whose installation is pretended:
     node tests/e2e/removal_check.js http://127.0.0.1:PORT TOKEN [folder for pictures]
   What goes and what stays, no by default for the data, Cancel, Uninstall, the same from the search (Ctrl K), the width of a
   phone. Prints JSON like agents_check.js. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN, PICTURES] = process.argv.slice(2, 5);
const failures = [], errors = [], sent = [];
let steps = 0, step = "start";

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US" });
  context.setDefaultTimeout(12000);
  await context.addInitScript(([token]) => {
    sessionStorage.setItem("wmm.token", token);
    ["tourDone", "guidesOff"].forEach((k) => localStorage.setItem("wmm." + k, "true"));
    localStorage.setItem("wmm.i18nAudit", "1");
    localStorage.setItem("wmm.lang", JSON.stringify("it"));
  }, [TOKEN]);
  const page = await context.newPage();
  page.on("pageerror", (e) => errors.push(step + ": " + e.message));
  page.on("request", (r) => { if (r.method() === "POST" && /\/agent\/uninstall$/.test(r.url())) sent.push(JSON.parse(r.postData())); });
  const check = (ok, problem) => { steps++; if (!ok) failures.push({ step: step, problem: problem }); };
  const shows = async (selector, text) => {
    steps++;
    await page.waitForFunction(([s, t]) => { const e = document.querySelector(s); return e && e.innerText.indexOf(t) >= 0; }, [selector, text])
      .catch(async () => { throw new Error("«" + text + "» is not in " + selector + ": " + (await page.innerText(selector, { timeout: 500 }).catch(() => "(missing)")).slice(0, 600)); });
  };
  const picture = async (name) => { if (PICTURES) { await page.waitForTimeout(300); await page.screenshot({ path: PICTURES + "/" + name + ".png" }); } };
  const gone = () => page.waitForFunction(() => !document.querySelector(".modal"));

  try {
    step = "card";
    await page.goto(BASE + "/#/settings?s=agent");
    await shows("#program-removal", "Cronologia, impostazioni e backup restano");
    await page.locator("#program-removal").scrollIntoViewIfNeeded();
    await picture("removal-card");

    step = "what goes and what stays";
    await page.click("[data-removal]");
    await shows(".modal", "Disinstalla Windows Maintenance Manager");
    for (const t of ["2 attività nell'Utilità di pianificazione", "WMM-Autostart, WMM-Schedule-1", "4 file trappola", "Le modifiche fatte a Windows: annulla prima", "game.exe", "12,0 MB"]) await shows(".modal", t);
    check(!await page.isChecked("[data-removal-data]"), "the box of the data is already ticked");
    await picture("removal-question");
    await page.locator(".modal-foot button", { hasText: "Annulla" }).click();
    await gone();
    check(sent.length === 0, "Cancel asked for the removal");

    step = "the data stays";
    await page.click("[data-removal]");
    await page.locator(".modal-foot .btn-danger").click();
    await shows("#toasts", "Modalità anteprima: la disinstallazione");
    check(JSON.stringify(sent[0]) === '{"confirmed":true,"delete_data":false}', "sent " + JSON.stringify(sent[0]));

    step = "the rules of the runs";  // Settings › Runs: a reason, and the name of the PC for what cannot be undone
    const rules = (on) => page.evaluate(([token, on]) => fetch("/api/v1/app-settings", { method: "PUT", headers: { "Content-Type": "application/json", "X-WMM-Token": token },
      body: JSON.stringify({ require_reason: on, confirm_high_with_name: on }) }).then((r) => r.status), [TOKEN, on]);
    check(await rules(true) === 200, "the rules were not saved");
    await page.reload();
    await page.click("[data-removal]");
    await page.check("[data-removal-data]");
    await page.locator(".modal-foot .btn-danger").click();
    await shows(".modal", "Prima di eseguire");
    await page.locator(".modal-foot button", { hasText: "Annulla" }).click();
    await gone();
    await page.waitForTimeout(300);
    check(sent.length === 1 && !await page.locator(".toast-error, .toast.error").count(), "Cancel of the reason asked for the removal, or showed an error");
    check(await rules(false) === 200, "the rules were not taken back");
    await page.reload();  // the page read the rules when it opened

    step = "the data goes, from the search";
    await page.goto(BASE + "/#/dashboard");
    await page.waitForSelector("#content .card");
    await page.keyboard.press("Control+k");
    await page.keyboard.type("disinstalla windows");
    await page.locator("[role=option], .palette-item", { hasText: "Disinstalla Windows Maintenance Manager" }).first().click();
    await page.check("[data-removal-data]");
    await page.setViewportSize({ width: 375, height: 800 });
    check(await page.evaluate(() => { const m = document.querySelector(".modal"); return m.scrollWidth - m.clientWidth <= 1 && m.getBoundingClientRect().right <= innerWidth; }), "the question is wider than a phone");
    await picture("removal-phone");
    await page.locator(".modal-foot .btn-danger").click();
    await gone();
    await page.waitForTimeout(300);
    check(JSON.stringify(sent[1]) === '{"confirmed":true,"delete_data":true}', "sent " + JSON.stringify(sent[1]));
    check(!await page.locator(".stopped-card").count(), "the preview says that the console is closing");
  } catch (e) { failures.push({ step: step, problem: String(e && e.message || e) }); await picture("removal-failed"); }

  check(errors.length === 0, "script errors: " + errors.join(" | "));
  const misses = await page.evaluate(() => I18N.misses());
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: misses }));
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: steps, failures: [{ step: "runner", problem: String(e && e.stack || e) }], misses: [] })); });
