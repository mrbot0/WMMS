/* 2.25: the console for everyone. node everyone_check.js BASE TOKEN PART, one part at a time so that they can run together:
     pages   every page and tab: names for the screen reader, contrast light and dark, nothing out of the screen on a tablet and a phone
     words   simple names of the tools, the technical one on request, both found by the search
     cards   cards moved and resized with the mouse and the keyboard, kept, put back
     keys    dialogs, tabs, menu and skip link with the keyboard only
     phone   the console from the phone (TOKEN is the pairing code) */
const { chromium } = require("playwright");
const [BASE, TOKEN, PART] = process.argv.slice(2);
const problems = [], WAIT = 60000;
const check = (ok, what) => { if (!ok) problems.push(what); };

async function context(browser, options, stored) {
  const c = await browser.newContext(Object.assign({ viewport: { width: 1400, height: 900 }, locale: "it-IT" }, options));
  await c.addInitScript(([token, stored]) => {
    sessionStorage.setItem("wmm.token", token);
    for (const [k, v] of Object.entries(stored)) if (localStorage.getItem("wmm." + k) === null) localStorage.setItem("wmm." + k, JSON.stringify(v));
  }, [TOKEN, Object.assign({ tourDone: true, guidesOff: true, whatsNew: false, fx: "off", animations: "off", lang: "it", dashAuto: false }, stored)]);
  return c;
}
async function ready(page) {
  await page.waitForFunction(() => document.querySelector("#content[data-done]") && !document.querySelector("#content .skeleton") && !document.querySelector(".page-stale"), null, { timeout: WAIT });
}
async function start(c, where) {
  const page = await c.newPage();
  page.on("pageerror", (e) => problems.push("error in the page: " + e.message));
  await page.goto(BASE + "/#/" + where);
  await ready(page);
  return page;
}
async function open(page, name) {
  await page.evaluate((h) => { document.getElementById("content").removeAttribute("data-done"); if (location.hash === "#/" + h) App.render(); else location.hash = "#/" + h; }, name);
  await page.waitForSelector("#content[data-done='" + name.split("?")[0] + "']", { timeout: WAIT });
  await ready(page);
}

/* ---------- every page ---------- */
const NAMES = () => {
  const out = [], line = (el) => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + "." + String(el.className.baseVal ?? el.className).trim().split(/\s+/).slice(0, 3).join(".");
  const seen = (el) => el.offsetParent && getComputedStyle(el).visibility !== "hidden";
  const name = (el) => (el.getAttribute("aria-label") || (el.getAttribute("aria-labelledby") || "").split(" ").map((i) => (document.getElementById(i) || {}).textContent || "").join("") ||
    (el.labels && el.labels.length ? Array.from(el.labels).map((l) => l.textContent).join("") : "") || el.textContent || el.getAttribute("title") || el.getAttribute("alt") || "").trim();
  document.querySelectorAll("body *").forEach((el) => {
    if (!seen(el)) return;
    const cs = getComputedStyle(el);
    if (el.matches("button, a[href], [role=button], [role=tab], [role=option], summary, input:not([type=hidden]), select, textarea") && !name(el)) out.push("no name: " + line(el));
    if (cs.cursor === "pointer" && getComputedStyle(el.parentElement).cursor !== "pointer" && !el.closest("button, a[href], label, input, select, summary, [tabindex]") && !el.querySelector("button, a[href], input, select, summary, [tabindex]")) out.push("only with the mouse: " + line(el));
    if (el.matches("svg") && !el.closest("[aria-hidden=true]") && !el.getAttribute("aria-label") && el.getAttribute("role") !== "img" && !el.querySelector("title")) out.push("a picture without a name: " + line(el.parentElement));
    for (const a of ["aria-controls", "aria-labelledby", "aria-describedby", "for"]) if ((el.getAttribute(a) || "").split(" ").some((i) => i && !document.getElementById(i))) out.push(a + " to nothing: " + line(el));
    if (el.tabIndex > 0) out.push("order of Tab forced: " + line(el));
    if (el.matches("[role=progressbar]:not([aria-label]):not([aria-labelledby])")) out.push("a bar without a name: " + line(el));
  });
  const ids = {};
  document.querySelectorAll("[id]").forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; });
  Object.keys(ids).filter((i) => ids[i] > 1).forEach((i) => out.push("two elements with the id " + i));
  if (Array.from(document.querySelectorAll("h1")).filter(seen).length !== 1) out.push("not one h1");
  return Array.from(new Set(out));
};
const CONTRAST = () => {
  const out = [], cv = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const parse = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const behind = (el) => {
    const stack = [];
    for (let p = el; p; p = p.parentElement) {
      const c = getComputedStyle(p);
      if (/gradient/.test(c.backgroundImage) && !/(^|\s)[01]px$/.test(c.backgroundSize)) {  // a line under a link is a gradient too
        const m = c.backgroundImage.match(/(?:rgba?|color|oklab|color-mix)\([^()]*(?:\([^()]*\)[^()]*)*\)/g);
        if (m) stack.push(parse(m[0]));
        if (stack.length && stack[stack.length - 1][3] === 1) break;
      }
      const k = parse(c.backgroundColor);
      if (k[3] > 0) stack.push(k);
      if (k[3] === 1) break;
    }
    return stack.reverse().reduce((a, b) => over(b, a), [255, 255, 255, 1]);
  };
  document.querySelectorAll("body *").forEach((el) => {
    if (!el.offsetParent || getComputedStyle(el).visibility === "hidden" || !Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.nodeValue.trim())) return;
    if (el.closest(":disabled, [aria-disabled=true], [inert], .toast")) return;
    let op = 1;
    for (let p = el; p; p = p.parentElement) op *= +getComputedStyle(p).opacity;
    if (op < .1) return;  // it shows on hover
    const cs = getComputedStyle(el), b = behind(el), t = parse(cs.color), a = lum(over([t[0], t[1], t[2], t[3] * op], b)), d = lum(b), k = (Math.max(a, d) + .05) / (Math.min(a, d) + .05);
    const big = parseFloat(cs.fontSize) >= 24 || (parseFloat(cs.fontSize) >= 18.6 && +cs.fontWeight >= 700);
    if (k < (big ? 3 : 4.5) - .02) out.push("contrast " + k.toFixed(1) + ": " + el.tagName.toLowerCase() + "." + String(el.className.baseVal ?? el.className).trim().replace(/\s+/g, "."));
  });
  return Array.from(new Set(out));
};
const FITS = () => {
  const out = [], W = document.documentElement.clientWidth, sc = document.getElementById("scroller");
  document.querySelectorAll(".topbar *, .statusbar *").forEach((el) => { if (el.offsetParent && !el.closest("#top-progress") && el.getBoundingClientRect().right > W + 1) out.push("out of the bar: " + el.tagName.toLowerCase() + "#" + el.id + "." + (el.className.baseVal ?? el.className)); });
  if (sc.scrollWidth > sc.clientWidth + 1) out.push("the page scrolls sideways: " + sc.scrollWidth + " of " + sc.clientWidth);
  const clipped = (el) => { for (let p = el.parentElement; p && p.id !== "scroller"; p = p.parentElement) if (getComputedStyle(p).overflowX !== "visible") return true; return false; };
  document.querySelectorAll(".topbar *, #banner *, #content *").forEach((el) => {
    if (!el.offsetParent) return;
    const r = el.getBoundingClientRect();
    if (r.width && r.height && r.right > W + 1 && el.children.length < 4 && !clipped(el)) out.push("out of the screen: " + el.tagName.toLowerCase() + "." + String(el.className.baseVal ?? el.className).trim().replace(/\s+/g, "."));
    if (r.width && r.height && el.matches("button:not(.hint-dot), select, [role=tab]") && r.height < 24) out.push("too small to touch: " + el.tagName.toLowerCase() + "." + el.className);
  });
  return Array.from(new Set(out));
};
async function pages(browser) {
  const c = await context(browser, { hasTouch: true }, { theme: "light", navMoreOpen: true });
  const first = await start(c, "support");
  const names = await first.evaluate(() => Object.keys(Pages).filter((p) => !Pages[p].hub).concat("cat-optimize", SEARCH_INDEX.tabs.map((t) => t[0] + "?tab=" + t[1])));
  const all = [first].concat(await Promise.all([1, 2, 3, 4, 5].map(() => start(c, "support")))), found = {};
  await Promise.all(all.map(async (page, i) => {
    for (let k = i; k < names.length; k += all.length) {
      const say = (what, list) => list.forEach((x) => { (found[what + ", " + x] = found[what + ", " + x] || []).push(names[k]); });
      await page.setViewportSize({ width: 1400, height: 900 });
      await open(page, names[k]);
      await page.waitForTimeout(250);
      say("names", await page.evaluate(NAMES));
      say("light", await page.evaluate(CONTRAST));
      await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
      say("dark", await page.evaluate(CONTRAST));
      await page.evaluate(() => document.documentElement.setAttribute("data-theme", "light"));
      for (const [what, width] of [["window", 1400], ["small window", 1180], ["tablet", 820], ["phone", 375]]) {
        await page.setViewportSize({ width, height: 900 });
        await page.waitForTimeout(150);
        say(what, await page.evaluate(FITS));
      }
    }
  }));
  check(names.length > 60, "too few pages: " + names.length);
  Object.keys(found).forEach((x) => problems.push(x + "  [" + found[x].slice(0, 4).join(", ") + "]"));
}

/* ---------- simple words ---------- */
async function words(browser) {
  const say = { it: { plain: "Ripara i file di Windows danneggiati", tech: "Ripara i file di sistema (SFC)", label: "Nome tecnico" },
    en: { plain: "Repair damaged Windows files", tech: "Repair system files (SFC)", label: "Technical name" } };
  await Promise.all(Object.keys(say).map(async (lang) => {
    const c = await context(browser, {}, { lang }), page = await start(c, "toolbox"), s = say[lang];
    const found = async (q) => { await page.fill("#tb-q", q); await page.waitForTimeout(300); return page.$$eval("#tb-list [data-detail]", (l) => l.map((x) => x.textContent.trim())); };
    for (const q of [s.plain, s.tech, "sfc"]) check((await found(q)).includes(s.plain), lang + ": the Toolbox does not find the tool with " + q);
    check(!(await found("sfc")).includes(s.tech), lang + ": the technical name is on the page");
    const one = page.locator("#tb-list [data-detail]", { hasText: s.plain }).first();
    const tip = () => page.waitForFunction((t) => { const g = document.querySelector(".gloss-tip"); return g && !g.hidden && g.textContent.includes(t); }, s.tech, { timeout: 5000 }).then(() => true, () => false);
    await one.hover();
    check(await tip(), lang + ": no technical name with the pointer on the tool");
    await page.mouse.move(2, 2);
    await page.focus("#tb-q");
    await page.waitForTimeout(100);
    for (let i = 0; i < 40 && !(await one.evaluate((n) => n === document.activeElement)); i++) await page.keyboard.press("Tab");
    check(await tip(), lang + ": no technical name with the keyboard on the tool");
    await page.keyboard.press("Enter");
    const dialog = page.locator("[role=dialog]");
    await dialog.waitFor();
    check((await dialog.locator("h2").first().textContent()) === s.plain && (await dialog.textContent()).includes(s.label + s.tech), lang + ": the details do not give both names");
    await page.keyboard.press("Escape");
    const titles = await page.evaluate((q) => Search224.find(q).slice(0, 8).map((x) => I18N.t(x.title)), "sfc");
    check(titles.includes(s.plain), lang + ": the search does not find the tool by its technical name: " + titles.join(", "));
    await open(page, "settings?s=appearance");
    await page.locator("#tech-words").check({ force: true });
    await page.waitForFunction(() => window.Words && !Words.on(), null, { timeout: WAIT });
    await ready(page);
    await open(page, "toolbox");
    check((await found("sfc")).includes(s.tech), lang + ": Show technical names does not show them");
  }));
}

/* ---------- cards ---------- */
async function cards(browser) {
  const c = await context(browser, {}, {}), page = await start(c, "support");
  const order = () => page.evaluate(() => Array.from(document.querySelectorAll("#content .card[data-card]")).filter((n) => n.getClientRects().length && !n.parentElement.closest(".card"))
    .map((n) => { const r = n.getBoundingClientRect(); return [n.dataset.card.split("|")[1], Math.round(r.top + document.getElementById("scroller").scrollTop), Math.round(r.left), Math.round(r.width), Math.round(r.height)]; }));
  const top = async () => (await order()).sort((a, b) => a[1] - b[1] || a[2] - b[2]).map((x) => x[0]), size = async (n) => (await order()).find((x) => x[0] === n);
  const before = await order(), names = await top();
  check(names.length > 4, "few cards: " + names.length);
  // With the mouse: the third card over the first one.
  const grip = (n) => page.locator(`#content .card[data-card$="|${n}"] .card-grip`).first();
  const from = names.find((n) => (before.find((x) => x[0] === n)[2]) > before[0][2]) || names[2];
  await grip(from).hover();
  await page.mouse.down();
  await page.mouse.move(before[0][2] + 200, 400, { steps: 12 });
  await page.waitForTimeout(150);
  await page.mouse.up();
  check((await top())[0] === from, "the card does not move with the mouse: " + (await top()).join(", "));
  check(await page.evaluate(() => document.getElementById("scroller").scrollWidth <= document.getElementById("scroller").clientWidth), "the page scrolls sideways after a move");
  const taken = await page.evaluate(() => {  // no hole where one of the next cards fits
    const z = document.querySelector(".cards-zone"), r = z.getBoundingClientRect(), l = Array.from(z.querySelectorAll(".card[data-card]")).filter((n) => n.offsetParent).map((n) => n.getBoundingClientRect());
    const first = l.filter((c) => c.top < r.top + 700), wide = first.reduce((a, c) => Math.max(a, c.right), 0);
    return wide > r.left + r.width * 0.9;
  });
  check(taken, "a hole stays beside the cards");
  // With the keyboard: one place on, one step wider, one step taller; the focus stays on the grip.
  await page.evaluate(() => { document.getElementById("announcer").textContent = ""; });
  await grip(from).focus();
  await page.keyboard.press("ArrowRight");
  check((await top())[1] === from || (await top())[0] !== from, "the card does not move with the keyboard");
  await page.waitForFunction(() => /^Scheda \d+ di \d+$/.test(document.getElementById("announcer").textContent.trim()), null, { timeout: 5000 }).catch(() => problems.push("the new place is not announced"));
  const was = await size(from);
  await page.keyboard.press("Shift+ArrowRight");
  const wide = await size(from);  // wider, its text may need fewer lines
  await page.keyboard.press("Shift+ArrowDown");
  const now = await size(from);
  check(wide[3] > was[3] && now[4] > wide[4], "the size does not change with the keyboard: " + [was, wide, now].map((x) => x.slice(3)).join(" to "));
  check(await grip(from).evaluate((n) => n === document.activeElement), "the focus leaves the grip");
  // Kept after the page is read again and after another page; then put back, and back again with Undo.
  const kept = JSON.stringify(await order());
  await page.reload();
  await ready(page);
  await page.waitForTimeout(300);
  check(JSON.stringify(await order()) === kept, "the cards are not where they were after a reload");
  await open(page, "storage");
  check(!(await page.locator("#content .cards-note").count()), "another page is arranged too");
  await open(page, "support");
  await page.waitForTimeout(300);
  check(JSON.stringify(await order()) === kept, "the cards are not where they were after another page");
  await page.click("[data-cards-back]");
  await page.waitForTimeout(200);
  check(JSON.stringify(await order()) === JSON.stringify(before), "the cards are not put back as before");
  await page.click(".toast-act");
  await page.waitForTimeout(200);
  check(JSON.stringify((await order()).map((x) => x.slice(1, 4))) === JSON.stringify(JSON.parse(kept).map((x) => x.slice(1, 4))), "Undo does not bring the arrangement back");
  // On a phone the cards are one under the other, whole.
  await page.setViewportSize({ width: 375, height: 800 });
  await page.waitForTimeout(300);
  check((await order()).every((x) => x[3] > 320), "on a phone the cards keep their columns: " + JSON.stringify((await order()).map((x) => x[3])));
}

/* ---------- keyboard ---------- */
async function keys(browser) {
  const c = await context(browser, {}, {}), page = await start(c, "toolbox");
  const at = (f) => page.evaluate(f);
  check(await at(() => document.activeElement.id === "content"), "a page that opens does not take the focus");
  const skip = await at(() => { const first = document.querySelector("a[href], button"); first.focus(); return first.matches('a[href="#content"]') && first.getBoundingClientRect().width > 40; });
  check(skip, "the first place of Tab is not the link to the content, or it does not show");
  await page.keyboard.press("Enter");
  check(await at(() => document.activeElement.id === "content" && location.hash === "#/toolbox"), "the link to the content does not go there");
  // A dialog: the focus goes in, stays in, and comes back to the button.
  const detail = page.locator("#tb-list [data-detail]").first();
  await detail.focus();
  await page.keyboard.press("Enter");
  await page.waitForSelector("[role=dialog]");
  check(await at(() => document.querySelector("[role=dialog]").contains(document.activeElement)), "the focus does not enter the dialog");
  for (let i = 0; i < 12; i++) await page.keyboard.press(i % 3 ? "Tab" : "Shift+Tab");
  check(await at(() => document.querySelector("[role=dialog]").contains(document.activeElement)), "Tab leaves the dialog");
  check(await at(() => document.querySelector(".shell").inert), "the page behind the dialog can be reached");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => !document.querySelector("[role=dialog]"));
  check(await detail.evaluate((n) => n === document.activeElement) && !(await at(() => document.querySelector(".shell").inert)), "after the dialog the focus is lost");
  // Tabs with the arrows.
  await open(page, "security");
  await page.focus('#content [role=tab][aria-selected="true"]');
  const tab = await at(() => document.activeElement.textContent);
  await page.keyboard.press("ArrowRight");
  check(await at(() => document.activeElement.getAttribute("aria-selected") === "true") && (await at(() => document.activeElement.textContent)) !== tab, "the arrows do not move among the tabs");
  await page.keyboard.press("Home");
  check((await at(() => document.activeElement.textContent)) === tab, "Home does not go to the first tab");
  // On a narrow window the menu opens over the page and gives the focus back.
  await page.setViewportSize({ width: 800, height: 800 });
  await page.waitForTimeout(100);
  await page.focus("#btn-menu");
  await page.keyboard.press("Enter");
  check(await at(() => document.querySelector(".sidebar").contains(document.activeElement) && document.querySelector(".main").inert && document.getElementById("btn-menu").getAttribute("aria-expanded") === "true"), "the menu does not open with the keyboard");
  await page.keyboard.press("Escape");
  check(await at(() => document.activeElement.id === "btn-menu" && !document.querySelector(".main").inert), "Escape does not close the menu");
  await page.click("#btn-menu");
  await page.click('.sidebar a[href="#/history"]');
  await page.waitForSelector("#content[data-done=history]", { timeout: WAIT });
  check(!(await at(() => document.body.classList.contains("menu-open"))), "the menu stays open after a choice");
}

/* ---------- the console from the phone ---------- */
async function phone(browser) {
  const c = await browser.newContext({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true, locale: "it-IT" });
  await c.addInitScript(() => localStorage.setItem("wmm.i18nAudit", "1"));
  const page = await c.newPage(), errors = [];
  page.on("pageerror", (e) => problems.push("error in the page: " + e.message));
  page.on("dialog", (d) => { errors.push(d.message()); d.accept("ticket 12"); });
  const shown = (p) => page.waitForSelector('#page[data-done="' + p + '"]', { timeout: WAIT });
  const looks = async (what) => {
    const list = await page.evaluate(() => {
      const out = [];
      if (document.documentElement.scrollWidth > window.innerWidth) out.push("scrolls sideways");
      document.querySelectorAll("a, button, input, summary").forEach((e) => { const r = e.getBoundingClientRect(); if (r.width && r.height < 24) out.push("too small: " + e.textContent); if (r.width && !(e.textContent || e.placeholder || "").trim()) out.push("no name"); });
      return out;
    });
    list.concat(await page.evaluate(CONTRAST)).forEach((x) => problems.push(what + ": " + x));
  };
  await page.goto(BASE + "/");
  await page.fill("#code", TOKEN);
  await looks("pairing");
  await page.click("#pair-go");
  await shown("home");
  await looks("home");
  await page.click('a[href="#/area/integrity"]');
  await shown("area/integrity");
  await looks("area");
  check((await page.textContent("#page")).includes("Ripara Windows con una copia sana"), "the improvements do not have their simple name");
  await page.goBack();
  await shown("home");
  await page.click('nav a[href="#/tools"]');
  await shown("tools");
  await looks("tools");
  await page.fill("#q", "cache arp");
  const found = await page.locator("#page .tool:visible strong").allTextContents();
  check(found.length < 4 && found.includes("Correggi i siti che non si aprono"), "the tools are not found by the technical name: " + found.join(", "));
  await page.click('#page [data-run="network.flush_dns"]');  // this PC asks for the reason
  await page.waitForFunction(() => document.getElementById("msg").textContent.includes("Riuscito"), null, { timeout: WAIT }).catch(() => problems.push("the run does not end"));
  check(errors.length === 1 && /motivo/.test(errors[0]), "the reason is not asked: " + errors.join("; "));
  await page.click('nav a[href="#/activity"]');
  await shown("activity");
  await looks("activity");
  check(await page.evaluate(() => document.querySelector("[role=progressbar]").getAttribute("aria-valuenow") === "41"), "what is running has no percentage");
  await page.emulateMedia({ colorScheme: "dark" });
  await looks("dark");
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.evaluate(() => { location.hash = "#/home"; });
  await shown("home");
  await looks("tablet");
  check(await page.evaluate(() => { const l = Array.from(document.querySelectorAll("#page .card")).map((x) => Math.round(x.getBoundingClientRect().left)); return new Set(l).size > 1; }), "a tablet has one column only");
  const left = (await page.evaluate(() => I18N.misses())).filter((m) => /\b(the|of|is|was|with|from|this|and|run|scan)\b/i.test(m) && !/^(Run|XXXX)/.test(m));
  check(!left.length, "still in English: " + left.join("; "));
  await page.click("#forget");
  check(await page.isVisible("#code"), "Forget this PC does nothing");
}

(async () => {
  const browser = await chromium.launch();
  try { await { pages, words, cards, keys, phone }[PART](browser); } catch (e) { problems.push(PART + ": " + (e.stack || e.message).split("\n").slice(0, 4).join(" ")); }
  await browser.close();
  if (problems.length) { console.error(problems.join("\n")); process.exit(1); }
  console.log(PART + " ok");
})();
