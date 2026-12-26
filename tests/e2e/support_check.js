/* The tabs of 2.23 in the browser, in Italian, with test data from tests/test_e2e.py:
     node tests/e2e/support_check.js http://127.0.0.1:PORT TOKEN
   Printers, tests of the devices (Chromium gives a pretend microphone and webcam), time of use, rescue drive, the same at the
   width of a phone. Prints JSON like network_check.js. */
"use strict";
const { chromium } = require("playwright");
const [BASE, TOKEN] = process.argv.slice(2, 4);
const failures = [], errors = [];
let steps = 0;

(async () => {
  const browser = await chromium.launch({ args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US", permissions: ["clipboard-read", "clipboard-write", "microphone", "camera"] });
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
    part("printers", "hardware?tab=printers", async (page, shows) => {
      const box = "[data-help=printers]";
      await shows(box, "Carta inceppata");
      await shows(box, "togli la carta e richiudila");
      await shows(box, "Referto Rossi.pdf");
      await page.click(box + " .hp-files summary");
      await page.click(box + " [data-job=cancel]");
      await shows("body", "Il documento è stato annullato.");
      await page.waitForFunction((b) => document.querySelector(b).innerText.indexOf("Referto Rossi.pdf") < 0, box, { timeout: 8000 });
      check("printers", await page.isVisible(box + " .hp-files ul"), "the list of the other printers closed by itself");
      await page.click(box + " [data-printer=purge]");
      await shows(".modal", "chi li ha inviati deve stamparli di nuovo");
      await page.click(".modal .btn-danger");
      await shows("body", "La coda è vuota.");
      await page.locator(box + " .hp-printer", { hasText: "Alfa" }).locator("[data-printer=default]").click();
      await shows("body", "Ora è la stampante predefinita.");
      await page.waitForFunction((b) => Array.from(document.querySelectorAll(b + " .hp-printer")).some((x) => /Alfa/.test(x.innerText) && /Predefinita/i.test(x.innerText)), box, { timeout: 8000 });
      await page.waitForSelector("#hw-devices", { state: "attached" });
      check("printers", await page.isVisible(box), "the tab changed when the components arrived");
      check("printers", !(await page.isVisible(".plus-zone")), "the inventory label is under the printers");
    }),
    part("devices", "hardware?tab=try", async (page, shows) => {
      const box = "[data-devices]";
      const answer = async (id) => { await page.click(box + ' [data-box="' + id + '"] [data-ok="1"]'); await page.waitForSelector(box + ' [data-box="' + id + '"]', { state: "hidden" }); };
      await shows(box, "0 di 6 provati");
      await page.evaluate(() => { const m = navigator.mediaDevices, g = m.getUserMedia.bind(m); window.heard = []; m.getUserMedia = (w) => g(w).then((s) => { window.heard.push(s); return s; }); });
      const silent = () => page.evaluate(() => window.heard.every((s) => s.getTracks().every((t) => t.readyState === "ended")));
      await page.click("[data-test=screen]");
      await page.click(box + " [data-go]");
      await shows(".dt-screen", "Bianco");
      await page.keyboard.press("ArrowRight");
      await shows(".dt-screen", "Nero");
      await page.keyboard.press("Escape");
      await page.waitForSelector(".dt-screen", { state: "detached" });
      await answer("screen");
      await page.click("[data-test=keyboard]");
      await page.waitForFunction(() => document.activeElement && document.activeElement.matches(".dt-keys"));
      await page.keyboard.press("a");
      await page.keyboard.press("F5");  // the page must not load again
      await shows(".dt-count", "2 di ");
      await page.keyboard.press("Escape");
      await page.keyboard.press("Escape");
      check("devices", await page.evaluate(() => !document.activeElement.classList.contains("dt-keys")), "the keyboard cannot leave the test");
      await answer("keyboard");
      await page.click("[data-test=speakers]");
      await page.click('[data-side="-1"]');
      await shows('[data-box=speakers]', "In riproduzione");
      await page.click("[data-test=microphone]");  // another test closes this one
      await page.waitForFunction(() => { const l = document.querySelector(".dt-level"); return l && Number(l.getAttribute("aria-valuenow")) > 5; });
      await page.click("[data-rec]");
      await shows("[data-rec]", "Registrazione: ");
      await page.waitForSelector("[data-box=microphone] audio", { state: "visible" });
      await answer("microphone");
      check("devices", await silent(), "the microphone is still on after the test");
      await page.click("[data-test=webcam]");
      await page.waitForFunction(() => { const v = document.querySelector(".dt-video"); return v && v.videoWidth > 0; });
      await page.click('[data-box=webcam] [data-ok="0"]');
      await shows(box, "Ha un problema");
      check("devices", await silent(), "the webcam is still on after the test");
      await page.click("[data-test=mouse]");
      await page.click(".dt-mouse", { button: "right" });
      await page.hover(".dt-mouse");
      await page.mouse.wheel(0, 120);
      await page.waitForFunction(() => document.querySelectorAll(".dt-box .badge-status-ok").length === 2);
      await answer("mouse");
      await shows(box, "5 di 6 provati");
      await page.click(box + " [data-copy]");
      const copied = await page.evaluate(() => navigator.clipboard.readText());
      check("devices", /Tastiera: Funziona/.test(copied) && /Webcam: Ha un problema/.test(copied), "copied: " + copied);
      await page.click("[data-test=webcam]");
      await page.waitForSelector(".dt-video");
      await page.evaluate(() => { location.hash = "#/history"; });
      await page.waitForFunction(() => !document.querySelector(".dt-video"));
      check("devices", await silent(), "the webcam is still on after leaving the page");
    }),
    part("time of use", "performance?tab=usage", async (page, shows) => {
      const box = "[data-help=usage]";
      await shows(box, "Ora non sta contando.");
      await shows(box, "marta");
      await shows(box, "1 h 30 min");
      await shows("[data-front]", "Editor di prova");
      await shows("[data-on-days]", "1 h 30 min");
      await shows("[data-on-days]", "Spento");
      await page.click(box + " .sp-switch .switch");
      await shows("body", "Da ora il tempo viene contato.");
      await page.waitForFunction((b) => document.querySelector(b).innerText.indexOf("Ora non sta contando.") < 0, box);
      await page.click(box + ' [data-days="1"]');
      await page.waitForFunction((b) => document.querySelector(b + ' [data-days="1"]').getAttribute("aria-checked") === "true", box);
      await page.click(box + " [data-erase]");
      await page.click(".modal .btn-danger");
      await shows(box, "Il conteggio è appena iniziato");
    }),
    part("rescue", "integrity?tab=rescue", async (page, shows) => {
      const box = "[data-help=rescue]";
      await shows(box, "L'ambiente di ripristino di Windows è spento.");
      await shows(box, "U: RECOVERY");
      await shows(box, "Avvia un PC");
      await page.click(box + " [data-wizard]");
      await shows("body", "Il programma di Windows è aperto");
      await page.click(box + " [data-tools]");
      await shows(box, "Copia del menu e dei driver");
      await shows("body", "Il menu di emergenza è sulla chiavetta USB U: con 3 driver.");
      await shows(box, "Con il menu di emergenza");
    }),
    part("phone", "hardware?tab=printers", async (page, shows) => {
      await page.setViewportSize({ width: 375, height: 812 });
      for (const [hash, box, text] of [["hardware?tab=printers", "[data-help=printers]", "HP Ufficio"], ["hardware?tab=try", "[data-devices]", "Tastiera"], ["performance?tab=usage", "[data-on-days]", "Spento"], ["integrity?tab=rescue", "[data-help=rescue]", "U: RECOVERY"]]) {
        await page.evaluate((h) => { location.hash = "#/" + h; }, hash);
        await shows(box, text);
        if (hash === "hardware?tab=try") await page.click("[data-test=keyboard]");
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
