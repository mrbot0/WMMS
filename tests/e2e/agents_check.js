/* The page Agents (2.27; since 2.28 a team of twenty) in the browser, in Italian, on the pretend PC of tests/test_e2e.py:
     node tests/e2e/agents_check.js http://127.0.0.1:PORT TOKEN [folder for pictures]        (MODEL_URL: a model that is not real)
   Talking without a model, from off to on, a look, yes, no, details, the playbook, notes, tasks, models (with a download), the register, History, stop, and the
   same at the width of a phone. Prints JSON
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
  const shows = async (selector, text, timeout) => {
    steps++;
    await page.waitForFunction(([s, t]) => { const e = document.querySelector(s); return e && e.innerText.toLowerCase().indexOf(t.toLowerCase()) >= 0; }, [selector, text], timeout ? { timeout: timeout } : undefined)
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
    const said = async (text) => shows("[data-talk]", text);
    const ask = async (text) => { await page.fill("[data-write] textarea", text); await page.keyboard.press("Enter"); await page.waitForFunction(() => !document.querySelector("[data-write] textarea").value); };
    const answered = async (n) => page.waitForFunction((k) => document.querySelectorAll(".tm-msg:not(.tm-mine) .tm-when").length >= k && !document.querySelector("[data-talk] .tm-live"), n);
    const tab = async (id) => { await page.click("[data-page-tab=" + id + "]"); await page.waitForSelector("[data-tab-group=" + id + "]:not(.tab-hidden)"); };

    step = "off";
    await page.goto(BASE + "/#/agents");
    await shows("#page-title", "Agenti");
    await shows("[data-agents]", "Gli agenti sono spenti");
    await shows("[data-agents]", "anche ciò che si può riportare esattamente com'era");
    check(await page.locator("[data-look]").count() === 0, "a look can be asked while the agents are off");
    await picture("01-off");

    step = "talk to the team";
    await page.click("[data-head] [data-talk-with=team]");
    await said("Come sta il PC?");
    check(await page.evaluate(() => document.activeElement.tagName) === "TEXTAREA", "the conversation opens without the cursor in its box");
    check(await page.locator("[data-with] option").count() === 21, "the list does not have the team and its twenty agents");
    await picture("02-chat");
    await page.locator("[data-ask]", { hasText: "Come sta il PC?" }).click();
    await said("La squadra non ha ancora guardato");
    await answered(1);
    await ask("Svuota il cestino");
    await said("Ecco che cosa puoi fare");
    await answered(2);
    await said("Lindo");
    check(await page.locator(".tm-cards [data-yes]").count() === 1, "the order has no card to answer");
    await picture("03-card");
    await page.locator(".tm-cards").getByText("Dettagli").click();
    await shows(".modal", "Non si torna indietro");
    await picture("04-card-details");
    await page.keyboard.press("Escape");
    await page.locator(".tm-cards [data-no]").click();
    await said("Hai detto no");
    check(await page.locator(".tm-cards [data-yes]").count() === 0, "a card refused can still be answered");

    step = "a doubt";
    await ask("Che cosa vuol dire l'errore 0x80070005 di Windows Update?");
    await shows("[data-talk]", "Non ero sicuro, quindi ho cercato");
    await answered(3);
    check(await page.getAttribute(".tm-found a", "href") === "https://learn.microsoft.com/it-it/troubleshoot/windows-client/update", "the source is not a link to its page");
    check(await page.locator("[data-talk] script").count() === 0 && !(await page.evaluate(() => window.hacked)), "something in a page of the internet ran");
    await picture("05-doubt");
    await ask("errore 0x80070005 di Windows Update");
    await said("L'avevo già cercato");
    await answered(4);

    step = "a task";
    await ask("Controlla la salute dei dischi ogni settimana");
    await said("Lo farò, e troverai la risposta qui");
    await answered(5);
    await page.selectOption("[data-with]", "disks");
    await said("I miei dischi sono in salute?");
    await tab("notes");
    await shows("[data-notes]", "Controlla la salute dei dischi");
    await shows("[data-notes]", "Ogni settimana");
    await shows("[data-notes]", "Microsoft Learn");
    await picture("06-notes");
    await page.fill(".tm-search", "stampante");
    await shows("[data-list]", "Nessun risultato");
    await page.fill(".tm-search", "");
    await page.click("[data-task]");
    await shows("[data-notes]", "Ancora nessun compito");
    await page.click("[data-notes] [data-note]");
    await shows("[data-notes]", "Ancora nessun appunto");

    step = "a model";
    await page.click("[data-chat] [data-models]");
    await shows("[data-tab-group=models]", "Come pensano gli agenti");
    await page.fill("[data-url] input", "ftp://x");
    await page.click("[data-url] button");
    await shows("body", "Scrivi un indirizzo come");
    await page.fill("[data-url] input", process.env.MODEL_URL);
    await page.click("[data-url] button");
    await page.waitForFunction(() => Array.from(document.querySelectorAll("[data-default] option")).some((o) => o.value === "custom/small-3b"));
    await page.selectOption("[data-default]", "custom/small-3b");
    await page.click("[data-try]");
    await shows("[data-tried]", "Funziona e capisce gli agenti");
    await picture("07-models");

    step = "the recommended models";
    const model = (id) => page.locator("[data-pool] [data-model='" + id + "']");
    await shows("[data-pool]", "Modelli consigliati");
    await shows("[data-pool]", "Memoria di questo PC");
    check(await page.locator("[data-pool] [data-model]").count() === 8, "the list does not have eight models");
    check(/Già qui/i.test(await model("granite4.2:3b").innerText()), "the model already in Ollama is not told");
    check(/Consigliato per questo PC/i.test(await page.locator("[data-pool]").innerText()), "none of the models is suggested for this PC");
    check(/Serve più memoria/i.test(await model("gpt-oss:20b").innerText()), "a model too big for this PC is not told");
    await model("qwen3.5:4b").locator("[data-pull]").click();
    await page.waitForSelector("[data-pool] [role=progressbar]");
    check(await model("granite4.2:8b").locator("[data-pull]").isDisabled(), "two models can be downloaded together");
    await picture("07b-download");
    await page.click("[data-pull-stop]");
    await shows("[data-pool]", "L'hai fermato");
    await model("qwen3.5:4b").locator("[data-pull]").click();
    await shows("body", "non è stato scaricato niente");
    await page.waitForSelector("[data-pool] [data-pull]:not([disabled])");
    await model("granite4.2:3b").locator("[data-use]").click();
    await page.waitForFunction(() => document.querySelector("[data-default]").value === "ollama/granite4.2:3b");
    check(/In uso/i.test(await model("granite4.2:3b").innerText()), "the model in use is not told");
    await page.selectOption("[data-default]", "custom/small-3b");
    await page.waitForFunction(() => document.querySelector("[data-model='granite4.2:3b'] [data-use]"));

    step = "a model for one agent";
    await page.locator("summary", { hasText: "Un modello diverso per un agente" }).click();
    await page.selectOption("select[data-agent=games]", "none");
    await page.waitForFunction(() => document.querySelector("select[data-agent=games]").value === "none" && document.querySelector("select[data-agent=games]").closest("details").open);
    await page.selectOption("[data-with]", "space");
    await shows("[data-foot]", "small-3b");
    await ask("Quanto spazio ho?");
    await said("Hai 300 GB liberi");
    await answered(1);
    check(await page.locator(".tm-prose strong").count() === 1 && await page.locator(".tm-prose li").count() === 2, "the answer of the model lost its bold or its bullets");
    check(await page.locator(".tm-prose img, .tm-prose script").count() === 0, "what the model wrote became part of the page");
    await page.locator(".tm-steps summary").click();
    await said("Guarda");
    await picture("08-model-answer");
    await page.click("[data-forget]");
    await page.click(".modal .btn-danger");
    await said("Chiedimi qualcosa");
    await page.click("[data-close]");
    check(await page.locator("[data-chat]").isHidden(), "the conversation does not close");

    step = "turn on";
    await tab("today");
    await page.click("[data-on]");
    await shows(".modal", "Propongono, e fanno da soli le cose sicure");
    await shows(".modal", "Fanno da soli le cose sicure e ciò che si può annullare");
    check(await page.locator(".modal [value=reversible]").first().isChecked(), "the choice that does the most is not the first one proposed");
    await page.locator(".modal summary", { hasText: "Quali" }).click();
    await shows(".modal", "l'agente la annulla da solo");
    await shows(".modal", "Lindo (");  // who does what alone, by name
    await shows(".modal", "te lo chiede sempre");
    check(!(await page.locator(".modal [data-each]").isVisible()), "the choice for each one shows before it is asked");
    await picture("09-turn-on");
    await page.check(".modal [value=own]");
    await page.selectOption(".modal select[data-agent=space]", "propose");
    await page.selectOption(".modal select[data-agent=cleanup]", "propose");
    await page.selectOption(".modal select[data-agent=lan]", "off");
    await page.selectOption(".modal select[data-agent=antivirus]", "safe");
    check(await page.inputValue(".modal select[data-agent=privacy]") === "reversible" && await page.inputValue(".modal select[data-agent=apps]") === "propose", "each agent does not start from the most it may do");
    check(await page.locator(".modal select[data-agent=games] option[value=safe]").isDisabled(), "an agent with nothing safe can be told to act alone");
    await picture("10-each");
    await page.click(".modal .btn-primary");
    await shows("[data-agents]", "Gli agenti non hanno ancora guardato");
    await tab("team");
    const modes = (l) => page.locator(l.map((a) => "[data-tile=" + a + "] [data-mode][aria-checked=true]").join(",")).evaluateAll((x) => x.map((b) => b.dataset.agent + ":" + b.dataset.mode).join());
    check(await modes(["space", "lan", "antivirus"]) === "space:propose,lan:off,antivirus:safe", "the choices of the dialog were not kept: " + await modes(["space", "lan", "antivirus"]));
    check(await page.locator(".tm-tile").count() === 20, "the team does not have twenty");
    await picture("11-team");
    await tab("today");

    step = "look";
    await page.click("[data-look]");
    await shows("[data-agents]", "Le cache dei browser occupano 1,0 GB");
    await page.waitForFunction(() => !document.querySelector("[data-look]").disabled, null, { timeout: 60000 });
    await shows("[data-agents]", "Toglie qualcosa");
    await shows("[data-agents]", "Windows tiene 1,5 GB di file di aggiornamento");
    await shows("[data-agents]", "L'agente, da solo");
    await shows("[data-agents]", "Rimandate");
    await shows("[data-agents]", "Stavi usando il PC");
    await shows("[data-agents]", "Ultima analisi rapida 30 giorni fa");
    await shows("[data-agents]", "Le firme hanno 9 giorni");
    check(/^data$/i.test(await page.innerText("[data-agents] .table th")), "the column of the dates is not «Data»: " + await page.innerText("[data-agents] .table th"));
    const count = await page.locator("[data-agents] .card").first().locator("[data-yes]").count();
    check(Number(await page.innerText("#nav a[href='#/agents'] .nav-score")) === count, "the number in the menu is not the one of the proposals that wait");
    await picture("12-waiting");
    await page.evaluate(() => { document.getElementById("scroller").scrollTop = 1200; });
    await picture("13-below");

    step = "details";
    await page.evaluate(() => { document.getElementById("scroller").scrollTop = 0; });
    await waiting("cache dei browser").getByText("Dettagli").click();
    for (const t of ["Che cosa ci guadagni", "Che cosa puoi notare", "Come tornare indietro", "Meglio aspettare", "Stai usando il PC, e lo noterai", "Perché non parte da sola"]) await shows(".modal", t);
    await picture("14-details");
    await page.keyboard.press("Escape");

    step = "no";
    await waiting("Assistenza remota").locator("[data-no]").click();
    await shows("body", "L'agente non lo chiederà più per trenta giorni");
    await shows("[data-agents]", "Hai detto no");
    check(await waiting("Assistenza remota").locator("[data-yes]").count() === 0, "a proposal refused still waits");
    await page.locator(".ag-item", { hasText: "Assistenza remota" }).locator("[data-rethink]").click();
    await page.waitForFunction(() => !Array.from(document.querySelectorAll(".ag-item")).some((x) => /Assistenza remota/.test(x.innerText)));

    step = "yes";
    await waiting("cache dei browser").locator("[data-yes]").click();
    await shows(".modal", "Chiudi prima i browser");
    await picture("15-confirm");
    await page.click(".modal .btn-primary");
    await page.waitForFunction(() => Array.from(document.querySelectorAll("[data-agents] .table tr")).some((r) => /cache dei browser/i.test(r.innerText) && /Tu/.test(r.innerText)));
    check(await waiting("cache dei browser").locator("[data-yes]").count() === 0, "an action already run still waits");

    step = "the playbook";
    await tab("team");
    await page.click("[data-book=cleanup]");
    await shows(".modal", "Lindo · ");
    await shows(".modal", "Che cosa fa solo se lo chiedi");
    await shows(".modal", "Che cosa può controllare");
    const entry = page.locator(".modal .ag-entry", { hasText: "Non di nuovo prima di" }).first();
    await page.locator(".modal .ag-entry summary").first().click();
    await picture("16-playbook");
    const held = await page.locator(".modal [data-entry]").evaluateAll((l) => l.filter((s) => s.options.length === 3).map((s) => s.dataset.entry)[0]);
    await page.locator(".modal [data-entry='" + held + "']").evaluate((s) => { s.closest("details").open = true; });
    await page.selectOption(".modal [data-entry='" + held + "']", "off");
    await shows("body", "Salvato");
    check(await page.locator(".modal [data-entry='cleanup.recycle_bin'] option").count() === 2, "an action that always asks offers more than two choices");
    check(!!(await entry.count()), "the entries do not say when the action may run again");
    await page.keyboard.press("Escape");

    step = "a mode";
    const mode = (m) => "[data-tile=cleanup] [data-mode=" + m + "]";
    await page.click(mode("reversible"));
    await shows(".modal", "Prima di cambiare un'impostazione annota com'era");
    await page.keyboard.press("Escape");
    await page.click(mode("safe"));
    await shows(".modal", "Fa queste da solo");
    await page.keyboard.press("Escape");
    check(await page.getAttribute(mode("propose"), "aria-checked") === "true", "the mode changed without the yes");
    await page.focus(mode("propose"));
    await page.keyboard.press("ArrowLeft");
    check(await page.evaluate(() => document.activeElement.dataset.mode) === "off", "the arrows do not move between the choices");
    await page.click(mode("off"));
    await page.waitForFunction((s) => document.querySelector(s).getAttribute("aria-checked") === "true", mode("off"));

    step = "the register";
    await tab("today");
    await shows("[data-agents]", "Negli ultimi trenta giorni");
    await page.click("[data-open-register]");
    await shows("[data-register]", "Che cosa hanno fatto gli agenti");
    await shows("[data-register]", "Problemi risolti");
    await shows("[data-register]", "L'agente, da solo");
    await shows("[data-register]", "Hai detto sì");  // the cache of the browsers, started by the person
    await shows("[data-register]", "Riporta com'era");
    await shows(".rg-before", "Internet, DNS ok");
    await page.locator(".rg-values summary").first().click();
    await shows(".rg-values", "WMM-test");
    await picture("17-register");
    await page.locator("[data-back]").first().click();
    await shows(".modal", "Annullare questa azione?");
    await page.click(".modal .btn-primary");
    await shows("body", "Modalità anteprima: non è stato ripristinato nulla");
    await page.locator("[data-round]").first().click();
    await shows(".modal", "a partire dall'ultima azione");
    await picture("17b-round");
    await page.keyboard.press("Escape");
    const [file] = await Promise.all([page.waitForEvent("download"), page.click("[data-csv]")]);
    check(file.suggestedFilename() === "wmm-agents-register.csv", "the table has another name: " + file.suggestedFilename());
    await page.selectOption("[data-days]", "7");
    await page.waitForFunction(() => document.querySelector("[data-days]").value === "7" && !document.querySelector("[data-register] .spinner"));

    step = "history";
    await page.evaluate(() => { location.hash = "#/history"; });
    await shows("#runs-table", "Agente");
    await shows("#runs-table", "con il tuo sì");
    await shows("#runs-table", "da solo");
    await shows("#runs-table", "Scudo");
    await picture("17-history");

    step = "stop";
    await page.evaluate(() => { location.hash = "#/agents"; });
    await page.click("[data-stop]");
    await shows("[data-agents]", "Gli agenti sono spenti");
    check(await page.locator("#nav a[href='#/agents'] .nav-score").count() === 0, "the menu still counts proposals");

    step = "phone";
    await page.setViewportSize({ width: 375, height: 812 });
    await tab("today");
    await narrow("the page of the agents off");
    for (const t of ["team", "register", "notes", "models"]) { await tab(t); await narrow("the tab " + t); await picture("18-phone-" + t); }
    await tab("today");
    await page.click("[data-head] [data-talk-with=team]");
    await said("Svuota il cestino");
    check(await page.evaluate(() => { const r = document.querySelector("[data-chat]").getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.height >= innerHeight - 1; }), "on a phone the conversation is not as large as the screen");
    await picture("19-phone-chat");
    await page.click("[data-close]");
    await page.click("[data-on]");
    await page.click(".modal .btn-primary");
    await shows("[data-agents]", "Ti aspettano");
    await narrow("the page of the agents on");
    await picture("20-phone");
  } catch (e) { failures.push({ step: step, problem: String(e.message).slice(0, 500) }); await picture("failed"); }
  if (errors.length) failures.push({ step: "scripts", problem: errors.slice(0, 3).join(" | ") });
  const misses = await page.evaluate(() => I18N.misses()).catch(() => []);
  await browser.close();
  process.stdout.write(JSON.stringify({ steps: steps, failures: failures, misses: misses.sort() }));
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ steps: 0, misses: [], failures: [{ step: "runner", problem: String(e && e.stack || e) }] })); process.exit(2); });
