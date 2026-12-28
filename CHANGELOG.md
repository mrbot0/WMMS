# Changelog

All notable changes to Windows Maintenance Manager. The console shows the same notes under **What's new**
(sidebar version, status bar or command palette); they come from `wmm/changelog.py`.

## 2.30.1 — 2026-12-28

**Free standby memory works.**

- **What happened**: `tools._enable_privilege` passed the handle of the process to Windows without declaring its type. On 64 bits it arrived
  cut to 32, `OpenProcessToken` answered "handle not valid" (6), and the step said that the privilege was missing, also to an administrator
  and to SYSTEM. The step had never worked, and every quick maintenance and routine that contains it ended with an error.
- **Now** every type is declared, and the error is read the way ctypes keeps it. The note no longer compares the free memory before and
  after, which counts the standby memory too and does not change: the check reads the standby memory itself.
- Tests: `tests/test_v230.py::Privilege`; on GitHub `tests/setup/try_agents.py` runs the step as SYSTEM from Task Scheduler and as an administrator.

## 2.30.0 — 2026-12-28

**The agents do more by themselves, write it down and can put it back.**

- **A new choice, *Reversible***: besides the 14 safe actions an agent does alone 29 more: settings whose value is written down before
  the change, and caches that the programs make again. Updates, services, programs of others, what cannot be put back, what sends
  something to another company and the settings of a company PC always ask. Agents that were already on keep their choice.
- **A protection is never lowered**: right before a setting is changed alone its check is read again, in a round and in the chat; when nothing
  says that it is needed, a person decides. *Controlled folder access (audit)*, *Turn on SmartScreen* and *Reduce diagnostic data* leave a
  stricter value as it is, whoever starts them.
- **Agents › Register** (`GET /api/v1/agents/register`, also as CSV): when, who, why, who decided, before and after, what it brought.
  *Put it back* for one action, `POST /agents/rounds/<id>/undo` for a whole round. What is taken back is not proposed for thirty days.
- **The orchestrator** reads three areas at a time and all the checks together, orders the plan by what each action really brought on
  this PC, drops opposites, looks at the conditions again before each action, puts back what did not help, stops after two bad results,
  reads again the areas it changed, and tries later what had to wait. At most 12 actions in 20 minutes for the whole round.
- **`wmm/agent/exact.py`**: exact undo for Defender, firewall profiles, TCP auto-tuning and DNS of every adapter. When the way back cannot
  be read, no agent starts the change alone. After an undo the values are read again: what Windows did not take back is an error.
- **Recommended models** (`wmm/agent/agents/pool.py`): eight models with size, memory and licence, downloaded through Ollama from
  Agents › Models, with progress and stop. Only the ones of the list; a stopped download goes on from where it was.
- The answers in the chat make their checks together instead of one after the other.
- `API.download` carries the key for the reads that want it: the register could not be downloaded without accounts.
- **README, user guide and administrator manual**: the agents, their requirements, the recommended models; obsolete parts removed. A test
  compares the numbers of the README with the program.
- Tests: `tests/test_v230.py`, `tests/e2e/agents_check.js`, and on GitHub `tests/setup/try_agents.py` turns the firewall and the TCP tuning
  back on alone and puts the whole round back.

## 2.29.0 — 2026-12-28

**The program can be removed, whatever put it on the PC.**

- **What was missing**: the copy installed by `start_wmm.bat` or by *Fix automatically* had no uninstaller and was not in Windows ›
  Installed apps. The MSI left its schedules, firewall rules and decoy files behind, and could not be removed without Python 3.12.
  The uninstaller of the setup could cut a maintenance halfway. The console had no way to start any of them.
- **`wmm/uninstall.py`** knows who installed the program (`kind`: setup, msi, copy, folder) and removes it the right way: it hands
  over to `unins000.exe` or to `msiexec`, or does the work itself for a copy. A folder, this project included, is never touched.
- **Settings › This agent › Uninstall** (`GET` and `POST /api/v1/agent/uninstall`, only administrators): what goes, what stays, the
  programs still without internet, a box for the data that is never ticked by itself. The console closes, another process waits for
  its end and goes on.
- **Windows › Installed apps** lists the copy without setup. Its line is refreshed at every start, and goes away when the setup takes over.
- Files are deleted by name: whatever else is in the folder stays, and a link is removed without touching what it points to.
- `packaging/WindowsMaintenanceManager.iss`: a check for a run in progress before anything, `/DELETEDATA` and `/KEEPDATA`.
- `packaging/wmm.wxs`: `RemoveTraces` runs `wmm.py --before-uninstall`; `DELETEDATA=1`; the removal works without Python; an update
  (`UPGRADINGPRODUCTCODE`) no longer deletes the task of the background agent.
- `setup.remove`: a console that is an ancestor of the uninstaller is closed without its children, and the tasks of another
  installation that is still there are left alone.
- **The MSI installs the program where it says**: on GitHub, whose temporary folder has a short name (`RUNNER~1`), `tools/build_msi.ps1`
  put every file in a folder called `.0`, and nothing started. Found by the new check that installs the MSI for real.
- A console opened a moment ago is making its restore point (`run_brief` in `/agent/info`): setup and uninstaller wait for it, up
  to two minutes, instead of refusing.
- **Who may remove it**: this console is never removed from Applications, not even alone; `POST /agent/uninstall` follows the rules of
  Settings › Runs (reason, name of the PC, high-risk changes: with the data it is one); and Windows › Installed apps never gets a line
  that starts a Python which standard users can change, because Windows runs that line as administrator.
- Tests: `tests/test_v229.py`, `tests/e2e/removal_check.js`, and on GitHub the real thing: `tests/setup/try_msi.ps1` (new) and
  `tests/setup/try_setup.ps1` (removal asked from the console, copy without setup).

## 2.28.2 — 2026-12-28

**The Auditor can make the reports again.**

- **What happened**: a report read each area with the request of its page, which needs `view.<area>` and scans an area that was
  never scanned. The Auditor opens no page of an area, so the Full report and the report of one area were refused.
- **Now**: `GET /api/v1/areas/<area>/saved` answers with the last scan and never starts one. It needs `view.reports`, and an area
  the role may know about (`areas.py`): the Auditor of the program for all of them, any other role for its own. An area that was
  never scanned answers 404, and the page Reports does not offer it to who cannot scan it by opening its page.
- The pages of the categories asked for the improvements also for a role without Recommendations, and wrote "0" when they were
  refused. Now they do not ask, and leave the number out.
- The console no longer asks for the programs and for a new version on behalf of a role without Applications or Settings.
- The titles of the reports and the last English words in those of Security, Storage and System Integrity are in Italian.
- Tests: `SavedArea` in `tests/test_v2281.py`, and the Auditor's reports in `tests/e2e/roles_check.js`.

## 2.28.1 — 2026-12-28

**The shared pages show only the areas of your role.**

- **What happened**: with accounts on, a role made by you could be denied `view.<area>` for some areas. The pages of those
  areas were closed, but Dashboard, History, Recommendations, Reports and other shared answers still told their scores,
  improvements and runs.
- **Now** (`wmm/agent/areas.py`): one rule for every shared answer, applied by the agent and not by the page. Scores,
  improvements, runs and their logs, exports, metrics, goals, changes, Boost, the periodic report on screen, the summary PDF and
  the numbers of this PC among the PCs follow the role. The log of a run of a hidden area answers 404, as if it were not there;
  asking for a hidden area answers 403. An API token follows the role of who made it.
- The overall health is the average of the areas the role sees. The answers carry `partial: true` and the pages say "You see
  only the areas your role allows."; they no longer say that the whole PC is in order to someone who sees only a part of it.
- **The roles that come with the console see what they saw before.** The Auditor has no page of an area, but reads the results
  of all of them; a copy of the Auditor follows the permissions of the copy.
- Not filtered: the pages of the phone, of the central server and of the other PCs, which use the key of a PC and not a role;
  approvals and incidents.
- In Italian too: the pages of the categories (Health, Optimize...), the names in the goals of the Dashboard and some titles of the
  reports.
- Tests: `tests/test_v2281.py`, and `tests/e2e/roles_check.js` in the browser with three roles.

## 2.28.0 — 2026-12-28

**Twenty agents with a name, and you can talk with them.**

- **The team** (`wmm/agent/agents/roster.py`): twenty agents, each with a name, a part of the PC and its playbook in
  `wmm/data/playbooks/`. Every tool of the catalogue belongs to one of them: it proposes it, does it only when asked, or uses
  it to check. The choices made for the three agents of 2.27 go to those who took over their work.
- **Chat** (`chat.py`, `words.py`, `routes228.py`, `team228.js`): with one agent or with the whole team, and then whoever knows
  about it answers. An agent looks at its area, runs the checks that only read, and hands in cards with Do it and No. "Check
  the disks every week" becomes a task. Conversations are private to each person.
- **Models** (`models.py`, `talk.py`): Ollama, LM Studio, llama.cpp or LocalAI, Jan and GPT4All are found on this PC; Claude,
  OpenAI, Gemini, Mistral, Groq, OpenRouter and any server that speaks like OpenAI work with their key. One for all, or a
  different one for an agent. A model picks among a few moves, written as a line of JSON, so that a small one is enough; what
  it cannot do stays forbidden whatever it writes. When it fails, the playbook answers.
- **Without a model** the agents understand the common questions and orders in Italian and in English from the words of the
  tools, the known problems and the error codes. A question that wants a figure ("how much space is left?") gets it at once,
  without reading the whole area first.
- **Doubts** (`research.py`): first the notes, then Microsoft Learn and Super User. The answer shows its source and goes to the
  notes, which all the agents read: those of a conversation only for the person who was talking, those of a round for everybody.
  Without internet the question waits and is tried again once a day, for five days. Notes
  last 180 days.
- **What leaves the PC** (`scrub.py`): names of the people and of the PC, folders, networks, addresses, e-mails, serial numbers and
  keys are taken out of what goes to a model outside and to the two sites. A model that Ollama lists here but runs on its own
  servers counts as outside. At most 200 requests a day, a number that can be changed.
- **With accounts on** an agent reads, scans and shows only what the role of the person allows, also among the proposals and the
  notes that are of everybody; a task runs with the rights that person
  has at that moment (and only when they could sign in), and an API token has its own conversations and cannot leave tasks. An action done at once from a
  conversation goes to the audit log.
- **What an agent does alone** is decided by the supervisor and by the person, as before: eleven actions of the whole catalogue.
- Settings › Connections: two switches, for the models outside this PC and for the searches.

## 2.27.0 — 2026-12-28

**The first agents: they look, propose, and do alone only the safe things you allow.**

- **Agents** (`wmm/agent/agents/`, `routes227.py`, `pages/agents.js`), off until somebody turns them on. One for Storage, one
  for Network, one for Security, each with its playbook (`wmm/data/playbooks/*.json`): when an action helps, what you gain,
  what you may notice, when it is better to wait, how to go back, how often. An action that is missing from a playbook, or a
  fact that cannot be read, never becomes a proposal.
- **Two layers above them.** The coordinator puts the proposals of all the agents in one order, drops what another one
  already covers or contradicts, and keeps a round short. The supervisor decides what may start alone, and looks again right
  before each action: only actions that are safe in the catalogue, can be put back or only delete what Windows makes again,
  last little, and have a check that judges them. Nine actions of these three areas pass. Everything else asks.
- **After each action** the check says whether it helped. Worse than before: it is undone and from then on it asks. Two bad
  results in a row: the agent stops and sends an alert.
- A round runs once a day while nobody uses the PC, after an alert of its area, or with **Look now**. It waits during a call, a
  program on the whole screen, on battery, while Windows Update works and outside the maintenance window.
- A no lasts thirty days. Taking back what an agent did counts as a no.
- Roles: who may see the page and who may turn the agents on are two permissions; an agent never does alone what the person
  who allows it could not run. Of an area that the role does not show, the page tells nothing: no proposals, no results.
- **Shortcut on the desktop** at the end of every installation, also from the folder and with Fix automatically. The setup
  still lets you say no; a shortcut that was deleted does not come back with an update.
- **Italian**: every reason of a recommendation that carries a figure has its translation, and a test fills in each of them.
  The page no longer translates its own translations ("Date" became "Data", then "Dati").
- Defender says 4294967295 days for a scan that was never done: it is now read as "never".
- The activity log sent to the event log of Windows (Settings › Integrations) really gets there: the handle was cut to 32 bits,
  Windows refused it and the error was swallowed.
- The job `setup` on GitHub lets the agents clean, propose, change and undo on a real Windows (`tests/setup/try_agents.py`).

## 2.26.0 — 2026-12-27

**The language at the first start, and a setup that takes care of everything.**

- **Language** (`language226.js`, `routes226.py`): the first page asks English or Italian, with the language of Windows
  already selected. The answer is the language of this PC: pages, phone, alerts, scheduled report, icon next to the clock and
  new users follow it, unless they have a language of their own. Settings › App › Language of this PC changes it.
- **Setup** (`packaging/WindowsMaintenanceManager.iss`, `wmm/setup.py`), in English and Italian. It lists what the PC needs,
  finds a Python installed for all users or downloads it from python.org, tries the new version aside, closes the open
  console, installs, mends the scheduled tasks and opens the console. A maintenance in progress, a Python that cannot be
  installed or a version that does not work here stop it before anything changes. The language chosen in it is the one of
  the console.
- **Every start** (`start_wmm.bat`, `wmm/prepare.ps1`): when the recorded Python no longer works it looks for another one, or
  installs it. The installer runs only with the checksum written in the program and the signature of the Python Software
  Foundation. The installed copy then registers again the tasks that point to a Python or a folder that is gone, only when
  standard users can change neither.
- A second start shows the console that is already open. When another program holds the port, the console takes a free one;
  the check after an update still waits for its own port.
- The shortcuts have an icon (`wmm/wmm.ico`, drawn by `tools/make_icon.py`) and no black window. A hidden start that cannot
  go on says why in a message.
- **Uninstallation** ends the consoles and removes tasks, firewall rules, decoy files and shortcuts. History and settings
  stay unless you say otherwise; Python stays too.
- **Safer tasks**: the file with the definition of a task is held and read again while Task Scheduler reads it, for the
  schedules, the start at sign-in, the scripts and the background agent. A console that is already open is recognised by its
  process, written in the protected folder, not by what answers on the port.
- A new job on GitHub removes Python from a Windows, then installs, starts, updates, repairs and uninstalls for real
  (`tests/setup/try_setup.ps1`).

## 2.25.1 — 2026-12-26

**The cards of a page, fixed: they move and resize without breaking it.**

- **What happened**: in 2.25.0 the height of a card was measured and written back into the grid. A card that fills its place
  (the first two of the Dashboard) grew at every pass, thousands of pixels in a few seconds, and the log of the page filled
  with "ResizeObserver loop completed with undelivered notifications". The cards also changed place under the pointer while
  you dragged, and the ones beside a tall card were stretched.
- **Now** (`cards225.js`, written again): a page is made of rows, columns and cards. The browser gives the rows their height,
  which never comes back into the calculation. While you drag the page stands still: a blue line shows where the card goes, a
  frame shows the new size, and the change is made when you let go. Esc leaves everything as it was. The cards you do not
  move stay as they are.
- A page read again while a card is in the air (the Dashboard does it every minute) no longer leaves the drag hanging.
- The arrangements made with 2.25.0 are kept. On a narrow window the rows do what the grids of the pages do by themselves,
  and a card goes where the line is on the page as you see it. When the line is out of sight, nothing moves.
- That notice of the browser stays in the list of errors, without a red message: the browser only puts off a measure.
- An error of the agent that ends with its code, like "(HTTP 409)", is translated too.
- `tests/e2e/everyone_check.js arrange` and `narrow` move a card on every page and tab with the effects on, and fail if
  something moves before the button is let go, if the card is not where the line was, if something covers something else, goes
  out of the page, goes on growing or writes an error in the log.

## 2.25.0 — 2026-12-26

**For everyone: simple words, cards you arrange, the whole console with the keyboard and on a phone.**

- **Simple words** (`words225.js`): about 180 tools with a technical name have a plain one, in English and in Italian, on
  every page, in the history and in the report on screen. The technical name shows with the pointer or the keyboard on the
  tool and in its details; the search finds both. Settings › Appearance › Show technical names brings them back.
- **Cards you arrange** (`cards225.js`): drag the handle of a card to move it, its corner to resize it; with the keyboard,
  arrows move it and Shift with the arrows changes its size. Each page keeps its own arrangement in this browser, and
  "Put them back" undoes it. On a phone the cards stay one under the other.
- **Keyboard and screen reader** (`access225.js`): dialogs keep the focus inside and give it back, arrows move among tabs
  and choices, the focus survives a page that is read again, what changes is announced. Every control has a name, and texts
  have enough contrast in both themes.
- **Phone and tablet**: every page fits 375 and 820 pixels. The menu opens over the page, wide tables become lists, the
  buttons used less fold under one.
- **The console from the phone** (`phone.html`): a page for each area with its improvements, all the safe tools with a
  search, the scan of an area, what is running with the time left, what ran. It asks for the reason of a change when the
  rules of this PC want one (it is written in the audit log), and the names of the accounts never leave the PC.
- A PC that wants a reason for every change refuses the changes asked by another console, which cannot give one. The phone
  does not receive the address of the proxy nor the lines of the hosts file.
- The working copy of the Windows database that says who used the camera and the microphone (2.22) is now made in a folder
  that is closed from the first moment; when it cannot be closed, nothing is copied.
- `tests/e2e/everyone_check.js` opens every page and tab in a real browser and fails on a control without a name, a weak
  color in either theme, something out of the screen on a phone or a tablet.

## 2.24.0 — 2026-12-26

**Finding the way: a shorter menu, one search for everything, two pages side by side, an icon next to the clock.**

- **Search** (Ctrl K or /, `search224.js`): pages and their tabs, tools, each single setting, programs of this PC, answers of
  the guide and technical words. It looks in the language of the console, knows everyday words ("my PC is slow", "noise"),
  singular and plural, and forgives one wrong letter; what is closest comes first. A setting chosen here is pointed at on
  its page. The lists of tabs and settings (`search_index.js`) are compared with the real pages by a browser test.
- **Icon next to the clock** (`wmm/agent/tray.py`, standard library only): its color is the health of the PC, blue while
  something is running, with the time left. Its menu starts the quick tune-up (safe tools only), checks the whole PC, turns
  on a profile, opens the page that says why the PC is slow, stops the console after a question. With the accounts turned
  on it only opens the console. Hide it in Settings › Start-up.
- **What is running** is in a line at the bottom of every page: maintenance, checks, programs being removed or installed, a
  folder being moved, the stress test. The time left comes from how long the same tools took on this PC (`/activity`,
  `progress`).
- **Menu**: the pages opened rarely wait under More, at the end; you choose which ones.
- **Two pages side by side**: the button with two columns, or Ctrl+Enter on a result of the search. The width is remembered.
- **Pages that come at once** (`loading224.js`): a page seen before is on screen immediately, still, while Windows gives the
  new data, and the reader keeps the place. The first time there are grey blocks in the shape the page had, and after some
  seconds the reason of the wait.

## 2.23.0 — 2026-12-26

**Support: printers, tests of the devices, time of use, a USB drive for emergencies.**

- **Printers** (Hardware, `wmm/agent/printers.py`): what each printer needs in plain words (paper, ink, a door open, not
  reachable), the documents in its queue, pause, resume, cancel, print again, empty, a test page, the default one, removal.
  The default printer and a network printer that was removed can be put back with Undo. The names of the documents are
  shown only to who may manage the queue, and are never written in History.
- **Try the devices** (Hardware, `devtest223.js`): screen, keyboard, speakers, microphone, webcam, mouse and touch. Sound and
  pictures stay in the page; what you answer is kept in the browser, to copy it when you sell the PC or ask for a repair.
- **Time of use** (Performance, `usage.py`): how long each person uses this PC and with which programs. Off until somebody
  turns it on; it keeps the names of the programs for 90 days, never the title of a window or a web address. Next to it,
  what Windows already knows: the time in front of each program and when the PC was on.
- **Rescue drive** (Disks & integrity, `rescue.py`): the program of Windows makes the USB drive; the console says whether it
  is ready and adds a menu for the command prompt of the recovery (check the disk, repair the start, take away an update,
  save the files), with the drivers of the network and of the disks. New tool: turn the recovery environment back on.

## 2.22.0 — 2026-12-26

**Privacy, programs and updates: who uses the webcam, several programs at once, a new PC.**

- **Privacy** (Security, `wmm/agent/consent.py`): who used the webcam, the microphone and the location in the last 30 days,
  how long and whether it is going on now; the permissions of the Store apps on one page, with a block for everyone on the
  PC that can be undone. **Was my password stolen?** (`pwned.py`): the page sends five characters of the fingerprint to Have
  I Been Pwned, never the password; it follows the switch of the connections in Settings.
- **Quarantine** (`quarantine.py`) for the programs of Suspicious programs: closed, scrambled in a folder only
  administrators open, and put back with Undo or from the list. Refused for the files of Windows and for a file that is not
  the one that was checked.
- **Several programs at once** (Applications, `bulk.py`): tick them, they are removed one after the other after one restore
  point, and what they leave behind is listed at the end. **New PC**: six groups of programs installed with winget, and a
  file with a password (`pcmove.py`) that brings programs, Wi-Fi, network printers and folders, preferences of Windows and
  the settings of this console. Whoever opens the file chooses what to bring; what is not in the known list is ignored.
- **Installed updates** (Updates, `winupdates.py`): removes the one that broke something, after a restore point, and pauses
  the next ones for 7, 14 or 35 days. **Copy of the drivers** (`driverstore.py`): keeps the ones that did not come with
  Windows, on this PC or on a USB drive, and puts back only those you choose.
- The apps of the Store have the name of the Start menu, also in the traffic of each program.

## 2.21.0 — 2026-12-26

**The network of the house: who uses the internet, where the delay starts, the other PCs.**

- **Programs** (Network, `wmm/agent/traffic.py`): what each program received and sent in a day, a week or a month, from the
  figures Windows already keeps, and right now. **No internet for one program** (`netblock.py`): two rules of Windows
  Firewall, refused for the programs of Windows and for this console, with Undo, and a warning when the firewall is off.
- **Connection** (`netpath.py`): the way to a site, router by router, in about six seconds; it says whether the delay or the
  loss starts at home, at the provider or far away. **Encrypted DNS** (`doh.py`, Windows 11): Cloudflare, Quad9 or Google,
  tried before the change and checked after it; when the names no longer resolve, everything goes back.
- **At home**: the speed between two PCs (`lanspeed.py`), with a code of eight figures, a port open for ten minutes to the
  local network only, and what holds it back; **Wake on LAN** (`wake.py`), for another PC and for this one; the **Wi-Fi as a
  QR code** (`wifiqr.py`), on the screen or on paper. Who showed a password stays in the audit log.
- Changing page while the one before is still loading no longer brings the old one back.

## 2.20.0 — 2026-12-26

**Faster and roomier: what slowed the PC, one-click profiles, move and find files.**

- **Slowdowns** (Performance): "what happened at 15:32?". A sample every ten seconds, one row a minute, seven days, in
  `dati/recorder.db` on this PC only (`wmm/agent/recorder.py`). The day as a chart, the slow moments with the program behind
  each one, a switch and a button to delete everything. **Electricity**: kWh and euro in a month, declared as an estimate.
- **Profiles** (`wmm/agent/profiles.py`): Game, Work and Quiet, by hand or when a program opens. Every change goes through the
  undo journal, so the end of a profile puts everything back, also after a restart of the console. No program is closed and
  no service is stopped.
- **Speed tests**: the PC in points (`speed.py`), with the difference from the measure before, also around Boost; why a game
  stutters (`frames.py`, with PresentMon by Intel, installed on request by winget); a stress test (`stress.py`) that stops at
  the temperature limit, at the first wrong calculation, when temperatures can no longer be read or when the page is closed.
- **Move to another disk** (Storage, `mover.py`): copy, compare, replace with a link, and only then delete the original. The
  same path keeps working. Move back undoes it. Internal NTFS disks only.
- **Find files** (Storage): the whole disk by name from the file table when the console runs as administrator, else from
  Windows Search (`filesearch.py`); which program keeps a file locked, with the Restart Manager of Windows (`locks.py`); the
  earlier versions of a file, or the files that are gone from a folder, from the restore points (`shadows.py`).
- The text of the red buttons was red on red since 2.12: it is readable again.

## 2.19.0 — 2026-12-26

**Clearer: what to do now, in your language.**

- **To do now**, at the top of the dashboard (`wmm/agent/nextstep.py`): one thing, one button. In order: Windows waits for a
  restart, C: almost full, antivirus or firewall off, a check older than two weeks, then the most useful improvement. The
  restart and the free space are read at that moment, not from the last scan. **Later** hides the card until tomorrow.
- **Boost** is next to it; the ten checks open on request.
- **Since your last visit**: tools that ran by themselves, space freed, failures, programs installed or updated, areas that
  changed (`GET /plus/changes?since=`).
- **Undo in the message** after a change: startup items, services, registry values, process priority, and every tool that
  changed values it can put back. The same undo stays in History.
- With accounts on, undoing a change needs the permission to make it, besides "Undo the changes of a run"; the news show
  programs and runs only to who may open those pages.
- **The outcome in one sentence** in the message, in Activity and in History.
- **Glossary**: more than 40 technical words are underlined with dots; resting on one, or tapping it, explains it. The full
  list is in the command palette and in every page guide. Settings › Appearance turns it off.
- **Automatic check**: areas not checked for a week are scanned one at a time, only when the console runs as administrator
  and only after the first scan. Settings › Behaviour changes the days or turns it off.
- Dates, times and decimals follow the language of the console, not the one of the browser. The Italian check of the tests
  now fails on short texts too, and on a date in the wrong language.
- The top bar gives up its extras (labels, live values) before it cuts the title.

## 2.18.0 — 2026-12-26

**An update of the console that cannot leave it broken** (`wmm/swap.py`).

- **Update now** (Settings › This agent): downloads the version, checks its SHA-256, loads it with the Python of this PC,
  then the console closes, the databases are copied, the program is replaced and the new version starts on the same port.
  The page stays connected: the new console has a new key, and the page uses it only after the console has proved to
  know it (`GET /agent/proof`), so a program that takes the port in the meantime gets nothing.
- **It must answer.** If the new version closes, stays silent or is not the announced one, the previous program and its
  databases come back, the old version starts again and the console says why.
- **Go back to version …** returns to the version before, also days later.
- The program is replaced with two renames, so it is never half copied, even if the power goes off: `start_wmm.bat` and
  `--install` use the same way (before, the old files were deleted first).
- The background agent is started again from its task, as SYSTEM; an update waits for runs and schedules to end.
- **Releases**: `release.yml` can be started by hand (Actions › Release) or by itself when a new version reaches `main` with
  the repository variable `AUTO_RELEASE` set to `true`. No release had ever been published.
- Installing over an existing copy no longer resets the permissions of `dati\tls`, the folder with the private key of the
  HTTPS certificate (every start puts them back where an earlier version had removed them). If other people use this PC
  and phone or central server access was on, make a new certificate from Settings: phones and PCs then connect again.
- The folder of the private key is restricted before the key is written, also when the console runs in the background (as
  SYSTEM the command failed without a word), the permissions are read back, and without them no key is written.
- A console started hidden no longer writes the link with its key in `wmm-console.log`.
- The console listens on its port exclusively: before, Windows let another program share it.
- API: `GET /update/status`, `POST /update/back`, `GET /agent/proof`.

## 2.17.0 — 2026-12-26

**Boost, programs that can be closed, and services that ask first.**

- **Boost** (dashboard, `wmm/agent/boost.py`): ten checks on what slows a PC down. Each one reads the state of the PC and
  proposes a fix only when something is not right; what cannot be read is "unknown".

  | Check | What it looks at |
  |---|---|
  | Programs not in use | processes without a window (below) |
  | Useless services | the service analysis |
  | Start of Windows | non-essential programs that start with Windows (never ticked: the user decides) |
  | Space on the system disk | free space and temporary files |
  | TRIM | whether the SSD receives it |
  | Processor speed | power plan and its processor limit |
  | Game recording | Game DVR and background capture |
  | Edge | preload at sign-in and background mode |
  | Uploads | updates sent to other PCs on the internet |
  | Page file | missing or fixed size |

  **Boost now** runs the ticked fixes as normal actions (confirmation, restore point, History) and the card then shows
  processes, free memory, free disk and startup programs before and after.
- **Task Manager › Can be closed** (`wmm/agent/process_audit.py`): programs are judged with their whole family (who started
  them, what they started, any window). Low impact: Widgets, Game Bar, Edge kept in memory without a window. Everything
  else (updaters, helpers, makers' utilities, launchers, chat and music near the clock, browsers without a window, console
  tools left behind, programs that do not respond) needs a confirmation. New tool `performance.close_unused` closes only
  the low-impact ones.
- **Services** (`wmm/agent/service_audit.py`):
  - two levels of impact. Low: Windows services known by name. High: updaters, helpers, makers' utilities, remote control,
    other makers' telemetry, heavy services and anything another active service needs. High-impact services are confirmed
    **one by one**; `apply()` and the API refuse otherwise, and the action and the schedules only list them;
  - each says what you lose, what needs it, its processor use, and whether its program has an update task. Tasks hidden for
    lack of administrator rights are "not known";
  - services that came back after a change are marked (Google Updater changes name at every version);
  - as SYSTEM (schedules) Windows shows no apps: the Xbox and phone services are no longer taken for unused;
  - after a change the start type is read back, and what did not change is reported.
- **Fixed**:
  - on a Windows in Italian (`TIPO_AVVIO`, `STATO`) every service looked missing and nothing was turned off;
  - *Restore modified services* failed for ever on services that no longer exist;
  - live tables went back to the top at every refresh.
- API: `GET /boost`, `GET /processes/audit`, `POST /processes/audit/end`; `POST /services/audit/apply` wants `confirmed`.

## 2.16.0 — 2026-11-29

**Remote desktop through the central server** (`wmm/agent/central.py`).

- New job `remote_desktop` (protocol v2), only with the level *everything*: the PC connects out to the relay of the
  central server of Linux Maintenance Manager (TLS, pinned certificate, one-time token) and joins its own Remote
  Desktop on 127.0.0.1:3389 to it, at most 4 hours. Works behind NAT; nothing new listens on the network.
- Only when Remote Desktop is already on in Windows: WMM never turns it on, and the person signs in with a Windows
  account of this PC.

## 2.15.0 — 2026-11-28

**Central server: protocol v2** (`wmm/agent/central.py`), so one central server, the one of Linux Maintenance
Manager, manages Windows PCs and Linux machines together.

- The PC sends the version of the protocol it speaks (`protocol: 2`) and its system. The central server of WMM ignores
  both and keeps working as before; the one of LMM answers with the version both speak.
- New job `settings`, only with the level *everything*: the centre may set the maintenance window, the high-risk
  block, the reason, the confirmation with the PC name, approvals, automatic rollback, data retention, the
  organisation name and offline mode. Each value is checked as if typed in Settings; other keys are refused.
- Jobs of a kind this PC does not know are refused with the reason.

## 2.14.0 — 2026-11-09

**Services: an analysis of this PC instead of a fixed list** (`wmm/agent/service_audit.py`).

- **Disable unnecessary services** used to switch off a list of names written on one PC (three of them existed only
  there: Aorus, Asus, Razer). It now reads every service of the PC it runs on, with its maker (from its program file),
  its folder, its start type, its state and its memory, and what the PC has: real printers, Bluetooth adapter,
  fingerprint or face reader, smart card reader, scanner, the Xbox app, Phone Link, company management (domain or MDM),
  SSD.
- **Turned off** (ticked in the page, applied by the action):
  - Microsoft telemetry and features nobody uses (DiagTrack, retail demo, offline maps, fax, media sharing, wallet);
  - updaters of other programs left running all day (Google, Adobe, Edge...): set to **Manual**, the programs still
    update through their scheduled tasks;
  - risky services: Remote Registry, Telnet, SNMP, Routing and Remote Access, WinRM always listening on a home PC;
  - services for hardware or apps the PC does not have (Bluetooth, fingerprint reader, smart cards, scanner, Xbox app,
    Phone Link);
  - telemetry and crash reporters of other makers, hardware makers included.
- **To review** (shown, not ticked): remote-control tools always on (TeamViewer, AnyDesk...), programs that run from
  folders anyone can write to, services taking 150 MB or more from the start, the print spooler without printers,
  SysMain on an SSD.
- **Never proposed**: the protected services, antivirus and security software, drivers and hardware tools, backup and
  sync, licences, VPNs, virtual machines, databases, anti-cheat. On company PCs updaters and remote management are left
  to IT.
- Services shows the analysis with the reason for each service, its memory and the start type now and after, with
  **Analyse again** and **Apply selected** (restore point first). Every change goes through the service backup.
- API: `GET /services/audit`, `POST /services/audit/apply` (only names the analysis proposes, 400 otherwise).

## 2.13.0 — 2026-11-07

**Backups in Storage.** Storage has a new **Backup** tab. A backup saves the folders you choose (with names to skip, such as `*.tmp`
or `node_modules`) to another disk or a NAS share, in a folder named after the PC, in one of three ways:

- **Copy**: new and changed files are copied; nothing is ever deleted at the destination.
- **Mirror**: the destination becomes an exact copy, deletions included.
- **Dated archives**: every run makes a zip with a manifest; the oldest beyond the number to keep are removed. Archives can be encrypted
  with a password (PBKDF2-SHA256, a keystream per block and an HMAC-SHA256 seal checked before anything is read). The password is kept
  with DPAPI for the machine, so scheduled runs can use it.

Every backup can run now, be tried without writing anything, be checked (archives are read back and their CRC verified; copies are
compared file by file) and be measured against the free space at the destination. Versions of an archive can be browsed, checked,
deleted and restored: every file or the selected ones, into a new folder or back to their place, keeping or replacing the files that are
there. The tool **Run the backups that are due** runs the daily and weekly ones: schedule it every hour or when the PC is idle. The space
analysis cards of 2.12 now have their own **Space analysis** tab.

API: `/api/v1/backups` (list, create, change, delete, run, history, estimate, versions, files, restore, verify). Reading needs
`view.storage`; running and deleting a backup `run.storage.safe`; creating and changing one, restoring into a new folder and deleting a
version `run.storage.moderate`; replacing files or restoring them in their place `run.storage.high`. Windows, the programs, ProgramData
and the data of this app are refused as source, destination and restore folder, because the agent has more rights than the console user.

## 2.12.1 — 2026-11-06

**A clearer Settings page.** Every setting is now a row, with its name and explanation on the left and the control on the right, and
switches replace the checkboxes. Appearance is split into Language and theme, Text and layout, Accessibility, Top bar and menu; Behaviour
into Start and refresh, Messages and confirmations, Navigation and tables. Every section opens with its title and description. The side
menu shows one line per section and scrolls by itself. Missing Italian for some section names added.

## 2.12.0 — 2026-11-05

**Settings reorganized, a refreshed console and thirty everyday features.**

Settings: six groups (Personal, Alerts, Maintenance, Security and access, Organization and integrations, System and data) instead of a list of
twenty sections, clearer names, an **Overview** that opens first with the state of accounts, alerts, installation, risky tools, encryption,
updates, backup and automation, and Simple mode.

Console: a calmer look (depth, type, tables with sticky headers, visible focus), **pinned and recent pages** at the top of the menu, and tables
that select rows with **bulk actions**, choose their **columns** and save **views** (search, filters and sort).

The thirty features (planned as a list of 100, the 30 most useful chosen):

1. **Why is the PC slow right now** (Performance): processor, memory, disk, uptime, power plan and background work in plain words, with the tools that help.
2. **When the disk will be full** (Storage): forecast from the scans of the last 90 days.
3. **Folder map** (Storage): a treemap of the user folder, click to go inside.
4. **Duplicate files** with selection and move to the Recycle Bin.
5. **Forgotten files**: larger than 100 MB, untouched for a year.
6. **Installed recently** (Applications): 7, 30 or 90 days.
7. **Saved views and column choice** in every named table.
8. **Nightly winget update with exceptions** (`updates.winget_nightly`).
9. **Browser extensions: what they can do** (Security): Chrome, Edge and Brave rated by their permissions.
10. **Access review** (Users): never or long not signed in, administrators without two-step verification, tokens about to expire.
11. **BitLocker and the recovery key** (Security): whether drive C: is encrypted, whether a recovery key exists and where to keep it.
12. **Listening ports explained** (Security): what each one is, who can reach it, how risky it is.
13. **End of support of this Windows** (Updates): the date of the installed version.
14. **Calendar of the updates** (Updates): month by month, with the failed ones.
15. **Internet does not work? Check step by step** (Network): adapter, address, router, DNS, internet, HTTPS; stops at the first failure with the tools that fix it.
16. **Temporary roles** (Users): a role for hours or days, the previous one comes back by itself.
17. **Simple mode**: the menu shows the everyday pages.
18. **Inventory label with QR code** (Hardware): a QR encoder in pure Python, checked against a reference encoder.
19. **Copy of your files** to another disk or a NAS (`storage.user_backup`, Settings › Backup of your files).
20. **Rules "when this happens, run a tool"** (Settings › Automation): alert events start safe tools, at most once every 30 minutes.
21. **Schedules when the PC is idle**.
22. **Diagnostic package** (Support): one zip, secrets removed.
23. **Custom reports**: choose the sections to include.
24. **Campaigns** on the central server: a job for many PCs with a deadline and progress.
25. **PCs that need attention first** (Company centre).
26. **What changed since yesterday** (Dashboard).
27. **Goals** with the alert "A goal of this PC is not met".
28. **Pinned and recent pages** in the menu.
29. **Selection and bulk actions** in tables.
30. **"Why?"** on every recommendation: what was found, why it matters, what the fix does, risk, time, how to undo it.

Four ideas of the list already existed (battery forecast, unused programs, DNS speed test, connection log) and were replaced by 7, 10, 16
and 17. README rewritten: what WMM is, who it is for and everything it does.

## 2.11.0 — 2026-11-05

**Several clients, server backup and move, and a sturdier project.** Ten improvements:

1. **Reliable tests, protected main**: the race that made a job test fail now and then is fixed (the agent is released before the job
   is marked finished); the main branch accepts only changes whose `tests` check is green.
2. **Browser tests of the critical flows** (`tests/e2e/flows_check.js`): a viewer signs in and sees only what the role allows, a help-desk
   user gets an approval request instead of a run, the administrator approves it and finds users and clients. They run on GitHub too.
3. **Permission matrix** (`tests/test_v211.py`): every route is called without a session, with a role without permissions and with a role
   that has every permission but the ones the route needs; all must be refused before the route runs.
4. **Cleaner code**: `features.py` split in its agent half and its routes (`routes_features.py`); ruff (errors, undefined names, unused
   imports) and mypy with a ratchet (`tools/typecheck.py`: no file may get more type errors) run on GitHub.
5. **The MSI from GitHub**: every release builds `WindowsMaintenanceManager-<version>.msi` with WiX, signs it with the same certificate as
   the setup when the secrets are set, and lists it in `SHA256SUMS.txt`; every change builds it once as a check. A copy installed with the
   MSI updates itself with the MSI (checksum, and signature when present).
6. **Versioned database migrations** (`wmm/agent/migrations.py`): `wmm.db`, `accounts.db` and `central.db` carry their version; before an
   upgrade a copy goes to `dati\db-backups` (last 5 kept), the steps run in one transaction, a database from a newer version is left alone.
   Versions and copies in Settings › Data.
7. **Complete Italian**: a browser check reads every page and tab in Italian and fails on English sentences written by the app (Windows data
   such as service descriptions stays as it is); more than 100 phrases and 25 rules for text with numbers added.
8. **Documentation**: `docs/manuale-amministratore.md` (enterprise installation, MSI, roles, Entra ID step by step, central server, clients,
   move, migrations), `docs/guida-utente.md`, `docs/api.md` and `docs/openapi.json` generated from the routes (`tools/build_docs.py`, also at
   `/api/v1/openapi.json`; the tests fail when it is out of date).
9. **Clients on the central server** (MSP): every PC and enrollment code belongs to a client; a technician limited to some clients sees and
   manages only their PCs, jobs, inventory and exports; what all clients share (server settings, groups, catalog, rings, backup) stays with the
   provider's staff. Company centre › Clients.
10. **Backup and move of the central server** (`wmm/agent/centralmove.py`): one `.wmmcentral` file encrypted with a password (PBKDF2-SHA256
    300 000 rounds, HMAC-SHA256 keystream and seal) with the database and the server certificate; the secrets of the PCs are encrypted again
    for the new PC. A "move to a new address" job sends the PCs to the new server, which they accept because the certificate is the same: no
    PC enrolls again. Company centre › Backup and move.

## 2.10.0 — 2026-11-05

**Company centre: central server, company sign-in, approvals and compliance.** Twenty features:

1. **Central server** (`wmm/agent/central.py`): agents contact the server over HTTPS (pinned self-signed certificate), enroll with a one-time
   code whose secret never travels, sign every request (HMAC-SHA256, time, nonce), send summary, inventory and compliance, and run queued jobs
   (tools, winget, update ring, baseline, inventory) within the level chosen on that PC (reports, safe fixes, everything).
2. **Groups** of PCs: tags, update ring per group, jobs to a group.
3. **Inventory and assets**: hardware (model, serial, BIOS, CPU, RAM, disks, network) and programs of every PC, software search across PCs,
   asset tag, owner, location, purchase, warranty, licenses, CSV export.
4. **Software deployment** (`deploy.py`): a company catalog of winget IDs, install, update or remove on this PC or on groups.
5. **Windows Update rings** (`updatepolicy.py`): deferral of quality and feature updates, target version, pause, active hours through the
   Windows Update for Business policies; update compliance report.
6. **Company sign-in** (`sso.py`): Entra ID or any OpenID Connect provider (authorization code with PKCE; ID token checked for issuer,
   audience, expiry and nonce), Windows and Active Directory accounts (LogonUserW), roles from groups; identities linked by subject, never by name.
7. **HTTPS on the local network** (`tlsutil.py`): RSA 2048 self-signed certificate made in pure Python, used by the phone console, the PC
   sharing and the central server; clients pin its fingerprint.
8. **Approval by a second person** (`governance.py`): moderate and/or high-risk runs become requests; another user with approvals.decide
   approves (the run starts) or rejects; 24-hour expiry.
9. **Tamper-evident audit log**: every entry chained by SHA-256, verification in Settings, forwarding to syslog (RFC 5424, UDP/TCP) and the
   Windows Application log.
10. **Compliance baselines** (`baselines.py`): built-in Security baseline and Business workstation from the 82 read-only checks, custom
    baselines, percentage, fix what fails (also from the central server).
11. **Ransomware protection** (`canary.py`): Controlled Folder Access (on, audit, off) with blocked programs, hidden decoy files and a
    scheduled check that alerts at once.
12. **Encrypted data files** (`securestore.py`): DPAPI machine scope for the JSON data files, transparent reads, conversion both ways.
13. **Background agent** (`service.py`): a Task Scheduler task as SYSTEM from boot with restart on failure (`wmm.py --background`).
14. **Automatic undo**: a fix whose check says "worse" is put back at once, with an alert.
15. **MSI package** (`packaging/wmm.wxs`, `tools/build_msi.ps1`): per-machine, silent install with `CONFIG=` (configuration backup and
    central enrollment code) and `BACKGROUND=1`; `wmm.py --apply-config` and `--install-background`.
16. **Tests on GitHub** (`.github/workflows/tests.yml`): unit and API tests, JavaScript syntax and dictionaries on Windows at every change.
17. **Tickets** (`tickets.py`): Jira, ServiceNow, GLPI or generic JSON, per alert.
18. **Incidents and escalation** (`incidents.py`): every alert becomes an incident to take and close; escalation to channels and roles.
19. **API tokens and PowerShell** (`tools/WMM.psm1`): scoped tokens (never more than the user), Bearer authentication from this PC only.
20. **Executive report** (`pdfreport.py`): a PDF built without extra packages, for this PC or every PC of the central server.

## 2.9.0 — 2026-11-05

**Accounts, roles and permissions, and much richer settings.**

### Users and roles (40 functions, page `#/users`, `wmm/agent/accounts.py`, `wmm/server/accounts_api.py`)

Users: 1 list with search, 2 filter by role, 3 filter by state, 4 create (own or temporary password), 5 edit, 6 delete, 7 copy (role, access
hours, expiry, language, new temporary password), 8 enable / disable, 9 temporary password, 10 force a new password at the next sign-in,
11 unlock after wrong passwords, 12 reset two-step verification, 13 sign out everywhere, 14 access hours per weekday (also across midnight),
15 account expiry, 16 alert contacts (e-mail, Telegram) per user, 17 language per user, 18 notes, 19 details with open sessions,
20 sign-in history, 21 activity from the audit log, 22 bulk enable / disable / role / unlock / expiry / sign out / delete, 23 CSV export,
24 CSV import with temporary passwords. Roles: 25 list with members count, 26 create from a template or another role, 27 edit,
28 permission matrix of pages (what the role sees), 29 tools per area and risk (report, safe, moderate, high), 30 capabilities (schedules,
scripts, registry, processes, services, apps, other PCs, phone, assistant, alerts, settings, backup, users, roles, sessions, audit),
31 copy, 32 compare two roles, 33 delete with reassignment of the members, 34 reset a built-in role, 35 export as JSON, 36 import,
37 two-step verification required per role, 38 members of a role, 39 open sessions of everyone with sign-out, 40 audit log with filters,
paging, CSV export and pruning.

Five built-in roles (Administrator, Technician, Operator, Viewer, Auditor); Administrator always has every permission and at least one
active user keeps the right to manage users and roles. Passwords: scrypt hashes, policy, history; sessions: SHA-256 hashes of random
tokens with idle and absolute timeouts; two-step: TOTP (RFC 6238) with the secret encrypted by DPAPI and codes never accepted twice.
Every API route has a permission (`wmm/server/permissions.py`): an unlisted write needs an administrator. Runs are checked tool by tool.

### Settings (40 functions, `wmm/web/js/settings29.js`, `wmm/agent/appsettings.py`)

My account: 1 profile, 2 change password, 3 two-step set-up and removal, 4 my sessions and sign-out of the others, 5 sign out.
Accounts and security: 6 turn accounts on (first administrator) and off, 7 password length and characters, 8 password history,
9 password expiry, 10 lockout after wrong passwords, 11 idle timeout, 12 maximum session length, 13 one session per user,
14 two-step for administrators, 15 audit retention. E-mail, Telegram, webhook: 16 SMTP presets for 10 providers, 17 Telegram bot check,
18 Telegram chat detection, 19 a test per channel, 20 webhook for Teams, Slack, Discord or JSON, 21 channels per alert, 22 repeat interval,
23 quiet hours, 24 alerts in Italian, 25 subject prefix, 26 alerts to the users of chosen roles, 27 history of sent alerts.
App and connections: 28 organization name, 29 PC name in alerts, 30 console port, 31 language of new users, 32 update check at start,
33 proxy with exceptions, 34 offline mode and a switch per service, 35 allowed networks for the phone console and the PC sharing.
Runs and safety: 36 maintenance window for scheduled fixes, 37 lock on high-risk tools, 38 reason or ticket before changes,
39 confirmation with the PC name. Data and backup: 40 retention per kind of data, database check and compaction, backup and restore of
the configuration (no secrets), reset per group, diagnostic file, and who changed the settings.

## 2.8.0 — 2026-11-05

**Blue screens explained, a way back to a good day and the console on your phone.**

- **Blue screens explained** (`wmm/agent/crashes.py`, `integrity.bsod_explained`, `GET /api/v1/integrity/crashes`, Integrity page): the stop
  code and parameters read from the header of each dump in `C:\Windows\Minidump` (`PAGEDU64`/`PAGEDUMP`), plus the bugchecks of the System
  log whose dump was deleted; 26 common codes explained in Italian and English with what to do and the tools that help; the drivers
  installed (UserPnp 20001/20003) in the week before the first crash of each kind are listed as suspects.
- **Who slows the startup** (`wmm/agent/boot.py`, `startup.slow_boot`, `GET /api/v1/startup/boot`, Startup page): Diagnostics-Performance
  events 100-103, boot time trend (earlier against recent half), culprits ranked by seconds lost, matched with the startup entries so they
  can be removed from startup and put back (the existing toggle, recorded in History). Needs administrator rights to read the log.
- **Signs of a coming failure** (`wmm/agent/early_warning.py`, `integrity.early_warning`, `GET /api/v1/integrity/early-warning`): WHEA,
  disk 7/11/51/153, storport resets 129, NTFS 55, Kernel-Power 41 and bugchecks of the last 7 days against the 4 weeks before, plus the
  disk and battery forecasts of the daily trend; new alert `early_warning`.
- **Back to the last good configuration** (`wmm/agent/goodconfig.py`, `/api/v1/security/good-config`, Security page): every check of
  Suspicious changes keeps a dated copy (`dati/drift_snapshots/`, 90 days). A plan compares a day with now; each operation has its exact
  opposite (Run values, startup files moved to quarantine, service start types, tasks disabled, hosts lines, proxy values, antivirus
  exclusions). Only the ticked operations run, after a restore point, in one PowerShell process that receives them as base64 JSON;
  the opposites are kept in `dati/goodconfig_last.json` for "Undo the return". What cannot be rebuilt is listed for a manual check,
  with the undoable fixes run since that day.
- **Suspicious programs** (`wmm/agent/suspicious.py`, `security.suspicious_programs`, `/api/v1/security/suspicious`): running processes,
  Run keys, startup folders (shortcut targets), services and non-Microsoft tasks; Authenticode status, SHA-256, and flags for invalid
  signatures, Windows names outside Windows, temporary/download/public folders, double extensions and encoded scripts at startup.
  Optional VirusTotal lookups of the hashes of flagged files (your key, DPAPI-encrypted; at most 4 a check; cached 7 days).
- **Console from the phone** (`wmm/agent/phone.py`, `wmm/web/phone.html`, `wmm/web/js/phone.js`, PCs page): a second port (default
  8767) that answers only local addresses; a one-time 16-character code (80 bits, 10 minutes) is the secret of the phone, never sent:
  every request is signed with HMAC-SHA256 (SHA-256 implemented in the page, since `crypto.subtle` needs HTTPS), with timestamp,
  nonce and replay protection. Summary, open problems, reports and safe fixes only. Phones can be removed; firewall rule for the local
  subnet only.
- **Several PCs at once** (`fleet.start_batch`, `fleet.batch_status`, `/api/v1/fleet/batch`): the same reports or safe fixes on this PC and
  the chosen PCs in parallel, one table of results and checks; each PC still decides what it accepts.
- **Two real PCs in the tests** (`tests/fleet_peer.py`): the other PC runs in its own Python process with its own data folder, key and
  port; the tests read its summary, run and refuse tools, replay a captured request and run a batch over TCP.
- **Periodic report** (`wmm/agent/digest.py`, `integrity.periodic_report`, Settings › Notifications): the period since the last delivered
  report (at most a month), in Italian or English, with a preview; sent with the alert channels.
- **Assistant** (`wmm/agent/assistant.py`, `/api/v1/assistant`, Toolbox): optional; the official `anthropic` package (installed on request)
  and your own API key (DPAPI). Claude Opus 5.5 with six tools: search problems and tools, guided diagnosis, read-only reports, the PC
  summary and fix proposals that come back as buttons. Fixes are never run by the assistant; report output is treated as data.

## 2.7.0 — 2026-11-05

**Guided diagnosis, your own tools and a console fully in Italian.**

- **Guided diagnosis** (`wmm/agent/diagnose.py`, `POST /api/v1/symptoms/<id>/diagnose`): for every fix of a symptom that has a check,
  the check is read now (read-only, in parallel, each script once) and the fix is marked Needed or Already fine; fixes without a check
  stay as "try if the others do not help". The Toolbox shows it with "Guided diagnosis" and "Run the recommended fixes".
- **More checks and a wider undo**: 22 more explicit checks (82 in all); 30 cleanups are judged by the free space on C: before and
  after (Space freed / Nothing to free). The undo journal (`wmm/agent/undo.py`) now also records power settings changed through
  `tools.power_settings` (AC and DC index read with `powercfg /query`, language-independent), the active power plan and the start type
  of the services PowerShell fixes declare (`SERVICE_TOUCHES`); Undo puts them back with `powercfg` and `sc config`.
- **Your own tools** (`wmm/agent/custom_tools.py`, `/api/v1/custom-tools`): a PowerShell script with area, kind, risk, duration, warning,
  an optional check (one line, with the healthy value) and an optional undo script that joins the run's journal. Stored in
  `dati\custom_tools.json`, they join the catalog as `custom.<id>`, also in scheduled runs. Toolbox › Your tools.
- **The whole console in Italian** (`wmm/web/js/i18n_pages.js`): 1,170 phrases of the pages, help, settings, recommendations, playbooks,
  routines, script templates, health check and the 2.7 cards, collected by visiting every page in Italian and from the Python modules
  that produce texts; new rules for labels built from a page or a tool name.
- **Connection log** (`network.connection_watch`, `GET/POST /api/v1/network/connection`): router, internet (1.1.1.1, else 8.8.8.8)
  and DNS timed; outages grouped and classified as router/Wi-Fi, provider or DNS; alert "The internet connection dropped" when it is back.
- **Suspicious changes** (`wmm/agent/drift.py`, `security.drift_watch`, Security page): Run keys, startup folders, services, non-Microsoft
  tasks, hosts, proxy, Defender exclusions, browser extensions and local administrators; an empty read never counts as "removed".
- **Known exploited vulnerabilities** (`wmm/agent/kev.py`, `network.kev_report`, Network › Devices): the CISA KEV feed (cached for a day)
  matched on maker and product words of the scanned devices and of the UPnP router.
- **Disk and battery trend** (`wmm/agent/trends.py`, `storage.health_trend`, Hardware page): SMART wear, temperature, errors and hours,
  battery full-charge against design capacity, one reading a day, least-squares estimate of the end.
- **Remote runs on the fleet** (`wmm/agent/fleet.py`): the sharing PC chooses Off, Reports only, or Reports and safe fixes; requests are
  HMAC-SHA256 signed with the hash of the key (the key never travels), carry a timestamp (two minutes) and a nonce (no replay); moderate
  and high-risk tools are always refused. PCs page › Run… and the results with their checks.
- **Customer report with evidence** (`wmm/web/js/report.js`): a Check column in every run table and an "Evidence: before and after"
  section with the readings of each checked fix and what can still be undone.

## 2.6.0 — 2026-11-04

**Toolbox in Italian, search by symptom and fixes that check themselves.**

- **Toolbox in Italian**: names, descriptions and warnings of all 355 tools (`wmm/web/js/i18n_tools.js`, merged by
  `i18n.js`); the Toolbox search ignores accents and matches the English and the Italian text.
  `tests/test_v26.py` fails when a tool has no translation.
- **Search by symptom** (`wmm/agent/symptoms.py`, `GET /api/v1/symptoms?q=`): 43 common problems in Italian and
  English, each with the reports to read first and the fixes to try after, in order. The Toolbox shows them above the
  results while you type, with "Run the reports" and "Select the fixes".
- **Before/after check** (`wmm/agent/verify.py`): 60 fixes read a state before and after they run (internet and DNS,
  network profile and discovery, camera, Bluetooth, audio, printing, Wi-Fi, Windows Update and BITS, Defender,
  firewall, services, power plan…). The result says Fixed, Already fine, Not fixed or Worse; registry fixes without a
  check of their own say Applied or Already set. Shown in the run panel and in History (new Check column).
- **Precise undo** (`wmm/agent/undo.py`, `POST /api/v1/history/runs/<id>/undo`): the registry write helpers record
  the previous value (and type, or "absent") of every value a fix touches; PowerShell-based fixes declare theirs.
  Undo puts back exactly those values. The restore point stays as the safety net and is still in History.
- **Network watch** (`network.watch`): schedulable scan with an e-mail or Telegram alert (new alert "A new device
  joined the network") when a device never seen before joins.
- **Router exposure** (`wmm/agent/upnp.py`, `network.upnp_report`, Network › Devices): SSDP discovery and
  `GetGenericPortMappingEntry` on the router's WAN service; every forward with the device behind it and a plain
  explanation of the risky ports (RDP, SMB, Telnet, camera streams, NAS pages…). Read-only, local network only.
- **Bluetooth trackers** (`network.bt_watch`, Network › Bluetooth): unpaired trackers or unnamed devices seen in 3 or
  more scans over at least an hour are flagged as possibly following, with an alert; "Mark as known" silences them.
- **Wi-Fi history** (`network.wifi_watch`, Network › Wi-Fi): every Wi-Fi scan stores signal, channel, band and how
  many networks share the channel; the page shows the average signal by hour, the weakest hour and every channel or
  access point change.
- **Windows Sandbox tests** (`wmm/sandbox.py`, `python wmm.py --sandbox-test [--only IDS] [--quick]`): writes a `.wsb`
  that maps the program and Python read-only, runs every fix for real through the normal job runner, checks its
  result and its undo, and writes `dati\sandbox\out\results.json` and `report.txt`. Needs the Windows Sandbox
  feature; nothing runs on this PC.
- **Signed setup and winget** (`packaging/WindowsMaintenanceManager.iss`, `tools/build_installer.ps1`,
  `tools/winget_manifest.py`): the release workflow builds an Inno Setup installer into Program Files, signs it and its
  uninstaller when the `WMM_SIGN_PFX_BASE64` / `WMM_SIGN_PASSWORD` secrets exist, adds it to `SHA256SUMS.txt` and
  writes the winget manifests (`mrbot0.WindowsMaintenanceManager`, depends on Python 3.12).

## 2.5.0 — 2026-11-04

**30 new fixes in the Toolbox** (351 tools in total, `wmm/agent/tools_extra3.py`).

- **Network**: turn on network discovery and file sharing (Private networks only), mark the current network as
  private, fix the "No internet" warning (connectivity test back to the Microsoft defaults; on Windows 11 24H2 and later
  it restarts the Network List Service, which runs the test there).
- **Updates**: repair background downloads (BITS queue), remove update blocks left by tweaking tools (refuses on a
  domain, `.reg` backup in `%ProgramData%\WMM`), updates for other Microsoft products.
- **Startup & Apps**: repair the built-in apps (Start, Settings, Store), restart the Start menu and search, repair
  notifications (the database is kept renamed), quick repair of Office.
- **Services**: restart the camera, Windows Hello, typing in Start and search (ctfmon).
- **Integrity**: reset local Group Policy (refuses on a domain, copy kept), repair Windows Installer, repair restore
  points and backups (VSS, writer states read by number so it works in any language).
- **Security**: repair the Windows Security app, show file extensions, turn off Remote Assistance.
- **Performance**: reset folder views, open big folders faster, full right-click menu on Windows 11 and back, no web
  results in Start search, fix screen flicker (MPO) and back, End task from the taskbar.
- **Cleanup**: Windows upgrade leftovers, unpacked NVIDIA and AMD installers, old driver versions (`pnputil` without
  `/force`, so a driver in use is never removed).
- None of them is "safe": "Apply safe actions" never runs them, each asks first and states what it changes. Preview
  mode simulates them.

## 2.4.0 — 2026-11-04

**Choose the interface each scanner uses.**

- Each tab of the Network scanner has an **Interface** menu next to its scan button, with the active adapter chosen by
  default (`GET /network/interfaces`, read in parallel for the three scanners).
- **Network devices**: every connected adapter with an IPv4 address can be scanned, also those without a gateway
  (VirtualBox, Hyper-V, a second network card). The active one is the adapter with a gateway and the lowest metric.
- **Wi-Fi**: the fresh scan (`WlanScan`) and `netsh wlan show networks interface=<name>` use only the chosen adapter;
  the connected network is the one of that adapter.
- **Bluetooth**: the adapters are listed (active first), but Windows always searches with its active adapter, so the
  menu is informative and the tab says so.
- `POST /network/scan` and `POST /network/(wifi|bluetooth)/scan` accept `{"interface": name}`; an unknown adapter gives
  400 with a clear message.
- New and missing devices are compared per network: a scan on another adapter keeps the history of the others and does
  not list their devices as gone.

## 2.3.0 — 2026-11-04

**Wi-Fi and Bluetooth scanners in the Network scanner.**

- The Network scanner now has three tabs: **Network devices**, **Wi-Fi** and **Bluetooth** (`wmm/agent/radio.py`).
- **Wi-Fi**:
  - a fresh scan through the Windows Wi-Fi API (`WlanScan`), then `netsh wlan show networks mode=bssid`, read in
    English and Italian;
  - every access point with security (open, WEP, TKIP, WPA2, WPA3), signal in % and dBm, band, channel, connected
    stations and maker;
  - the channels in use and the least crowded channel (on 2.4 GHz only 1, 6 and 11);
  - advice for your network on each band (weak signal, outdated security, crowded or overlapping channel) and the open
    networks nearby;
  - when Windows needs Location to list networks, the tab says so and links to the setting.
- **Bluetooth**:
  - paired and nearby devices through the Windows device enumeration, Classic and Low Energy at the same time (about
    30 seconds);
  - kind (controller, phone, headphones, light, tracker…), signal in dBm, a rough distance, devices new since the
    previous scan.
- Both only listen: nothing is joined or paired. Routes: `GET`/`POST /network/wifi(/scan)` and
  `GET`/`POST /network/bluetooth(/scan)`.

## 2.2.0 — 2026-11-04

**Network scanner, alerts by email and Telegram, program updates, the PCs of the network and browser tests.**

- **Network scanner** (`wmm/agent/netscan.py`, System › Network scanner):
  - every device on the private networks of adapters with a gateway (a network larger than /22 is reduced to the /24 of
    this PC);
  - ping through the Windows ICMP API, the ARP table (devices that ignore ping), DNS/NetBIOS names, 26 common TCP ports,
    the title of web pages and the maker from the MAC prefix (random MACs are recognised);
  - a guess of the kind of device (router, PC, printer, NAS, camera, TV, phone, smart home), new devices since the
    previous scan and devices no longer seen;
  - Telnet, FTP, VNC and Remote Desktop open on a device are pointed out. It only reads.
- **Alerts by email and Telegram** (`wmm/agent/notify.py`, Settings › Notifications):
  - a scheduled run that failed, drive C: under 10% or 10 GB, new unsafe programs;
  - bot token and password encrypted with DPAPI (machine scope, so scheduled runs as SYSTEM can read them);
  - STARTTLS or SSL, the same alert at most once a day, a test button.
- **Program updates** (`wmm/agent/updater.py`, Settings › This agent):
  - the latest GitHub release is checked once a day;
  - the zip is installed only if it matches SHA256SUMS.txt, has no path outside its folder and is the announced
    version; data is never touched and the protected copy keeps its permissions;
  - `.github/workflows/release.yml` and `tools/build_release.py` build the release when a `v*` tag is pushed.
- **PCs of the network** (`wmm/agent/fleet.py`, Operations › PCs):
  - a PC can share a read-only summary (scores, improvements, unsafe programs, free space on C:) on a second port,
    with a key kept only as a hash;
  - the console gathers the summaries of the PCs in its list, contacts only local network addresses and filters every
    field by type and size;
  - the firewall rule is limited to the local subnet.
- **Browser tests** (`tests/test_e2e.py`, `tests/e2e/console_check.js`):
  - Playwright opens all 27 pages and checks script errors, error boxes, page tabs, the keyboard shortcuts and the
    Italian interface;
  - skipped where Node.js and Playwright are missing.
  - They found a security score that failed when the administrators list could not be read: fixed in `advisor.py`.
- **Code**: Applications, System Restore and the new features moved from `wmm/server/api.py` to
  `wmm/server/features.py` (`ApiError` in `errors.py`); the styles of the newer pages moved to `css/pages.css`.

## 2.1.0 — 2026-11-03

**Restore point and undo, complete uninstall, updatable rules, before/after report, Italian interface.**

- **Restore point before manual changes** (`wmm/agent/restore.py`): uninstall, Store app removal and deleted registry
  keys make a restore point first (one from the last hour is reused).
  - If Windows makes none, the agent answers 412 and changes nothing; the page asks whether to go on without it.
  - The point number is recorded in History; History › Undo shows the point made before a change and opens System
    Restore (`GET /restore-points`, `POST /restore-points/open`).
  - Settings › Start-up turns it off.
- **Complete uninstall**: the page follows the uninstaller (`GET /apps/{id}/uninstall-status`) and, once the program is
  gone, offers its leftovers (`POST /apps/{id}/leftovers`).
  - Folders go to the Recycle Bin; registry keys are deleted with a .reg backup.
  - Safeguards: only folders inside Program Files, ProgramData and AppData, no names shared by many programs or equal
    to the publisher, nothing another installed program uses.
- **Updatable rules** (`wmm/data/app_rules.json`): end of support, minimum safe versions, adware, optimizers, remote
  access and Store extras.
  - "Update the rules" downloads the file from the project repository, validates it (dates, versions, patterns that
    compile, 512 KB at most) and keeps it in the data folder only when it is newer.
- **Before / After report**: the scores of every area at the chosen moment and now, operations done by area, programs
  removed or updated, errors and the improvements still recommended.
- **Italian interface** (`wmm/web/js/i18n.js`): Settings › Appearance › Language (automatic, English, Italiano).
  - A dictionary of the visible phrases plus rules for counts, relative times and dates.
  - Data (paths, commands, program names, logs) is never touched; customer reports follow the same language.
  - Long tool descriptions and server texts stay in English for now.

## 2.0.0 — 2026-11-03

**Applications page, 40 new tools, a sturdier agent and 20 new console functions.**

- **Applications** (`wmm/agent/apps.py`, `#/apps`, G then Z):
  - Every program from the Uninstall keys and the Store apps, with a safety verdict:
    - unsafe: end of support (Office 2016, 2019 and 2021, .NET 5-7, Python 3.10 and older, Node.js, Flash, Skype…),
      versions with holes used in real attacks (WinRAR < 7.13, 7-Zip < 25.01, VLC < 3.0.21, PuTTY < 0.81), adware;
    - review: remote access tools, "optimizers" and driver updaters, no publisher, support ending within 90 days.
  - Last use from UserAssist (Start menu, taskbar), running programs and, as administrator, Prefetch; "not used" after
    120 days, never for drivers, runtimes and security software.
  - Suggestions, programs installed in the last 30 days, install folder size on request.
  - Uninstall: the program's own uninstaller, read again from the registry (MSI with `/X`); leftover entries removed with
    a registry backup; Store apps with `Remove-AppxPackage`; app updates with winget, one by one or all.
  - Browser caches (Chrome, Edge, Brave, Vivaldi, Opera, Firefox): only cache folders, never cookies, passwords or history.
  - Every change goes through `_logged_change`: administrator, History, simulated in preview.
- **Toolbox** (`wmm/agent/tools_extra2.py`, 321 tools in total): 11 fixes and 29 reports.
  - Fixes: TCP/IP reset, restart adapters, prefer IPv4, IPv6 default, rebuild performance counters, reset power plans,
    rebuild the search index, reset winget sources, component store reset base, Driver Verifier off, RemoteSigned.
  - Reports: DNS benchmark, Wi-Fi networks and channels, NIC errors, DHCP, internet connections, VPN adapters, share sessions,
    suspicious tasks, unquoted service paths, services outside Windows folders, failed sign-ins, USB history, execution
    policy, firewall profiles, SmartScreen, activation, browser policies, Windows and Office support, browser versions,
    BIOS age, event log sizes, Driver Verifier, boot debug, OneDrive, duplicate files, folder sizes, CPU throttling, GPU use.
  - Reports end with `exit 0`, so only "something found" turns them into a warning.
- **Stability**:
  - `AgentServer` ignores tabs closed mid-answer, queues 64 connections, and idle keep-alive connections close after
    two minutes.
  - Error answers to a closed socket no longer raise twice.
  - SQLite in WAL mode.
  - GET requests time out after five minutes and are retried once after a network error; script errors are reported
    once.
- **Console** (`wmm/web/js/upgrade.js`, 20 functions):
  - Tables: search highlight, double-click to copy, Markdown and JSON export, remembered sort.
  - Navigation: `?tab=` links and Copy a link to this tab; Shift + arrows change tab; Shift J (On this page); Shift F
    (search the table); tab counts on Applications.
  - Programs in the command palette and the unsafe counter in the menu.
  - Notes for this PC (Shift N), per-page auto-refresh, agent response time, page error log, scroll progress, refresh
    after five minutes away, offline notice.

## 1.9.0 — 2026-11-03

**47 new tools, tabs on long pages, a better script editor and a hidden start with Windows.**

- **Toolbox** (`wmm/agent/tools_extra.py`, 281 tools in total): 40 read-only reports and 7 fixes.
  - Power and start: energy analysis (`powercfg /energy`), sleep study, what keeps the PC awake and why it wakes, uptime,
    startup impact.
  - Drivers and updates: third-party and old drivers, USB devices, .NET and VC++ runtimes, failed updates, optional
    features, update sharing.
  - Network: speed test (Cloudflare), public IP, proxy, hosts, TCP auto-tuning, network profiles, mapped drives.
  - Security: UAC, SMB, RDP/NLA, Defender exclusions, antivirus products, core isolation, local accounts, expiring
    certificates, Secure Boot 2023 certificates, browser extensions.
  - Errors and disk: unexpected shutdowns, disk and WHEA errors, last CHKDSK, frozen programs, failed services, large
    files, Storage Sense, empty folders, old installers.
  - Fixes: wake timers, update sharing, TCP auto-tuning, ARP cache, Defender cloud protection, RDP NLA, clipboard.
  - Ideas cross-checked with PDQ's list of PowerShell admin checks.
- **Tabs** (`UI.pageTabs`): area pages (Overview, Improvements, Tools, History), dashboard, Hardware and Schedules;
  remembered per page, can be turned off in Settings.
- **Script editor**: visible Edit button, snippets, line and column, warnings for format, rd /s, diskpart, bcdedit and
  similar, Ctrl S, Save and run, Add and edit for ready-made scripts.
- **Start with Windows** runs `pythonw.exe … --hidden`:
  - no console window, and the console opens in the browser;
  - output goes to `dati\wmm-console.log` (rotated at 2 MB);
  - child programs start with `CREATE_NO_WINDOW`;
  - an existing task is updated by turning the option off and on again.
- **Toolbox = Actions**: one page with a side panel (areas, kind, risk, sort, favorites, never run), stars, Select
  visible, Save as playbook and a sticky selection bar; `#/actions` opens the Toolbox.
- **Schedules fixed**:
  - New schedule now offers searchable pickers: "A routine" no longer only scrolls the page.
  - The Task Scheduler column shows the last result reported by Windows (`Get-ScheduledTaskInfo`), and
    `POST /schedules/{id}/test` starts the task as SYSTEM.
  - One-time schedules default to an hour from now and are refused in the past; the default time is midday instead
    of 03:00, when many PCs are off.
- **21 settings and 40 page functions** more (see the release notes in the console).

## 1.8.0 — 2026-11-03

**20 new settings and 40 new functions across the pages.** Everything is in the console; the agent API is unchanged.

- **Settings**: new *Notifications* and *Maintenance* sections and a search box. Appearance: square corners,
  color-blind friendly status colors, reduced transparency, wider text spacing, underlined links. Formats: 24/12-hour
  time, three date styles, Windows (1024) or decimal (1000) sizes. Behaviour: ask before closing the tab during a run,
  single-key shortcuts off. Notifications: volume with a test, quiet hours (they may span midnight), desktop alerts only
  for problems, progress in the tab title. Maintenance: default time and startup wait of new schedules, warning before
  runs of 10+ minutes on battery, open report outputs or not. Data: privacy mode and clear recent commands and pages.
- **Everywhere**: a star in every page header pins it to the dashboard; privacy mode (Shift P) blurs serial numbers,
  MAC addresses, UUIDs and the machine ID; command palette entries for pinning, page links, every Settings section.
- **Dashboard** pinned pages, Copy status, score change since the last visit. **Recommendations** Markdown checklist,
  CSV, select all fixes. **Area pages** Copy summary, week-old scan warning, link to their History. **Cleanup** free
  space after cleanup. **History** Today, Run again, Copy log. **Event Viewer / Task Manager** search online, copy path.
  **Registry** PowerShell path and `reg query`. **Hardware** JSON export, temperature history, high temperature alert.
  **Schedules** Run now, Pause all / Resume all, next 7 days. **Scripts** duplicate, copy content. **Playbooks** copy
  steps, end time. **Activity** end time. **Toolbox** Favorites and Safe only. **Reports** copy as text, email draft.
  **Support** copy PC specifications.

## 1.7.0 — 2026-11-02

**Routines in Schedules and the Hardware page.**

- **Routines**: a group of actions on one schedule. New frequencies for actions, routines and scripts: *at every startup*
  and *at every sign-in* (Task Scheduler boot and logon triggers, with an optional 0–60 minute wait) and *every month*
  (days 1–28). Schedules stores `routine:<id>` or `playbook:<id>` in `action_id`; a `delay` column is added to existing
  databases on start.
- **12 suggested routines** in five groups (at startup, at sign-in, every day, week, month), each with its frequency
  ready, and every playbook can be applied as a routine (also from the Playbooks page). `GET /api/v1/routines`.
- **Hardware page** (System › Hardware, `G` then `Y`): system and motherboard, BIOS, processor, memory modules, graphics,
  disks, network, monitors, audio, battery and every PnP device with hardware IDs, driver version and status; links to
  the web, the Microsoft Update Catalog and the PCI/USB ID database; copyable summary without serial numbers.
  `GET /api/v1/hardware`.
- **Temperatures and fans**, live every 5 s (`GET /api/v1/hardware/sensors`): Windows thermal zones, disk temperatures,
  NVIDIA GPUs (nvidia-smi) and, when LibreHardwareMonitor or OpenHardwareMonitor runs, every CPU, motherboard and fan
  sensor. `POST /api/v1/hardware/monitor-tool` installs LibreHardwareMonitor with winget and starts it (administrator,
  recorded in History).

## 1.6.0 — 2026-11-02

**Settings menu, 10 new preferences, scripts in Schedules and 10 more playbooks.**

- **Settings** now has a side menu with eight sections, one shown at a time and remembered.
- **10 new preferences**: start page, dashboard refresh interval, rows per table, message duration, confirmation for safe
  actions, completion sound, high contrast, live CPU/RAM in the top bar, disconnect after inactivity, history cleanup
  (`POST /api/v1/history/prune`, administrator only, recorded in History, keeps unfinished runs).
- **Schedules** lists the scheduled scripts (run now, change, remove) and *New schedule* offers an action or a script.
- **Playbooks**: 10 new ones (full health check, security audit, deep cleanup, fix the internet connection, update
  everything, gaming, privacy, laptop, new PC setup, fix printing), shown in five groups; read-only ones show *Report*.
- **Layout**: audited every page at 1366 and 1024 px; figures that are names now wrap instead of being cut
  (Event Viewer top source, Performance power plan).

## 1.5.0 — 2026-11-02

**Scripts, the shutdown timer and 40 more tools** (234 tools in total).

- **Scripts page** (Operations): upload `.bat` / `.cmd` files or write them in the editor; run now (output shown when
  they finish) or schedule them once, daily or weekly in Task Scheduler. Scheduled scripts run as SYSTEM, so they need
  the protected installation. Files are kept in the console (OEM) code page so cmd.exe reads accents correctly.
- **Automatic shutdown**: shut down or restart in any number of minutes (presets 5 min – 4 h), live countdown, +15 min /
  +1 h, change the time or the action, cancel. It uses `shutdown /t`, so it happens even if the console is closed.
- **13 ready-made scripts**: shut down / restart in N minutes, shut down now, hibernate, sleep, sign out, cancel the
  planned shutdown, clean temporary files, flush DNS, empty the Recycle Bin, synchronize the clock, back up a folder,
  close a program. Their parameters are validated before they are written into the batch file.
- **40 more tools**: 22 reports and 18 fixes across cleanup, startup, updates, services, network, integrity and security
  (Run keys, Startup folders, Winlogon, WMI persistence and IFEO checks; update services, pause, driver updates; print
  queue, NLA and CryptSvc; ARP, routes, DNS cache, Wi-Fi profiles, AdGuard DNS, Winsock reset; restore points, crash
  settings, app crashes, small dumps, memory test; firewall rules, shares, password policy, automatic sign-in, WDigest,
  PowerShell logging; font, Java, chat/music, game launcher and editor caches).

## 1.4.0 — 2026-11-02

**A livelier, more polished console.** Every effect follows Settings › Appearance › Animations: full at *Fun*, plain
fades at *Subtle*, nothing at *Off* (Windows "reduce animations" picks Subtle by default).

- Scroll reveal for cards, figures, sections and pages; a pointer-following glow on cards; 3D tilt on tiles and figures;
  primary buttons that lean toward the pointer; a pulse on the card whose action starts.
- Sidebar indicator that glides to the active page and items that slide in at start; tab underlines that grow into place.
- Circular theme switch from the button (View Transitions); aurora behind the dashboard gauge; bars that grow and lines
  that draw themselves; a rising +N when the overall score improved since the last visit.
- Toasts with a time bar that pauses on hover; back-to-top with a scroll-progress ring; top bar shadow on scroll; a
  loading line while a page opens; live CPU/RAM figures that tick on change; staggered palette results and dialog buttons.
- Layout: filter cards and toolbars keep their spacing from the figures below (Event Viewer, Toolbox, Task Manager).
- Settings › Appearance › *Try them* to see the effects, and a small secret.

## 1.3.0 — 2026-11-02

**30 performance tools, category pages and built-in guides** (194 tools in total).

- **Performance reports**: processor, memory modules, graphics, power plans, temperatures, disk latency, handle and memory
  leaks, Windows experience scores, page file usage, network adapters and power saving.
- **Performance tweaks**: keep every core awake, CPU at full clock on AC, CPU minimum back to default, aggressive turbo
  boost, PCI Express power saving off, disks never spin down, never sleep on AC, hardware-accelerated GPU scheduling,
  network throttling off, game priority, foreground boost, animations off, tips and suggestions off, Widgets off, Copilot
  off, search highlights off, faster close of frozen apps, prefetching restored, larger NTFS cache, adapters kept awake.
- **Category pages** (`#/cat-…`): Overview, Optimize, Health, System, Operations, Help & settings, each with its child pages,
  category score, open improvements, tools, scan of the whole category and its safe fixes. Sidebar categories open them and
  fold away; breadcrumbs link to them; every page ends with previous / next / All of… links.
- **Dashboard**: an *All categories* section with every page and its score (also on the first-scan screen).
- **Guides**: a short "How this page works" tip the first time each page opens, the full guide with the ? button or F1,
  a guided tour, hints next to delicate controls, and Settings › Guides and help.
- Usability: one-line top bar title, focus and screen-reader announcement on page change, new palette commands.

## 1.2.0 — 2026-11-02

**Event Viewer, Task Manager, Registry editor and one-click protected installation.** New *System* section in the menu.

- **Event Viewer**: critical and error events, hardware (WHEA, Kernel-Power, disk, NTFS, GPU drivers…), applications (crashes,
  hangs, .NET), services, security and Defender. Filters by time, log, level, source and event ID; instant search, column
  filters, CSV, timeline and top sources; live refresh every 10 seconds.
- **Task Manager**: every process with CPU, private memory, disk/network I/O, threads, handles, uptime, user, parent, session,
  priority, company, description, version, hosted services, path and command line. Quick filters, user and priority filters,
  selectable columns, multi-select; end process or process tree, change priority, open the file location, start new processes
  as administrator or as a standard user. Live services tab with start, stop and restart.
- **Registry editor**: key tree, address bar, favorites and bookmarks, edit / rename / delete values of every type, new and
  delete keys, search with a time budget, `.reg` export. A `.reg` backup is made before every change and can be restored;
  keys Windows needs to boot or sign in cannot be deleted.
- Essential processes and services are protected; every change is recorded in History and only simulated in preview mode.
- **Fix automatically** for schedules: the "Not protected" warning was real (the console ran with the per-user Microsoft
  Store Python) but its advice did not fix it. The button now finds or installs a Python for all users (winget, or the
  signed python.org installer), moves the program to Program Files if needed, records the Python in `python.path` so every
  start uses it, registers the schedules again and restarts the console.

## 1.1.0 — 2026-11-02

**Toolbox, report viewer and a faster console.**

### 50 new tools (164 in total)

| Area | New tools |
|---|---|
| Cleanup | GPU shader caches, Microsoft Teams cache, application crash dumps, Office document cache, developer package caches |
| System Integrity | Component store analysis, boot configuration, reliability history, blue screen report, unsigned drivers, recovery environment status |
| Services | Stopped automatic services, restart Wi-Fi / Windows Search / Windows Time, SysMain to manual |
| Performance | Heaviest processes, battery report, USB selective suspend off, faster menus, no startup delay, Game Mode |
| Storage | Temporary folders size, old files in Downloads, Recycle Bin size, page/swap/hibernation files, TRIM status, turn on TRIM |
| Network | Connectivity test, Wi-Fi details, Wi-Fi history report, full IP configuration, listening ports, Quad9 DNS |
| Startup & Apps | Third-party scheduled tasks, boot time history, third-party services, installed applications, stop Edge preloading |
| Security | BitLocker, TPM, Secure Boot, local administrators, Defender status, network protection, controlled folder access (audit) |
| Updates & Drivers | Installed updates, pending restart check, available app updates (winget), devices with problems |

Read-only diagnostics are now marked as **reports**: they are listed apart, open their output when they finish
and are never part of *Apply safe actions*.

### 40+ improvements

The full list is in `wmm/changelog.py` and in the console. Highlights:

- **Toolbox page** with area tabs, Fixes / Reports switch, search, sorting, Never run filter, multi-select and keyboard navigation.
- **Report viewer**: find with highlights, copy, copy as Markdown, download and print.
- Area pages list their tools split into fixes and diagnostics, with *Run all diagnostics*.
- What's new window after an upgrade; smarter command palette with recent commands; `G` then `K` opens the Toolbox.
- Run progress in the browser tab icon; polling pauses in hidden tabs; colored live CPU / RAM.
- Refreshed look: translucent top bar, lifted cards, accent-tinted background, tool cards with kind stripe.
- Agent: gzip, ETag / 304, versioned static URLs, extra security headers, Server-Timing, `/actions` filters,
  `/changelog`, richer `/agent/info`, run results with their history id.

## 1.0.0 — 2026-11-02

First release: web console, 114 maintenance actions, playbooks, schedules, history and reports.
