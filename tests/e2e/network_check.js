/* The tabs of 2.21 in the browser, in Italian, with test data from tests/test_e2e.py:
     node tests/e2e/network_check.js http://127.0.0.1:PORT TOKEN
   Programs (periods, block, allow), connection (the path, encrypted DNS), at home (speed between two PCs, waking a PC, the
   Wi-Fi card), the same at the width of a phone, and a page left while it loads. Prints JSON like speed_check.js. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN] = process.argv.slice(2, 4);
const failures = [], errors = [];
let steps = 0;

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US" });
  context.setDefaultTimeout(15000);
  await context.addInitScript(([token]) => {
    sessionStorage.setItem("wmm.token", token);
    ["tourDone", "guidesOff", "i18nAudit"].forEach((k) => localStorage.setItem("wmm." + k, k === "i18nAudit" ? "1" : "true"));
    localStorage.setItem("wmm.lang", JSON.stringify("it"));
  }, [TOKEN]);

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
  const PREVIEW = "Modalità anteprima: non è stato modificato nulla.";

  const misses = await Promise.all([
    part("programs", "network?tab=programs", async (page, shows) => {
      await shows("[data-usage]", "Gioco Pesante");
      await shows("[data-usage]", "senza internet");
      await shows("[data-usage]", "Parte di Windows");
      await shows("[data-now]", "↓");
      await shows("[data-blocked]", "Windows Firewall è spento");
      await page.click("[data-days='7']");
      await shows("[data-usage]", "Gioco Pesante");
      await page.click("[data-usage] [data-block]");
      await shows(".modal", "Puoi consentirlo di nuovo da qui.");
      await page.click(".modal .btn-danger");
      await shows("body", PREVIEW);
      await page.click("[data-usage] [data-allow]");
    }),
    part("connection", "network?tab=connection", async (page, shows) => {
      await page.click("[data-trace] button[type=submit]");
      await shows("[data-steps]", "Il ritardo inizia dal tuo operatore: 79 ms");
      await shows("[data-steps]", "Non risponde");
      await shows("[data-dns]", "Quad9");
      await page.click("[data-doh] button[type=submit]");
      await page.click(".modal .btn-primary");
      await shows("body", PREVIEW);
      await shows("[data-plus-host]", "Internet non funziona?");
    }),
    part("home", "network?tab=home", async (page, shows) => {
      await shows("[data-wait]", "4821 9930");
      await page.fill("[data-lan] input[name=address]", "192.168.1.20");
      await page.fill("[data-lan] input[name=code]", "4821 9930");
      await page.click("[data-lan] button[type=submit]");
      await shows("[data-result]", "La frena il Wi-Fi dell'altro PC");
      await shows("[data-wake-list]", "STUDIO");
      await page.click("[data-wake]");
      await shows("[data-wake-state]", "È acceso");
      await shows("[data-wake-this]", "Intel I225");
      await page.click("[data-wake-this] .switch");
      await shows(".modal", "la connessione cade per qualche secondo");
      await page.keyboard.press("Escape");
      await page.click("[data-wifi] button[type=submit]");
      await shows(".modal", "pa:ss1234");
      steps++;
      if (!(await page.$(".modal .net-qr svg"))) failures.push({ step: "home", problem: "the Wi-Fi card has no code" });
    }),
    part("phone", "network?tab=programs", async (page, shows) => {
      await page.setViewportSize({ width: 375, height: 812 });
      for (const [tab, box, text] of [["programs", "[data-usage]", "Gioco Pesante"], ["connection", "[data-dns]", "Quad9"], ["home", "[data-wake-list]", "STUDIO"]]) {
        await page.waitForSelector("[data-page-tab=" + tab + "]", { state: "attached" });
        await page.evaluate((t) => document.querySelector("[data-page-tab=" + t + "]").click(), tab);
        if (tab === "connection") { await page.click("[data-trace] button[type=submit]"); await shows("[data-steps]", "operatore"); }
        await shows(box, text);
        const wide = await page.evaluate(() => { const s = document.getElementById("scroller"); return s.scrollWidth - s.clientWidth; });
        if (wide > 1) failures.push({ step: "phone", problem: tab + " is " + wide + " px wider than the screen" });
      }
    }),
    part("a page left while it loads", "dashboard", async (page) => {
      await page.waitForFunction(() => window.App && App.state && App.state.info, null, { timeout: 20000 });
      await page.evaluate(() => {  // a slow page: its answer arrives when another one is already open
        const slow = window.Pages.hardware;
        window.Pages.hardware = Object.assign({}, slow, { render: (el) => new Promise((ok) => setTimeout(() => { el.innerHTML = "<p id='late'>late</p>"; ok(); }, 900)) });
        location.hash = "#/hardware";
        setTimeout(() => { location.hash = "#/network?tab=home"; }, 200);
      });
      await page.waitForSelector("[data-net=home]", { timeout: 20000 });
      await page.waitForTimeout(1200);
      steps++;
      if (await page.$("#late")) failures.push({ step: "race", problem: "the page left while loading was written over the new one" });
      if (!(await page.$("[data-net=home]"))) failures.push({ step: "race", problem: "the new page is gone" });
    })
  ]);
  if (errors.length) failures.push({ step: "scripts", problem: errors.slice(0, 3).join(" | ") });
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: Array.from(new Set([].concat(...misses))).sort() }));
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String(e && e.stack || e) }] })); process.exit(2); });
