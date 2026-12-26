/* The tabs of 2.20 in the browser, in Italian, with test data from tests/test_e2e.py:
     node tests/e2e/speed_check.js http://127.0.0.1:PORT TOKEN '{"day": "2026-12-25", "file": "C:\\..."}'
   Slowdowns (ask a time, the day, the electricity), profiles, speed, stress, games, find files, move to another disk.
   Prints JSON: the steps, the failures and the texts that stayed in English. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN] = process.argv.slice(2, 4), DATA = JSON.parse(process.argv[4]);
const failures = [], errors = [];
let steps = 0;

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US" });
  await context.addInitScript(([token]) => {
    sessionStorage.setItem("wmm.token", token);
    ["tourDone", "guidesOff", "i18nAudit"].forEach((k) => localStorage.setItem("wmm." + k, k === "i18nAudit" ? "1" : "true"));
    localStorage.setItem("wmm.lang", JSON.stringify("it"));
  }, [TOKEN]);

  // Every part of the check has its own page of the browser, so they run together.
  async function part(name, hash, run) {
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(name + ": " + e.message));
    const shows = async (selector, text) => {
      steps++;
      await page.waitForFunction(([s, t]) => { const e = document.querySelector(s); return e && e.innerText.toLowerCase().indexOf(t.toLowerCase()) >= 0; }, [selector, text], { timeout: 20000 })
        .catch(async () => failures.push({ step: name, problem: "«" + text + "» is not in " + selector + ": " + (await page.innerText(selector).catch(() => "(missing)")).slice(0, 400) }));
    };
    try {
      await page.goto(BASE + "/#/" + hash);
      await run(page, shows);
    } catch (e) { failures.push({ step: name, problem: String(e.message).slice(0, 400) }); }
    await page.waitForTimeout(300);
    return page.evaluate(() => I18N.misses());
  }

  const misses = await Promise.all([
    part("slowdowns", "performance?tab=slowdowns", async (page, shows) => {
      await page.fill("[data-ask] input[name=day]", DATA.day);
      await page.fill("[data-ask] input[name=time]", "15:33");
      await page.click("[data-ask] button[type=submit]");
      await shows("[data-answer]", "TiWorker");
      await shows("[data-answer]", "Il disco era pieno di lavoro (99%).");
      await shows("[data-day]", "Momenti lenti");
      await page.click("[data-look]");
      await shows("[data-answer]", "%).");
      await shows("[data-energy]", "kWh");
      await page.click("[data-rec-clear]");
      const c = await page.evaluate(() => { const s = getComputedStyle([...document.querySelectorAll(".btn-danger")].pop()); return [s.color, s.backgroundColor]; });
      if (c[0] === c[1]) failures.push({ step: "slowdowns", problem: "the text of a red button has the colour of its background" });
      await page.keyboard.press("Escape");
    }),
    part("profiles", "performance?tab=profiles", async (page, shows) => {
      await shows("[data-sp=profiles]", "Silenzioso");
      await page.click("[data-on=game]");
      await shows("body", "Modalità anteprima: non è stato modificato nulla.");
      await page.fill("[data-trigger] input[name=exe]", "gioco.exe");
      await page.click("[data-trigger] button[type=submit]");
    }),
    part("tests", "performance?tab=tests", async (page, shows) => {
      await page.click("[data-measure]");
      await shows("[data-sp=tests]", "Più veloce della misura precedente");
      await shows("[data-sp=tests]", "La scheda video");
      await page.click("[data-stress] button[type=submit]");
      await page.click(".modal .btn-primary");
      await shows("[data-sp=tests]", "Fermata a 96 °C");
    }),
    part("files", "storage?tab=files", async (page, shows) => {
      await page.fill("[data-find] input[name=q]", "bilancio");
      await page.click("[data-find] button[type=submit]");
      await shows("[data-found]", "bilancio.xlsx");
      await page.click("[data-who]");
      await shows("[data-locked]", "EXCEL.EXE");
      await page.click("[data-ver]");
      await shows("[data-versions]", "Copia qui");
    }),
    part("move", "storage?tab=move", async (page, shows) => {
      await page.click("[data-move-find]");
      await shows("[data-move-list]", "Heavy Game");
      await page.click("[data-move]");
      await page.click(".modal .btn-primary");
      await shows(".modal", "Non aprirla fino alla fine");
      await page.click(".modal .btn-primary");
      await shows("body", "Modalità anteprima: non è stato modificato nulla.");
    })
  ]);
  if (errors.length) failures.push({ step: "scripts", problem: errors.slice(0, 3).join(" | ") });
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: Array.from(new Set([].concat(...misses))).sort() }));
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String(e && e.stack || e) }] })); process.exit(2); });
