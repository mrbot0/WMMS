/* 2.24: the shorter menu, the search of everything, two pages side by side, what is running on every page, pages that come at
   once. The lists of search_index.js are compared with the real pages: --write (WMM_WRITE_INDEX=1) writes them again. */
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const [BASE, TOKEN] = process.argv.slice(2);
const FILE = path.join(__dirname, "..", "..", "wmm", "web", "js", "search_index.js");
const problems = [], WAIT = 60000;
const check = (ok, what) => { if (!ok) problems.push(what); };

async function ready(page) {
  await page.waitForFunction(() => document.querySelector("#content[data-done]") && !document.querySelector("#content .skeleton") && !document.querySelector(".page-stale"), null, { timeout: WAIT });
}
async function open(page, hash) {
  await page.evaluate((h) => { location.hash = h; }, hash);
  await page.waitForFunction((n) => (document.querySelector("#content") || {}).dataset?.done === n, hash.replace(/^#\//, "").split("?")[0], { timeout: WAIT });
  await ready(page);
}

/* The page asks nothing more of the agent for 300 ms (or for 6 s something goes on by itself). */
function count(page) {
  page.asking = new Set();
  page.on("request", (r) => { if (r.url().includes("/api/")) page.asking.add(r); });
  for (const e of ["requestfinished", "requestfailed"]) page.on(e, (r) => page.asking.delete(r));
}
async function quiet(page) {
  for (let calm = 0, i = 0; calm < 3 && i < 60; i++) { await page.waitForTimeout(100); calm = page.asking.size ? 0 : calm + 1; }
}

/* What the search should list: every tab of every page and every option of Settings, read from the pages themselves. */
async function collect(context, names) {
  const page = await context.newPage(), tabs = [], options = [];
  count(page);
  await page.goto(BASE + "/#/" + names[0].split("?")[0]);
  for (const name of names) {
    if (name.startsWith("settings?s=")) {
      const section = name.slice(11);
      await page.evaluate((s) => {
        document.getElementById("content").removeAttribute("data-done");  // or the section before would be read for this one
        Components.store("settingsSection", s);
        if (location.hash === "#/settings?s=" + s) App.render(); else location.hash = "#/settings?s=" + s;
      }, section);
      await page.waitForFunction(() => document.querySelector("#content[data-done=settings]") && !document.querySelector(".page-stale"), null, { timeout: WAIT });
      const read = () => page.evaluate((s) => Array.from(document.querySelectorAll("#content label, #content legend")).map((l) => {
        if (!l.offsetParent || l.closest(".settings-nav, .settings-search")) return null;
        const own = l.querySelector(".check-text") || l;
        const text = Array.from(own.childNodes).filter((n) => n.nodeType === 3).map((n) => n.nodeValue).join("").trim();
        return /[a-z]{3}/i.test(text) && !/^(From|Kind|Administrator|Auditor|Operator|Technician|Viewer|Password again)$/.test(text) ? [s, text] : null;
      }).filter(Boolean), section);
      await quiet(page);  // some sections ask the agent first
      options.push(...(await read()));
      continue;
    }
    await open(page, "#/" + name);
    await quiet(page);
    // Overview, Improvements, Tools and History are in every area: they would only fill the list.
    tabs.push(...(await page.evaluate((n) => Array.from(document.querySelectorAll("#content .page-tabs [data-page-tab]:not([data-page-tab=overview], [data-page-tab=improve], [data-page-tab=tools], [data-page-tab=history])")).map((b) =>
      [n, b.getAttribute("data-page-tab"), b.textContent.replace(/ \(.*\)$/, "").trim()]), name)));
  }
  await page.close();
  return { tabs, options };
}

async function newContext(browser, lang, width) {
  const context = await browser.newContext({ viewport: { width: width || 1500, height: 900 }, locale: "en-US" });
  await context.addInitScript(([token, lang]) => {
    sessionStorage.setItem("wmm.token", token);
    for (const [k, v] of Object.entries({ tourDone: true, guidesOff: true, fx: "off", lang })) if (localStorage.getItem("wmm." + k) == null) localStorage.setItem("wmm." + k, JSON.stringify(v));
  }, [TOKEN, lang]);
  return context;
}
async function start(context, where) {
  const page = await context.newPage();
  page.on("pageerror", (e) => problems.push("error in the page: " + e.message));
  await page.goto(BASE + "/#/" + (where || "dashboard"));
  await ready(page);
  return page;
}

/* ---------- the lists of the search ---------- */
async function index(browser) {
  const context = await newContext(browser, "en"), page = await start(context, "support");
  const names = await page.evaluate(() => Object.keys(Pages).filter((p) => !Pages[p].hub && !["settings", "netscan"].includes(p)));
  const sections = await page.evaluate(() => Pages.settings.all().map((s) => "settings?s=" + s[0]));
  const shares = [[], [], [], [], []];
  names.concat(sections).forEach((n, i) => shares[i % shares.length].push(n));
  const parts = await Promise.all(shares.map((s) => collect(context, s)));
  const key = (x) => x.slice(0, 2).join("|"), uniq = (l) => Array.from(new Map(l.map((x) => [key(x), x])).values());
  const order = (l, of) => uniq(l).sort((a, b) => of.indexOf(a[0]) - of.indexOf(b[0]));
  const tabs = order(parts.flatMap((p) => p.tabs), names), options = order(parts.flatMap((p) => p.options), sections.map((s) => s.slice(11)));
  if (process.env.WMM_WRITE_INDEX) {
    const lines = (l) => l.map((x) => "  " + JSON.stringify(x).replace(/","/g, "\", \"")).join(",\n");
    fs.writeFileSync(FILE, "/* Written by tests/e2e/navigation_check.js (WMM_WRITE_INDEX=1): the tabs of the pages and the options of Settings that the search lists.\n" +
      "   tabs: [page, tab, title]; options: [section of Settings, label]. */\nwindow.SEARCH_INDEX = { tabs: [\n" + lines(tabs) + "\n], options: [\n" + lines(options) + "\n] };\n");
  } else {
    // A tab or an option that this PC does not show (no battery, no Wi-Fi…) may stay in the list: opening it does no harm.
    const listed = await page.evaluate(() => SEARCH_INDEX), missing = (a, b) => a.filter((x) => !b.some((y) => key(x) === key(y))).map(key);
    check(!missing(tabs, listed.tabs).length, "tabs not in search_index.js: " + missing(tabs, listed.tabs).join("; "));
    check(!missing(options, listed.options).length, "options not in search_index.js: " + missing(options, listed.options).join("; "));
  }
  await context.close();
  return tabs.length + " tabs, " + options.length + " options";
}

/* ---------- the menu and the search ---------- */
async function find(browser) {
  const context = await newContext(browser, "it"), page = await start(context, "support");
  const menu = () => page.evaluate(() => Array.from(document.querySelectorAll("#nav > a.nav-item[href]")).map((a) => a.getAttribute("href").slice(2)));
  const rare = await page.evaluate(() => Nav224.rare());
  check((await menu()).length > 10 && !(await menu()).some((p) => rare.includes(p)), "the rare pages are in the menu");
  await page.click("[data-more]");
  check((await page.locator(".nav-later a").count()) === rare.length && await page.evaluate(() => document.activeElement.hasAttribute("data-more")), "More does not open");
  await page.click("[data-choose-pages]");
  await page.locator('.nav-choice input[value="events"]').check();
  await page.locator('.nav-choice input[value="services"]').uncheck();
  await page.click(".modal .btn-primary");
  check((await menu()).includes("events") && !(await menu()).includes("services"), "the choice of the pages is not kept");
  await page.click("[data-more]");
  check((await page.locator(".nav-later").count()) === 0, "More does not close");
  await open(page, "#/services");
  check((await page.locator(".nav-later a.active").count()) === 1, "a rare page on screen is not shown in the menu");

  // Words of every day, singular and plural, one wrong letter, a sentence.
  const first = (q) => page.evaluate((q) => Search224.find(q).slice(0, 6).map((x) => x.group + ":" + x.title), q);
  for (const [q, want] of [["servizi", "Pages:Services"], ["stampante", "Printers"], ["stampnate", "Printers"], ["pc lento", "slow"], ["aggiornamenti", "Pages:Updates"], ["lingua", "Settings:Language"], ["Pulizia", "Pages:Cleanup"],
    ["perche il mio pc fa rumore", "Quiet"], ["flush dns", "Flush DNS"], ["punto di ripristino", "restore point"], ["duplicati", "uplicate"]]) {
    const got = await first(q);
    check(got.some((x) => x.includes(want)), `"${q}" does not find ${want}: ${got.join(" | ")}`);
  }
  await page.keyboard.press("Control+k");
  const input = page.locator(".palette input");
  await input.fill("aspetto lingua");
  await input.fill("lingua");
  check(await page.evaluate(() => { const i = document.querySelector(".palette input"), a = document.getElementById(i.getAttribute("aria-activedescendant")); return i.getAttribute("role") === "combobox" && a && a.getAttribute("aria-selected") === "true" && a.querySelector("mark"); }),
    "the search does not say which result is chosen");
  await page.click('[data-kind="settings"]');
  check(await page.evaluate(() => Array.from(document.querySelectorAll(".palette-group")).every((g) => /Impostazioni|Preferenze/.test(g.textContent))), "the filter shows other kinds");
  await page.keyboard.press("Enter");
  await page.waitForSelector(".found-flash", { timeout: 15000 });
  check((await page.locator(".found-flash").innerText()).startsWith("Lingua") && (await page.locator(".palette").count()) === 0, "a setting is not pointed at");
  await page.keyboard.press("Escape");
  await page.evaluate(() => { document.activeElement.blur(); Components.palette.open("zzzqqq"); });
  check((await page.locator(".palette li.empty").innerText()).startsWith("Nessun"), "nothing found is not said in Italian");
  await page.keyboard.press("Escape");
  check((await page.locator(".palette").count()) === 0, "Esc does not close the search");
  // Everything the search can write, in Italian: names of programs, of other companies and of Windows itself left out.
  const english = await page.evaluate(() => Search224.all().filter((x) => !x.spoken && !["Programs", "Recent runs"].includes(x.group)).flatMap((x) => [[x.title, x.shown], [x.sub, x.below]].concat(x.desc ? [[x.desc, I18N.t(x.desc)]] : []))
    .filter((p) => p[0] && p[0] === p[1] && /\b(the|of|and|to|this|with|for|is|are|your|from|in|on|a|every|not|my|open|all)\b/i.test(p[0])).map((p) => p[0]));
  check(!english.length, "left in English in the search: " + Array.from(new Set(english)).join(" | "));
  await context.close();
}

/* ---------- two pages side by side ---------- */
async function beside(browser) {
  const context = await newContext(browser, "it"), page = await start(context, "support");
  await page.click("#btn-split");
  const inside = page.frameLocator("#split iframe");
  await inside.locator("#content[data-done]").waitFor({ timeout: WAIT });
  check(await inside.locator(".sidebar").isHidden() && await inside.locator(".topbar").isHidden(), "the page beside shows its menu");
  await page.selectOption("#split select", "settings");
  await inside.locator("#content[data-done=settings]").waitFor({ timeout: WAIT });
  check(page.url().endsWith("#/support") && await page.evaluate(() => Components.store("lastPage")) === "support", "the page beside changes the main one");
  const width = () => page.evaluate(() => document.getElementById("split").offsetWidth), before = await width();
  await page.locator(".split-bar").focus();
  await page.keyboard.press("ArrowLeft");
  check(await width() === before + 40, "the arrows do not move the separator");
  const bar = await page.locator(".split-bar").boundingBox();
  await page.mouse.move(bar.x + 4, 500);
  await page.mouse.down();
  await page.mouse.move(bar.x - 96, 500, { steps: 4 });
  await page.mouse.up();
  check(Math.abs(await width() - before - 140) < 3 && await page.evaluate(() => Components.store("splitWidth")) === await width(), "the separator cannot be dragged");
  check(await page.evaluate(() => document.querySelector(".main").scrollWidth <= document.querySelector(".main").clientWidth + 1), "the page on the left does not fit");
  await page.click('[data-split="swap"]');
  await inside.locator("#content[data-done=support]").waitFor({ timeout: WAIT });
  check(page.url().includes("#/settings"), "the pages are not swapped");
  await page.reload();
  await inside.locator("#content[data-done=support]").waitFor({ timeout: WAIT });
  // One key for both pages: a lock, an update or a sign-out of the big window stops the page beside too.
  const beside = page.frames().find((f) => f.url().includes("pane=1"));
  check(await beside.evaluate(() => API === window.parent.API && API.hasToken()), "the page beside has a key of its own");
  check(await page.evaluate(() => { API.hold(); return sessionStorage.getItem("wmm.token"); }) === null, "the key stays while the console is replaced");
  check(/being updated/.test(await beside.evaluate(() => API.get("/health").then(() => "answered", (e) => e.message))), "the page beside goes on while the console is replaced");
  await page.evaluate((k) => API.release(k), TOKEN);
  await page.evaluate(() => API.setToken(""));
  check(await beside.evaluate(() => !API.hasToken()), "the page beside stays connected after the lock");
  check(/not connected/.test(await beside.evaluate(() => API.post("/agent/token-check").then(() => "accepted", (e) => e.message))), "the page beside can still write after the lock");
  await page.evaluate((k) => API.setToken(k), TOKEN);
  await page.setViewportSize({ width: 1000, height: 800 });
  await page.waitForFunction(() => document.getElementById("split").hidden);
  check(await page.locator("#btn-split").isHidden(), "the button of the second page is there without room for it");
  await context.close();
}

/* ---------- what is running, and pages that come at once ---------- */
async function running(browser) {
  const context = await newContext(browser, "it");
  let list = [], slow = 0;
  await context.route("**/api/v1/activity", async (route) => {
    const answer = await route.fetch(), body = await answer.json();
    await route.fulfill({ response: answer, json: Object.assign(body, { progress: list }) });
  });
  await context.route("**/api/v1/health", async (route) => { await new Promise((r) => setTimeout(r, slow)); await route.continue(); });
  const page = await start(context, "support");
  check(await page.locator("#dock").isHidden(), "the line of what is running is there with nothing running");
  list = [{ id: "removals", kind: "list", title: "Removing programs", step: "Foo", done: 1, total: 4, percent: 25, left: 190, page: "#/apps?tab=programs" },
    { id: "s", kind: "scan", title: "Scan of all areas", done: 0, total: 1, percent: null, left: null, page: "#/activity" }];
  await page.evaluate(() => App.pollActivity());
  await page.waitForSelector(".dock-line");
  const text = (await page.locator("#dock").innerText()).replace(/\s+/g, " ");
  check(/Rimozione dei programmi 2 di 4 Foo 25% circa 3 min alla fine/.test(text), "the line of what is running: " + text);
  check(await page.locator(".dock-bar.indeterminate").count() === 1 && await page.locator('.dock-bar[aria-valuenow="25"]').count() === 1, "the bars do not say how far it is");
  await open(page, "#/schedules");
  check(await page.locator("#dock").isVisible(), "the line goes away on another page");
  list = [];
  await page.evaluate(() => App.pollActivity());
  await page.waitForSelector(".dock-line.done");
  check(/Finito/.test(await page.locator("#dock").innerText()), "the end is not said");

  // The page seen before comes back at once, can be read but not used, and gives way to the new one.
  slow = 1500;
  await page.evaluate(() => { location.hash = "#/support"; });
  await page.waitForSelector(".page-stale");
  check(await page.evaluate(() => { const s = document.querySelector(".page-stale"), c = document.getElementById("content"); return s.inert && s.innerText.length > 500 && !c.children.length && c.getAttribute("aria-busy") === "true"; }),
    "the page seen before does not come back at once");
  await ready(page);
  check(await page.evaluate(() => document.querySelectorAll(".page-stale").length === 0 && !document.getElementById("content").classList.contains("waiting") && document.querySelectorAll("#faq-search").length === 1), "the old page stays");
  // Read again on the spot: the reader keeps the place.
  await page.evaluate(() => { Loading224.jump(420); App.render(); });
  check(await page.evaluate(() => document.getElementById("scroller").scrollTop) === 420, "the refresh loses the place");
  await page.evaluate(() => { Loading224.jump(300); });
  await ready(page);
  check(Math.abs(await page.evaluate(() => document.getElementById("scroller").scrollTop) - 300) < 3, "the refresh moves the reader back");
  // The first time in a window: blocks in the shape of the page, then why it takes long.
  slow = 7000;
  await page.reload();
  await page.waitForSelector("#content .skeleton-row");
  const why = await page.waitForFunction(() => { const n = document.querySelector(".load-note"); return n && n.innerText; });  // it goes away with the wait
  check((await why.jsonValue()).startsWith("Windows sta ancora"), "the reason of the wait is not said in Italian");
  await ready(page);
  check(await page.locator(".load-note").count() === 0, "the reason of the wait stays");
  await context.unrouteAll({ behavior: "ignoreErrors" });
  await context.close();
}

(async () => {
  // A name after the address runs that part only: index, find, beside, running.
  const parts = [index, find, beside, running].filter((p) => !process.argv[4] || p.name === process.argv[4]), browser = await chromium.launch();
  const said = await Promise.all(parts.map((p) => p(browser).catch((e) => { problems.push(p.name + ": " + String(e.stack).split("\n").filter((r) => !/node_modules|waiting for|^\s*$/.test(r)).slice(0, 5).join(" ")); return ""; })));
  await browser.close();
  if (problems.length) { console.error("PROBLEMS\n" + problems.join("\n")); process.exit(1); }
  console.log("navigation: " + parts.map((p) => p.name).join(", ") + " OK " + (said[0] || ""));
})().catch((e) => { console.error(e); process.exit(1); });
