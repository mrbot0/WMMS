/* 2.28.1: the shared pages for roles that see only some areas, with accounts on:
     node tests/e2e/roles_check.js http://127.0.0.1:PORT TOKEN '{"some": [user, password], "none": [...], "all": [...]}' [pictures folder]
   "some" does not see Storage, Security and System Integrity; "none" sees no area; "all" is the Auditor, who reads the results of
   all of them. No page breaks, asks for something it is refused, or states what it was not told. Prints JSON. */
"use strict";
const { chromium } = require("playwright");
const path = require("path");

const BASE = process.argv[2], TOKEN = process.argv[3], PEOPLE = JSON.parse(process.argv[4]), PICTURES = process.argv[5];
const NOTE = "Vedi solo le aree che il tuo ruolo permette.";
const HIDDEN = ["storage", "security", "integrity"];

(async () => {
  const failures = [], misses = new Set();
  let steps = 0, who = "";
  const check = (ok, step, problem) => { steps++; if (!ok) failures.push({ step: who + " " + step, problem: problem }); };
  const browser = await chromium.launch();

  async function person(name, visit) {
    who = name;
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "it-IT" });
    await context.addInitScript(([token]) => {
      sessionStorage.setItem("wmm.token", token);
      for (const k of ["tourDone", "guidesOff"]) localStorage.setItem("wmm." + k, "true");
      localStorage.setItem("wmm.i18nAudit", "1");
      localStorage.setItem("wmm.lang", JSON.stringify("it"));
    }, [TOKEN]);
    const page = await context.newPage(), refused = [];
    page.on("pageerror", (e) => check(false, "page error", String((e && e.message) || e)));
    page.on("response", (r) => { if (r.url().includes("/api/") && r.status() >= 400 && !r.url().includes("/auth/")) refused.push(r.status() + " " + r.url().split("/api/v1")[1]); });
    await page.goto(BASE + "/#/dashboard");
    await page.waitForSelector("[data-login]", { timeout: 20000 });
    await page.fill("[data-login] input[name=username]", PEOPLE[name][0]);
    await page.fill("[data-login] input[name=password]", PEOPLE[name][1]);
    await page.click("[data-login] button[type=submit]");
    await page.waitForFunction(() => !document.getElementById("auth-overlay"), null, { timeout: 60000 });
    const open = async (hash) => {
      await page.evaluate((h) => { document.getElementById("content").removeAttribute("data-done"); if (location.hash === h) App.render(); else location.hash = h; }, "#/" + hash);
      await page.waitForFunction((n) => (document.querySelector("#content") || {}).dataset?.done === n && !document.querySelector("#content .skeleton"), hash.split("?")[0], { timeout: 60000 });
      await page.waitForTimeout(500);
      check(await page.$("#content .error-box") === null, hash, "an error box");
      if (PICTURES) await page.screenshot({ path: path.join(PICTURES, "roles_" + name + "_" + hash.replace(/\W+/g, "_") + ".png") });
      return page.$eval("#content", (c) => c.textContent);
    };
    const links = (selector) => page.$$eval(selector, (l) => l.map((a) => a.getAttribute("href").slice(2)));
    await visit(page, open, links);
    check(refused.length === 0, "answers", refused.join(", "));
    for (const m of await page.evaluate(() => I18N.misses()).catch(() => [])) misses.add(m);
    await context.close();
  }

  await person("some", async (page, open, links) => {
    const text = await open("dashboard");
    check(text.includes(NOTE), "dashboard", "no note about the areas");
    for (const a of HIDDEN) check(!(await links("#content .hub-links a, #content .tile")).includes(a), "dashboard", "a link to " + a);
    check((await links("#content .tile")).length === 6, "dashboard", "the tiles are not six");
    check(text.includes("6 aree valutate su 6"), "dashboard", "it does not count the areas of the role");
    for (const t of ["Protezione in tempo reale", "Errori hardware (WHEA)"]) check(!text.includes(t), "dashboard", "it states " + t);
    for (const a of HIDDEN) check(!text.includes("mark-of-" + a), "dashboard", "it tells something of " + a);
    check(text.includes("Punteggio di Pulizia almeno 1"), "dashboard", "a goal left in English");
    await page.waitForSelector("#boost .boost-compact", { timeout: 20000 });
    check((await page.textContent("#boost summary")).trim() === "I controlli", "dashboard", "Boost still speaks of ten checks");
    const history = await open("history");
    check(history.includes(NOTE), "history", "no note");
    check((await page.$$eval("[data-filter=area] option", (o) => o.length)) === 7, "history", "the filter lists areas of others");
    check((await page.$$eval("#cmp-table tbody tr", (r) => r.length)) === 6, "history", "before and after lists areas of others");
    check(await open("history?area=storage") === history, "history", "a link to a hidden area does not show the others");
    await open("history?area=cleanup");
    check(await page.$eval("[data-filter=area]", (s) => s.value) === "cleanup", "history", "a link to an area of the role does not filter");
    check((await open("recommendations")).includes(NOTE), "recommendations", "no note");
    check((await open("reports")).includes(NOTE), "reports", "no note");
    const scopes = await page.$$eval("#report-form [name=scope] option", (o) => o.map((x) => x.value));
    check(scopes.length === 9 && !scopes.some((s) => HIDDEN.includes(s)), "reports", "scopes: " + scopes.join(" "));
    for (const scope of ["visit", "full", "dashboard", "cleanup"]) {
      await page.selectOption("#report-form [name=scope]", scope);
      await page.waitForFunction(() => { const d = document.querySelector(".report-frame").contentDocument; return d && d.querySelector("section > h2"); }, null, { timeout: 30000 })
        .catch(() => check(false, "reports", "no report for " + scope));
      await page.waitForTimeout(300);
    }
    for (const c of await page.evaluate(() => Object.keys(Pages).filter((p) => p.startsWith("cat-")))) {
      await open(c);
      check(!(await links("#content .hub-page")).some((p) => HIDDEN.includes(p)), c, "a page of a hidden area");
      if (c === "cat-health") check((await page.textContent("#content")).includes("Miglioramenti aperti"), c, "no number of the improvements for who may read them");
    }
    await open("activity");
  });

  await person("none", async (page, open, links) => {
    const text = await open("dashboard");
    check(text.includes(NOTE), "dashboard", "no note about the areas");
    check(await page.$(".hero") === null && (await links("#content .tile")).length === 0, "dashboard", "a score of nothing");
    check(!text.includes("questo PC è in ordine"), "dashboard", "it says that the PC is in order");
    check(!text.includes("controllo più vecchio") && !text.includes("Non rispettato") && !text.includes("Ancora nessuna scansione"), "dashboard", "it judges what it was not told");
    await page.waitForFunction(() => !document.querySelector("#boost"), null, { timeout: 20000 }).catch(() => check(false, "dashboard", "Boost without a check"));
    check((await page.textContent("#statusbar")).indexOf("Scansione più vecchia") < 0, "status bar", "the oldest scan of nothing");
    check((await open("history")).includes(NOTE), "history", "no note");
    check((await open("recommendations")).includes(NOTE), "recommendations", "no note");
  });

  await person("all", async (page, open, links) => {
    await open("history?area=storage");
    check(await page.$eval("[data-filter=area]", (s) => s.value) === "storage", "history", "the Auditor cannot filter by area");
    const text = await open("dashboard");
    check(!text.includes(NOTE), "dashboard", "a note for who sees everything");
    check((await links("#content .tile")).length === 9 && text.includes("Protezione in tempo reale"), "dashboard", "something is missing");
    await page.waitForSelector("#boost summary", { timeout: 20000 });
    check((await page.textContent("#boost summary")).trim() === "I dieci controlli", "dashboard", "not the ten checks");
    check(!(await open("history")).includes(NOTE), "history", "a note for who sees everything");
    const health = await open("cat-health");
    check(!health.includes(NOTE) && (await links("#content .hub-page")).length === 4, "cat-health", "something is missing");
    check(health.includes("Punteggio della categoria") && !/miglioramenti aperti|miglioramento/i.test(health), "cat-health", "a number of improvements it was not told");
    // 2.28.2: its reports, from the last scans. An area never scanned is not in the list: the Auditor cannot scan it.
    await open("reports");
    const areas = await page.$$eval("#report-form [name=scope] option", (o) => o.map((x) => x.value).slice(3));
    check(areas.length === 9, "reports", "areas: " + areas.join(" "));
    for (const [scope, sections] of [["full", 10], ["storage", 1], ["security", 1]]) {
      await page.selectOption("#report-form [name=scope]", scope);
      await page.waitForFunction(([n, a]) => { const d = document.querySelector(".report-frame").contentDocument, t = d ? [...d.querySelectorAll("section > h2")].map((h) => h.textContent) : [];
        return t.length === n && (a !== "security" || /Sicurezza/.test(t[0])); }, [sections, scope], { timeout: 20000 })
        .catch(async () => check(false, "reports", scope + ": " + await page.$eval(".report-frame", (f) => f.contentDocument.body.innerText.slice(0, 200))));
      const title = await page.$eval(".report-frame", (f) => (f.contentDocument.querySelector("h1") || {}).textContent || "");
      check(/^Report /.test(title), "reports", "a title in English: " + title);
      await page.waitForTimeout(300);
    }
    if (PICTURES) await page.screenshot({ path: path.join(PICTURES, "roles_all_report.png") });
    await page.evaluate(() => { App.state.scanned = Object.assign({}, App.state.scanned, { network: null }); });
    await open("reports");
    check(!(await page.$$eval("#report-form [name=scope] option", (o) => o.map((x) => x.value))).includes("network"), "reports", "a report that would need a scan");
  });

  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: [...misses].sort() }));
  process.exit(failures.length ? 1 : 0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String((e && e.stack) || e) }] })); process.exit(2); });
