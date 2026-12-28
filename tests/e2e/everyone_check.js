/* 2.25: the console for everyone. node everyone_check.js BASE TOKEN PART, one part at a time so that they can run together:
     pages   every page and tab: names for the screen reader, contrast light and dark, nothing out of the screen on a tablet and a phone
     words   simple names of the tools, the technical one on request, both found by the search
     cards   cards moved and resized with the mouse and the keyboard, kept, put back
     arrange a card moved on every page and tab with the effects on: nothing moves meanwhile, it goes where the line was,
             nothing breaks after, no error in the log
     narrow  the same in a window where the columns fold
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
/* Where the pieces of a page are: without the effects, which move what comes in. */
const PIECES = () => {
  const root = document.getElementById("content"), seen = (n) => n.getClientRects().length > 0, cards = Array.from(root.querySelectorAll(".card[data-card]")).filter((n) => seen(n) && !n.parentElement.closest(".card"));
  if (!cards.length) return [];
  let zone = cards[0].parentElement; while (!cards.every((c) => zone.contains(c))) zone = zone.parentElement;
  const at = (n) => { let x = 0, y = 0; for (let m = n; m; m = m.offsetParent) { x += m.offsetLeft; y += m.offsetTop; } return { x, y, w: n.offsetWidth, h: n.offsetHeight }; }, out = [], z = at(zone), cs = getComputedStyle(zone);
  (function walk(box) { for (const n of box.children) { if (cards.includes(n)) out.push({ k: n.dataset.card.split("|").slice(1).join("|"), card: true, text: n.innerText.length, ...at(n) });
    else if (cards.some((c) => n.contains(c))) walk(n); else if (seen(n) && n.offsetHeight && !n.matches(".cards-note") && getComputedStyle(n).position !== "sticky") out.push({ k: "." + Array.from(n.classList).filter((x) => !/^(fx|cards)-/.test(x)).slice(0, 2).join("."), ...at(n) }); } })(zone);
  const count = {};
  out.forEach((p) => { count[p.k] = (count[p.k] || 0) + 1; if (!p.card && count[p.k] > 1) p.k += "~" + count[p.k]; p.room = z.x + z.w - parseFloat(cs.paddingRight) - (p.x + p.w); });
  return out;
};
const LOG = () => { const l = JSON.parse(sessionStorage.getItem("wmm.pageErrors") || "[]").map((e) => e.text); sessionStorage.removeItem("wmm.pageErrors"); return l; };
const meet = (a, b) => Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > 2 && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > 2;
/* Waits for the page to stand still: some parts read their data after the page is there. */
async function calm(page) {
  let last = "", same = 0;
  for (let i = 0; i < 60 && same < 4; i++) { const now = JSON.stringify(await page.evaluate(PIECES)); same = now === last ? same + 1 : 0; last = now; await page.waitForTimeout(150); }
  return same === 4;
}
/* The first piece that is not where it was, or nothing. */
function differ(a, b, sides) {
  if (a.length !== b.length) return a.length + " pieces, then " + b.length;
  const i = a.findIndex((p, n) => p.k !== b[n].k || sides.some((s) => Math.abs(p[s] - b[n][s]) > 1));
  return i < 0 ? "" : a[i].k + " " + JSON.stringify(sides.map((s) => a[i][s])) + " to " + b[i].k + " " + JSON.stringify(sides.map((s) => b[i][s]));
}
const row = (l, p) => l.filter((q) => Math.min(p.y + p.h, q.y + q.h) - Math.max(p.y, q.y) > 4);
function broken(now, log, sideways) {  // what must never be true, wherever a card went
  const out = log.map((t) => "error in the log: " + t);
  now.forEach((p, i) => { now.slice(i + 1).forEach((q) => { if (meet(p, q)) out.push(p.k + " covers " + q.k); }); if (p.room < -2) out.push(p.k + " goes out of the page"); });
  if (sideways) out.push("the page scrolls sideways");
  return out;
}
const SIDEWAYS = () => { const s = document.getElementById("scroller"); return s.scrollWidth > s.clientWidth + 1; };
/* Takes the grip of a card and goes to a point of another one, at the pace of a hand. */
async function carry(page, from, to, fx, fy) {
  const grip = page.locator(`#content .card[data-card$="|${from}"] .card-grip`).first(), card = page.locator(`#content .card[data-card$="|${to}"]`).first();
  await grip.scrollIntoViewIfNeeded().catch(async () => { await calm(page); await grip.scrollIntoViewIfNeeded(); });  // the data of the page came right then, and drew the card again
  await grip.hover();
  const a = await grip.boundingBox(), b = await card.boundingBox(), x = b.x + b.width * fx, y = b.y + b.height * fy;
  await page.mouse.down();
  for (let i = 1; i <= 10; i++) { await page.mouse.move(a.x + 14 + (x - a.x - 14) * i / 10, a.y + 14 + (y - a.y - 14) * i / 10); await page.waitForTimeout(12); }
  await page.waitForTimeout(60);
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));  // the line is drawn with the next frame
}
const LINE = () => { const l = document.querySelector(".card-line"), r = l && !l.hidden && l.getBoundingClientRect(); return r ? { x: r.left, y: r.top + document.getElementById("scroller").scrollTop, w: r.width, h: r.height } : null; };
/* The card is on the side of the others where the line was. */
function astray(line, during, now, from) {
  const moved = now.find((p) => p.k === from), side = line.w < 8, over = (a, b, x, w) => Math.min(a[x] + a[w], b[x] + b[w]) - Math.max(a[x], b[x]) > 4;
  for (const p of during.filter((q) => q.k !== from && over(q, line, side ? "y" : "x", side ? "h" : "w"))) {
    const q = now.find((n) => n.k === p.k), [x, w] = side ? ["x", "w"] : ["y", "h"];
    if (!q || (!side && !over(q, moved, "x", "w"))) continue;
    if (p[x] + p[w] <= line[x] + 6 && q[x] + q[w] > moved[x] + 4) return from + " is not after " + p.k;
    if (p[x] >= line[x] - 6 && moved[x] + moved[w] > q[x] + 4) return from + " is not before " + p.k;
  }
  return "";
}
const SIDES = [[0.985, 0], [0.015, 0], [0.5, 0.97], [0.5, 0.02]];  // right, left, under, over
const narrow = (browser) => arrange(browser, 1100);
async function arrange(browser, width) {
  // Each its own browser context: tabs of the same one share the place where the arrangements are kept, and write over each other.
  const all = [];
  for (let i = 0; i < 6; i++) all.push(await start(await context(browser, { viewport: { width: width || 1600, height: 1000 } }, { animations: "fun" }), "support"));  // one after the other: the agent of a test is small
  const first = all[0];
  const names = await first.evaluate(() => Object.keys(Pages).filter((p) => !Pages[p].hub).concat(SEARCH_INDEX.tabs.map((t) => t[0] + "?tab=" + t[1])));
  let tried = 0;
  await Promise.all(all.map(async (page, i) => {
    for (let k = i; k < names.length; k += all.length) {
      const say = (what) => problems.push(names[k] + ": " + what);
      await open(page, names[k]);
      let before, during, line, from, to, late = true;
      let side = (k + Number(process.env.WMM_SIDE || 0)) % 4;
      for (let turn = 0; late && turn < 4; turn++) {
        await calm(page);
        await page.evaluate(LOG);
        before = await page.evaluate(PIECES);
        const list = before.filter((p) => p.card), top = await page.evaluate(() => document.getElementById("scroller").scrollTop);
        if (list.length < 2 || new Set(list.map((p) => p.k)).size < list.length) break;
        let sight = list.slice(1).filter((p) => p.y - top + Math.min(p.h / 2, 60) < 880);
        if (side === 2 && !sight.some((p) => p.y - top + p.h < 880)) side = 3;  // its lower side is out of sight
        if (side === 2) sight = sight.filter((p) => p.y - top + p.h < 880);
        from = list[0];
        to = sight[sight.length - 1];
        if (!to) break;
        await carry(page, from.k, to.k, SIDES[side][0], SIDES[side][1] || Math.min(0.5, 60 / to.h));
        line = await page.evaluate(LINE);
        during = await page.evaluate(PIECES);
        const early = (await page.evaluate(() => document.getElementById("scroller").scrollTop)) === top && differ(before, during, ["x", "y"]);
        late = !!early || !!differ(before, during, ["h"]);  // the data of the page came while the card was in the air: once more
        if (!late) break;
        await page.keyboard.press("Escape");
        await page.mouse.up();
        if (early && turn === 3) say("the cards move before the button is let go: " + early);
      }
      if (late) continue;
      await page.mouse.up();
      if (!line) {  // it is already there: nothing changes
        await calm(page);
        if (await page.evaluate(() => !!document.querySelector("#content .cards-piece"))) say(from.k + " moves without a line");
        continue;
      }
      tried++;
      if (!(await calm(page))) say("the page does not stand still after the move");  // a card that grows by itself
      const now = await page.evaluate(PIECES);
      broken(now, await page.evaluate(LOG), await page.evaluate(SIDEWAYS)).forEach(say);
      const moved = now.find((p) => p.k === from.k), home = [from.k, to.k];
      for (let n = 0; n < home.length; n++) row(before, before.find((p) => p.k === home[n])).forEach((p) => { if (!home.includes(p.k)) home.push(p.k); });  // the rows it left and it came to
      const lost = astray(line, during, now, from.k);
      if (lost) say("the card is not where the line was: " + lost);
      if (Math.abs(moved.x - from.x) < 3 && Math.abs(moved.y - from.y) < 3 && Math.abs(moved.w - from.w) < 3) say(from.k + " does not move");
      now.filter((p) => !home.includes(p.k)).forEach((p) => {  // the rest of the page stays as it is
        const was = before.find((q) => q.k === p.k);
        const high = was && Math.max(...row(before, was).map((q) => q.h));  // as tall as the one beside it, no more
        if (was && (Math.abs(p.x - was.x) > 9 || Math.abs(p.w - was.w) > 9 || (p.text === was.text && (p.h > high + 48 || p.h < was.h - 24)))) say(p.k + " changes: " + [was.x, was.w, was.h] + " to " + [p.x, p.w, p.h]);
      });
      now.forEach((p) => {  // the card that moved keeps its distance from what is over and under it
        const side = Math.min(p.x + p.w, moved.x + moved.w) - Math.max(p.x, moved.x) > 4, far = Math.max(p.y - moved.y - moved.h, moved.y - p.y - p.h);
        if (p !== moved && p.card && side && far < 12) say(from.k + " is " + far + " pixels from " + p.k);
      });
      row(now, moved).filter((p) => !row(now, moved).some((q) => q.x > p.x + 2)).forEach((p) => { if (p.room > 9) say("a hole of " + Math.round(p.room) + " pixels beside " + p.k); });
      await page.evaluate(() => Cards225.back());
      await calm(page);
      const end = await page.evaluate(PIECES), both = (l, m) => l.filter((p) => m.some((q) => q.k === p.k)), after = differ(both(before, end), both(end, before), ["x", "w"]);
      if (after) say("the cards are not put back as before: " + after);
    }
  }));
  check(tried > (width ? 10 : 20), "cards moved on few pages: " + tried);
}
async function cards(browser) {
  const c = await context(browser, {}, { animations: "fun" }), page = await start(c, "support");
  const order = async () => (await page.evaluate(PIECES)).filter((p) => p.card).map((p) => [p.k, p.y, p.x, p.w, p.h]), size = async (n) => (await order()).find((x) => x[0] === n);
  const top = async () => (await order()).sort((a, b) => a[1] - b[1] || a[2] - b[2]).map((x) => x[0]);
  const grip = (n) => page.locator(`#content .card[data-card$="|${n}"] .card-grip`).first();
  const still = async (what) => broken(await page.evaluate(PIECES), await page.evaluate(LOG), await page.evaluate(SIDEWAYS)).forEach((x) => problems.push(what + ": " + x));
  await calm(page);
  const before = await order(), first = await page.evaluate(PIECES);
  check(before.length > 4, "few cards: " + before.length);
  // With the mouse: a card of the right column goes to the left of the first one, and a line shows where before it moves.
  const from = "Risk levels";
  await carry(page, from, before[0][0], 0.05, 0.4);
  check(await page.evaluate(() => { const l = document.querySelector(".card-line"), g = document.querySelector(".card-ghost"); return l && !l.hidden && l.offsetHeight > 100 && l.offsetWidth < 8 && !!g; }), "no line shows where the card goes");
  const early = differ(first, await page.evaluate(PIECES), ["x", "y", "w", "h"]);
  check(!early, "the cards move before the button is let go: " + early);
  await page.mouse.up();
  await page.waitForTimeout(400);
  check((await top())[0] === from, "the card does not move with the mouse: " + (await top()).join(", "));
  check(!(await page.locator(".card-line, .card-ghost, .cards-dragging, .card-moving").count()), "something of the drag stays on the page");
  await still("after a move");
  // Escape leaves everything as it was, and so does a page read again while the card is in the air: the drag goes on.
  let was = JSON.stringify(await order());
  await carry(page, from, "Frequently asked questions", 0.5, 0.2);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await page.waitForTimeout(150);
  check(JSON.stringify(await order()) === was && !(await page.locator(".card-line, .cards-dragging").count()), "Escape does not leave the cards as they were");
  await carry(page, from, before[0][0], 0.95, 0.3);
  await page.evaluate(() => App.render());
  await ready(page);
  await page.waitForTimeout(300);
  await page.mouse.move(700, 500);
  await page.mouse.up();
  await page.waitForTimeout(400);
  check(!(await page.locator(".card-line, .card-ghost, .cards-dragging, .card-moving").count()), "a page read again leaves the drag hanging");
  check((await order()).length === before.length, "a page read again during a drag loses cards");
  await still("after a page read again");
  // With the keyboard: it changes place with the next one, one step wider, one step taller; the focus stays on the grip.
  await page.evaluate(() => { Cards225.back(); document.getElementById("announcer").textContent = ""; });
  await page.waitForTimeout(200);
  const one = before[0][0];
  await grip(one).focus();
  await page.keyboard.press("ArrowRight");
  await page.waitForTimeout(300);
  check((await size(one))[1] !== before[0][1] || (await size(one))[2] !== before[0][2], "the card does not move with the keyboard");
  await page.waitForFunction(() => /^Scheda \d+ di \d+$/.test(document.getElementById("announcer").textContent.trim()), null, { timeout: 5000 }).catch(() => problems.push("the new place is not announced"));
  await grip("Risk levels").focus();
  was = await size("Risk levels");
  await page.keyboard.press("Shift+ArrowRight");
  const wide = await size("Risk levels");  // wider, its text may need fewer lines
  await page.keyboard.press("Shift+ArrowDown");
  const now = await size("Risk levels");
  check(wide[3] > was[3] && now[4] > wide[4], "the size does not change with the keyboard: " + [was, wide, now].map((x) => x.slice(3)).join(" to "));
  check(await grip("Risk levels").evaluate((n) => n === document.activeElement), "the focus leaves the grip");
  await calm(page);
  await still("after the keyboard");
  // With the corner: a frame shows the size, then the card takes it and the one beside gives the room.
  const name = "Getting started";
  await page.locator(`#content .card[data-card$="|${name}"]`).first().scrollIntoViewIfNeeded();
  was = await size(name);
  const box = await page.locator(`#content .card[data-card$="|${name}"]`).first().boundingBox();
  if (box.y + box.height < 860) {
    await page.mouse.move(box.x + box.width - 6, box.y + box.height - 6);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width - 230, box.y + box.height - 6, { steps: 8 });
    await page.waitForTimeout(60);
    check(await page.locator(".card-frame").count() === 1 && (await size(name))[3] === was[3], "the corner does not show the size before");
    await page.mouse.up();
    await page.waitForTimeout(300);
    check((await size(name))[3] < was[3] - 80, "the corner does not change the width: " + was[3] + " to " + (await size(name))[3]);
    await still("after the corner");
  } else problems.push("the corner of " + name + " is out of sight");
  // Kept after the page is read again and after another page; then put back, and back again with Undo.
  const kept = JSON.stringify(await order());
  await page.reload();
  await ready(page);
  await page.waitForTimeout(300);
  check(JSON.stringify(await order()) === kept, "the cards are not where they were after a reload");
  await open(page, "storage");
  check(!(await page.locator("#content .cards-note, #content .cards-piece").count()), "another page is arranged too");
  await open(page, "support");
  await page.waitForTimeout(300);
  check(JSON.stringify(await order()) === kept, "the cards are not where they were after another page");
  await page.click("[data-cards-back]");
  await calm(page);
  const after = differ(first, await page.evaluate(PIECES), ["x", "y", "w", "h"]);
  check(!after, "the cards are not put back as before: " + after);
  await page.click(".toast-act");
  await page.waitForTimeout(300);
  check(JSON.stringify((await order()).map((x) => x.slice(1, 4))) === JSON.stringify(JSON.parse(kept).map((x) => x.slice(1, 4))), "Undo does not bring the arrangement back");
  // On a tablet two columns at most, on a phone the cards are one under the other, whole.
  await page.setViewportSize({ width: 1100, height: 800 });
  await page.waitForTimeout(300);
  await still("on a tablet");
  await page.setViewportSize({ width: 375, height: 800 });
  await page.waitForTimeout(300);
  check((await order()).every((x) => x[3] > 320), "on a phone the cards keep their columns: " + JSON.stringify((await order()).map((x) => x[3])));
  await still("on a phone");
  // Recommendations: a card goes into the other pile. The pile keeps its distances, the card left alone beside it its height.
  await page.setViewportSize({ width: 1400, height: 900 });
  await open(page, "recommendations");
  await calm(page);
  const alone = await size("By impact");
  await carry(page, "By area", "Filters", 0.5, 0.9);
  await page.mouse.up();
  await calm(page);
  const pile = [await size("Filters"), await size("By area"), await size("Improvements")], gaps = [1, 2].map((i) => pile[i][1] - pile[i - 1][1] - pile[i - 1][4]);
  check(gaps.every((g) => g >= 12 && g <= 30), "the cards of a pile are not at their distance: " + gaps);
  check(Math.abs((await size("By impact"))[4] - alone[4]) < 24, "a card beside a pile is stretched: " + alone[4] + " to " + (await size("By impact"))[4]);
  await still("on the recommendations");
  // The dashboard, where in 2.25.0 a card grew without end, with the arrangement that version left behind.
  await page.evaluate(() => localStorage.setItem("wmm.cards", JSON.stringify({ dashboard: { order: ["Boost", "To do now"], size: { Boost: { w: 9, h: 300 } } } })));
  await open(page, "dashboard");
  await page.waitForSelector('#content .card[data-card$="|Boost"]', { timeout: WAIT });
  await page.waitForTimeout(500);
  const boost = await size("Boost"), todo = await size("To do now");
  check(boost[1] === todo[1] && boost[2] < todo[2] && boost[4] === 300, "the arrangement of 2.25.0 is not kept: " + JSON.stringify([boost, todo]));
  await page.waitForTimeout(600);
  check((await size("To do now"))[4] === todo[4] && todo[4] < 500, "a card of the dashboard grows by itself: " + todo[4] + " to " + (await size("To do now"))[4]);
  await still("on the dashboard");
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
  try { await { pages, words, cards, arrange, narrow, keys, phone }[PART](browser); } catch (e) { problems.push(PART + ": " + (e.stack || e.message).split("\n").slice(0, 4).join(" ")); }
  await browser.close();
  if (problems.length) { console.error(problems.join("\n")); process.exit(1); }
  console.log(PART + " ok");
})();
