/* The page Agents (2.27) in the browser, in Italian, on the pretend PC of tests/test_e2e.py:
     node tests/e2e/agents_check.js http://127.0.0.1:PORT TOKEN [folder for pictures]
   From off to on, a look, yes, no, details, the playbook, History, stop, and the same at the width of a phone. Prints JSON
   like privacy_check.js. The steps follow one another, because each one needs what the one before it did: the first that fails ends the check. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN, PICTURES] = process.argv.slice(2, 5);
const failures = [], errors = [];
let steps = 0, step = "start";

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US" });
  context.setDefaultTimeout(12000);
  await context.addInitScript(([token]) => {
    sessionStorage.setItem("wmm.token", token);
    ["tourDone", "guidesOff", "i18nAudit"].forEach((k) => localStorage.setItem("wmm." + k, k === "i18nAudit" ? "1" : "true"));
    localStorage.setItem("wmm.autoDrawer", "false");
    localStorage.setItem("wmm.lang", JSON.stringify("it"));
  }, [TOKEN]);
  const page = await context.newPage();
  page.on("pageerror", (e) => errors.push(step + ": " + e.message));

  const check = (ok, problem) => { steps++; if (!ok) failures.push({ step: step, problem: problem }); };
  const shows = async (selector, text) => {
    steps++;
    await page.waitForFunction(([s, t]) => { const e = document.querySelector(s); return e && e.innerText.toLowerCase().indexOf(t.toLowerCase()) >= 0; }, [selector, text])
      .catch(async () => { throw new Error("«" + text + "» is not in " + selector + ": " + (await page.innerText(selector, { timeout: 500 }).catch(() => "(missing)")).slice(0, 500)); });
  };
  const picture = async (name) => { if (PICTURES) { await page.waitForTimeout(300); await page.screenshot({ path: PICTURES + "/" + name + ".png" }); } };
  const waiting = (id) => page.locator(".ag-item", { hasText: id });
  const narrow = async (what) => {
    await page.waitForFunction(() => { const s = document.getElementById("scroller"); return s.scrollWidth - s.clientWidth <= 1; }, null, { timeout: 4000 }).catch(() => 0);
    const wide = await page.evaluate(() => { const s = document.getElementById("scroller"); return s.scrollWidth - s.clientWidth; });
    check(wide <= 1, what + " is " + wide + " px wider than the screen");
  };

  try {
    step = "off";
    await page.goto(BASE + "/#/agents");
    await shows("#page-title", "Agenti");
    await shows("[data-agents]", "Gli agenti sono spenti");
    await shows("[data-agents]", "Da solo, se lo permetti");
    check(await page.locator("[data-look]").count() === 0, "a look can be asked while the agents are off");
    await picture("1-off");

    step = "turn on";
    await page.click("[data-on]");
    await shows(".modal", "Elimina");  // the exact list of what is done alone
    await shows(".modal", "te lo chiede sempre");
    await picture("2-turn-on");
    await page.selectOption(".modal select[data-area=storage]", "propose");
    check(!(await page.locator(".modal .ag-choice").first().locator("[data-alone]").isVisible()), "an agent that only proposes still lists what it does alone");
    await page.selectOption(".modal select[data-area=network]", "off");
    await page.click(".modal .btn-primary");
    await shows("[data-agents]", "Gli agenti non hanno ancora guardato");
    check(await page.locator("[data-mode][aria-checked=true]").evaluateAll((l) => l.map((b) => b.dataset.mode).join()) === "propose,off,safe", "the choices of the dialog were not kept");

    step = "look";
    await page.click("[data-look]");
    await shows("[data-agents]", "Le cache dei browser occupano 1,0 GB");
    await page.waitForFunction(() => !document.querySelector("[data-look]").disabled);
    await shows("[data-agents]", "Toglie qualcosa");
    await shows("[data-agents]", "Windows tiene 1,5 GB di file di aggiornamento");
    await shows("[data-agents]", "L'agente, da solo");
    await shows("[data-agents]", "Rimandate");
    await shows("[data-agents]", "Stavi usando il PC");
    await shows("[data-agents]", "Ultima analisi rapida 30 giorni fa");
    await shows("[data-agents]", "Le firme hanno 9 giorni");
    check(/^data$/i.test(await page.innerText("[data-agents] .table th")), "the column of the dates is not «Data»: " + await page.innerText("[data-agents] .table th"));
    check(Number(await page.innerText("#nav a[href='#/agents'] .nav-score")) === await page.locator("[data-yes]").count() - 1, "the number in the menu is not the one of the proposals that wait");
    await picture("3-waiting");
    await page.evaluate(() => { document.getElementById("scroller").scrollTop = 1200; });
    await picture("4-below");

    step = "details";
    await page.evaluate(() => { document.getElementById("scroller").scrollTop = 0; });
    await waiting("cache dei browser").getByText("Dettagli").click();
    for (const t of ["Che cosa ci guadagni", "Che cosa puoi notare", "Come tornare indietro", "Meglio aspettare", "Stai usando il PC, e lo noterai", "Perché non parte da sola"]) await shows(".modal", t);
    await picture("5-details");
    await page.keyboard.press("Escape");

    step = "no";
    await waiting("Assistenza remota").locator("[data-no]").click();
    await shows("body", "L'agente non lo chiederà più per trenta giorni");
    await shows("[data-agents]", "Hai detto no");
    check(await waiting("Assistenza remota").locator("[data-yes]").count() === 0, "a proposal refused still waits");
    await page.click("[data-rethink]");
    await page.waitForFunction(() => !document.querySelector("[data-rethink]"));

    step = "yes";
    await waiting("cache dei browser").locator("[data-yes]").click();
    await shows(".modal", "Chiudi prima i browser");
    await picture("6-confirm");
    await page.click(".modal .btn-primary");
    await page.waitForFunction(() => Array.from(document.querySelectorAll("[data-agents] .table tr")).some((r) => /cache dei browser/i.test(r.innerText) && /Tu/.test(r.innerText)));
    check(await waiting("cache dei browser").locator("[data-yes]").count() === 0, "an action already run still waits");

    step = "the playbook";
    await page.click("[data-book=storage]");
    await shows(".modal", "Che cosa sa l'agente");
    const entry = page.locator(".modal .ag-entry", { hasText: "Non di nuovo prima di" }).first();
    await page.locator(".modal .ag-entry summary").first().click();
    await picture("7-playbook");
    await page.locator(".modal [data-entry='storage.wer']").evaluate((s) => { s.closest("details").open = true; });
    await page.selectOption(".modal [data-entry='storage.wer']", "off");
    await shows("body", "Salvato");
    check(await page.locator(".modal [data-entry='storage.browser_cache'] option").count() === 2, "an action that always asks offers more than two choices");
    check(!!(await entry.count()), "the entries do not say when the action may run again");
    await page.keyboard.press("Escape");

    step = "a mode";
    await page.click("[data-mode=safe][data-area=storage]");
    await shows(".modal", "Fa queste da solo");
    await page.keyboard.press("Escape");
    check(await page.getAttribute("[data-mode=propose][data-area=storage]", "aria-checked") === "true", "the mode changed without the yes");
    await page.focus("[data-mode=propose][data-area=storage]");
    await page.keyboard.press("ArrowLeft");
    check(await page.evaluate(() => document.activeElement.dataset.mode) === "off", "the arrows do not move between the choices");
    await page.click("[data-mode=off][data-area=storage]");
    await page.waitForFunction(() => document.querySelector("[data-mode=off][data-area=storage]").getAttribute("aria-checked") === "true");

    step = "history";
    await page.evaluate(() => { location.hash = "#/history"; });
    await shows("#runs-table", "Agente");
    await shows("#runs-table", "con il tuo sì");
    await shows("#runs-table", "da solo");
    await picture("8-history");

    step = "stop";
    await page.evaluate(() => { location.hash = "#/agents"; });
    await page.click("[data-stop]");
    await shows("[data-agents]", "Gli agenti sono spenti");
    check(await page.locator("#nav a[href='#/agents'] .nav-score").count() === 0, "the menu still counts proposals");

    step = "phone";
    await page.setViewportSize({ width: 375, height: 812 });
    await narrow("the page of the agents off");
    await page.click("[data-on]");
    await page.click(".modal .btn-primary");
    await shows("[data-agents]", "Ti aspettano");
    await narrow("the page of the agents on");
    await picture("9-phone");
  } catch (e) { failures.push({ step: step, problem: String(e.message).slice(0, 500) }); await picture("failed"); }
  if (errors.length) failures.push({ step: "scripts", problem: errors.slice(0, 3).join(" | ") });
  const misses = await page.evaluate(() => I18N.misses()).catch(() => []);
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: misses.sort() }));
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String(e && e.stack || e) }] })); process.exit(2); });
