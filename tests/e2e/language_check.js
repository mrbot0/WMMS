/* 2.26: the language of the first start. node language_check.js BASE TOKEN PART, on an agent where nobody chose yet:
     first   asked before anything else, with the keyboard and on a phone; the answer holds for every other browser
     signin  asked before the sign-in when accounts are on */
const { chromium } = require("playwright");
const [BASE, TOKEN, PART] = process.argv.slice(2);
const problems = [], WAIT = 60000;
const check = (ok, what) => { if (!ok) problems.push(what); };

async function open(browser, options, stored) {
  const c = await browser.newContext(Object.assign({ viewport: { width: 1400, height: 900 }, locale: "en-US" }, options));
  await c.addInitScript(([token, stored]) => {
    if (token) sessionStorage.setItem("wmm.token", token);
    for (const [k, v] of Object.entries(stored)) if (localStorage.getItem("wmm." + k) === null) localStorage.setItem("wmm." + k, JSON.stringify(v));
  }, [TOKEN, Object.assign({ tourDone: true, guidesOff: true, whatsNew: false, fx: "off", dashAuto: false }, stored)]);
  const page = await c.newPage();
  page.on("pageerror", (e) => problems.push("error in the page: " + e.message));
  await page.goto(BASE + "/");
  return page;
}
const asked = (page) => page.waitForSelector("#language-overlay", { timeout: WAIT });
const loaded = (page) => page.waitForSelector("#content[data-done]", { timeout: WAIT, state: "attached" });
const lang = (page) => page.evaluate(() => [document.documentElement.lang, I18N.lang(), I18N.choice()].join(" "));

async function looks(page, where) {
  const bad = await page.evaluate(() => {
    const out = [], box = document.querySelector("#language-overlay .auth-card").getBoundingClientRect();
    if (box.left < 0 || box.right > innerWidth || box.top < 0) out.push("out of the screen");
    if (document.documentElement.scrollWidth > innerWidth) out.push("the page scrolls sideways");
    document.querySelectorAll("#language-overlay button").forEach((b) => { const r = b.getBoundingClientRect(); if (r.height < 44) out.push("hard to press: " + b.textContent); });
    const lum = (c) => { const v = c.match(/[\d.]+/g).slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    const back = (el) => { while (el) { const c = getComputedStyle(el).backgroundColor; if (!/, 0\)$|transparent/.test(c)) return c; el = el.parentElement; } return "rgb(255,255,255)"; };
    document.querySelectorAll("#language-overlay span, #language-overlay strong, #language-overlay small").forEach((el) => {
      if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.nodeValue.trim())) return;
      const a = lum(getComputedStyle(el).color), b = lum(back(el)), k = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      if (k < 4.5) out.push("hard to read (" + k.toFixed(1) + "): " + el.textContent);
    });
    return out;
  });
  bad.forEach((b) => problems.push(where + ": " + b));
}

async function first(browser) {
  const phone = await open(browser, { viewport: { width: 360, height: 640 } });
  await asked(phone);
  await looks(phone, "phone");
  await phone.context().close();

  const page = await open(browser, { colorScheme: "dark" });
  await asked(page);
  await looks(page, "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await looks(page, "light");
  if (process.env.WMM_SHOT) await page.screenshot({ path: process.env.WMM_SHOT });
  check(!(await page.$("#content[data-done]")), "the page is loaded before the answer");
  const focus = () => page.evaluate(() => document.activeElement.getAttribute("data-lang-choice"));
  const one = await focus();
  check(one === (await page.evaluate(() => document.documentElement.getAttribute("data-lang-ask"))), "the language of Windows is not proposed first");
  await page.keyboard.press("Tab");
  check((await focus()) !== one, "Tab does not reach the other language");
  await page.keyboard.press("Tab");
  check((await focus()) === one, "Tab goes out of the question");
  while ((await focus()) !== "it") await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await loaded(page);
  await page.waitForFunction(() => !document.getElementById("language-overlay"), null, { timeout: WAIT });
  check((await lang(page)) === "it it auto", "not Italian after the answer: " + (await lang(page)));
  check((await page.textContent("#nav")).includes("Panoramica"), "the menu is not in Italian");

  const other = await open(browser, {});
  await loaded(other);
  check(!(await other.$("#language-overlay")), "asked again in another browser");
  check((await lang(other)) === "it it auto", "another browser does not speak Italian: " + (await lang(other)));

  const own = await open(browser, {}, { lang: "en" });  // a browser with its own choice keeps it
  await loaded(own);
  check((await lang(own)) === "en en en", "the choice of a browser is lost: " + (await lang(own)));
}

async function signin(browser) {
  const page = await open(browser, {});
  await asked(page);
  check(!(await page.$("#auth-overlay")), "the sign-in comes before the language");
  await page.click('[data-lang-choice="it"]');
  await page.waitForSelector("#auth-overlay", { timeout: WAIT });
  await page.waitForFunction(() => document.getElementById("auth-overlay").textContent.includes("Nome utente"), null, { timeout: WAIT }).catch(() => problems.push("the sign-in is not in Italian"));
  check(!(await page.$("#language-overlay")), "the question stays");
}

(async () => {
  const browser = await chromium.launch();
  try { await { first, signin }[PART](browser); } catch (e) { problems.push(PART + ": " + (e.stack || e.message).split("\n").slice(0, 4).join(" ")); }
  await browser.close();
  if (problems.length) { console.error(problems.join("\n")); process.exit(1); }
  console.log(PART + " ok");
})();
