/* The tabs of 2.22 in the browser, in Italian, with test data from tests/test_e2e.py:
     node tests/e2e/privacy_check.js http://127.0.0.1:PORT TOKEN
   Privacy (uses, permissions, stolen password), quarantine, several programs uninstalled, packs and the file of the old PC,
   updates and drivers, the same at the width of a phone. Prints JSON like network_check.js. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN] = process.argv.slice(2, 4);
const failures = [], errors = [];
let steps = 0;

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US", acceptDownloads: true });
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
      await page.waitForFunction(([s, t]) => { const e = document.querySelector(s); return e && e.innerText.toLowerCase().indexOf(t.toLowerCase()) >= 0; }, [selector, text], { timeout: 12000 })
        .catch(async () => failures.push({ step: name, problem: "«" + text + "» is not in " + selector + ": " + (await page.innerText(selector).catch(() => "(missing)")).slice(0, 400) }));
    };
    try {
      await page.goto(BASE + "/#/" + hash);
      await run(page, shows);
    } catch (e) { failures.push({ step: name, problem: String(e.message).slice(0, 400) }); }
    await page.waitForTimeout(300);
    return page.evaluate(() => I18N.misses());
  }
  const check = (name, ok, problem) => { steps++; if (!ok) failures.push({ step: name, problem: problem }); };

  const misses = await Promise.all([
    part("privacy", "security?tab=privacy", async (page, shows) => {
      await shows("[data-uses]", "In uso adesso");
      await shows("[data-uses]", "7 volte");
      await shows("[data-uses]", "Rifiutato da Windows");
      await page.click("[data-use=location]");
      check("privacy", !(await page.innerText("[data-uses] table")).includes("Zoom"), "the filter keeps the other uses");
      await page.click("[data-perm]");
      await shows(".modal", "Consentito dall'amministratore");
      await page.click(".modal [data-pick='on:location']");
      await shows("body", "Bloccato per tutti. L'app se ne accorge");
      const sent = [];
      page.on("request", (r) => { if (r.url().endsWith("/privacy/password")) sent.push(r.postData()); });
      await page.fill("[data-c] input", "password");
      await page.click("[data-c] button");
      await shows("[data-answer]", "Questa password è stata rubata");
      await shows("[data-answer]", "Compare 9.545.824 volte");
      check("privacy", sent.length === 1 && sent[0] === '{"start":"5BAA6"}', "more than five characters left the page: " + sent.join());
      await page.fill("[data-c] input", "un'altra password");
      await page.click("[data-c] button");
      await shows("[data-answer]", "non è tra quelle rubate");
    }),
    part("quarantine", "security?tab=overview", async (page, shows) => {
      await page.click("[data-susp-q]");
      await shows(".modal", "Metti spia.exe in quarantena");
      await page.click(".modal .btn-danger");
      await shows("[data-quarantine]", "Rimetti a posto");
      await page.click("[data-q-back]");
      await page.click(".modal .btn-danger");
      await shows("body", "Il programma è tornato nella sua cartella.");
    }),
    part("programs", "apps?tab=programs", async (page, shows) => {
      await page.waitForSelector("#apps-table [data-sel]");
      for (const name of ["Alfa", "Beta", "Gamma Runtime", "Delta"]) await page.locator("#apps-table tr", { hasText: name }).locator("[data-sel]").first().check();
      await page.click("#apps-table [data-bulk]");
      await shows(".modal", "Disinstalla 3 programmi");
      await shows(".modal", "1 apre una sua finestra");
      await shows(".modal", "possono averne bisogno: Gamma Runtime");
      await shows(".modal", "1 senza disinstallazione resta fuori");
      await page.click(".modal .btn-danger");
      await shows("[data-bulk-panel]", "In corso");
      await shows("[data-bulk-panel]", "Passa al prossimo");
      await shows("[data-bulk-panel]", "Cosa è rimasto");
      await shows("[data-bulk-panel]", "si è chiusa senza rimuoverlo");
      check("programs", await page.evaluate(() => Array.from(document.querySelectorAll("[data-bulk-panel] input")).every((i) => i.checked === !/AppData/.test(i.closest("label").innerText))), "folders with settings must not be ticked");
      await page.click("[data-bulk-clean]");
      await shows("body", "residu");
      await page.waitForFunction(() => { const p = document.querySelector("[data-bulk-panel]"); return p && !p.innerText.trim(); });  // the page is drawn again
    }),
    part("new pc", "apps?tab=newpc", async (page, shows) => {
      await shows("[data-packs]", "già installato");
      check("new pc", await page.isDisabled("input[value='Mozilla.Firefox']"), "an installed program can be ticked");
      await page.locator("[data-packs] label", { hasText: "GIMP" }).locator("input").check();
      await page.fill("[data-packs] input[name=other]", "Foo.Bar");
      await shows("[data-packs-count]", "Installa 2 programmi");
      await page.click("[data-packs] button[type=submit]");
      await page.click(".modal .btn-primary");
      await shows("[data-packs-state]", "In attesa");
      await shows("[data-packs-state]", "winget è terminato con il codice 5");
      const [file] = await Promise.all([page.waitForEvent("download"), page.fill("[data-move-out] input[type=password]", "una frase lunga").then(() => page.click("[data-move-out] button[type=submit]"))]);
      check("new pc", /\.wmmpc$/.test(file.suggestedFilename()), "wrong name: " + file.suggestedFilename());
      await shows("[data-move-made]", "1 programma · 1 rete Wi-Fi · 1 stampante · 1 cartella · 1 preferenza");
      await shows("[data-move-made]", "printers: no spooler");
      await page.setInputFiles("[data-move-in] input[type=file]", { name: "pc.wmmpc", mimeType: "application/octet-stream", buffer: require("fs").readFileSync(await file.path()) });
      await page.fill("[data-move-in] input[type=password]", "un'altra frase");
      await page.click("[data-move-in] button[type=submit]");
      await shows("[data-move-what]", "password");
      await page.fill("[data-move-in] input[type=password]", "una frase lunga");
      await page.click("[data-move-in] button[type=submit]");
      await shows("[data-move-do]", "VECCHIO");
      check("new pc", !(await page.content()).includes("segreta99"), "the password of the Wi-Fi is in the page");
      await page.click("[data-move-do] button[type=submit]");
      await shows("[data-move-what]", "4 impostazioni portate su questo PC.");
      await shows("[data-packs-state]", "Git");
    }),
    part("updates", "updates?tab=installed", async (page, shows) => {
      await shows("[data-upd=installed]", "KB5143899");
      await shows("[data-upd=installed]", "Aggiornamento di Windows");
      check("updates", await page.locator("[data-remove]").count() === 1, "an update without a package can be removed");
      await page.click("[data-pause='14']");
      await page.click(".modal .btn-primary");
      await shows("body", "Gli aggiornamenti sono sospesi.");
      await page.click("[data-remove]");
      await page.click(".modal .btn-danger");
      await shows("[data-upd=installed] [data-job]", "Rimuovi l'aggiornamento KB5143899");
      await shows("body", "Riavvia il PC per finire.");
      await page.evaluate(() => { location.hash = "#/updates?tab=drivers"; });
      await shows("[data-upd=drivers]", "Disco U: · 9,0 GB liberi");
      await page.click("[data-make] button[type=submit]");
      await shows("body", "2 driver copiati in U:");
      await page.click("[data-back]");
      await shows(".modal", "Realtek");
      await page.check(".modal input >> nth=0");
      await page.click(".modal .btn-primary");
      await shows("body", "1 driver rimess");
    }),
    part("phone", "security?tab=privacy", async (page, shows) => {
      await page.setViewportSize({ width: 375, height: 812 });
      for (const [hash, box, text] of [["security?tab=privacy", "[data-uses]", "Zoom"], ["apps?tab=newpc", "[data-packs]", "GIMP"], ["updates?tab=installed", "[data-upd=installed]", "KB5143899"], ["updates?tab=drivers", "[data-upd=drivers]", "Disco U:"]]) {
        await page.evaluate((h) => { location.hash = "#/" + h; }, hash);
        await shows(box, text);
        await page.waitForFunction(() => { const s = document.getElementById("scroller"); return s.scrollWidth - s.clientWidth <= 1; }, null, { timeout: 4000 }).catch(() => 0);  // the menu is still closing
        const wide = await page.evaluate(() => { const s = document.getElementById("scroller"); return s.scrollWidth - s.clientWidth; });
        const what = wide > 1 ? await page.evaluate(() => Array.from(document.querySelectorAll("#content *")).filter((e) => {
          for (let x = e.parentElement; x && x.id !== "content"; x = x.parentElement) if (getComputedStyle(x).overflowX !== "visible") return false;  // it scrolls by itself
          return e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1;
        }).slice(0, 6).map((e) => e.tagName + "." + e.className + " " + e.innerText.slice(0, 30)).join(" | ")) : "";
        check("phone", wide <= 1, hash + " is " + wide + " px wider than the screen: " + what);
      }
    })
  ]);
  if (errors.length) failures.push({ step: "scripts", problem: errors.slice(0, 3).join(" | ") });
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: Array.from(new Set([].concat(...misses))).sort() }));
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String(e && e.stack || e) }] })); process.exit(2); });
