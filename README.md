# Windows Maintenance Manager (WMM)

**WMM checks, repairs and keeps Windows PCs in shape, one or hundreds of them, from a web console that runs on the PC itself.**

You start it on the PC to fix and work from a console in your browser, on `127.0.0.1`. The console:

- scans nine areas of the system and gives each one a score from 0 to 100;
- explains what is wrong and proposes the fixes;
- applies them with one click or on a schedule, with a restore point before every change that is not safe;
- has a team of twenty agents that look after the PC by themselves, write down what they do and can put it back;
- keeps a history of everything and produces reports ready to hand to a customer.

In a company the same PCs are managed from a **central server**, with accounts, roles, approvals, compliance and separate clients.

Everything is plain Python (nothing to install besides Python) and works without internet. Nothing leaves the PC unless you turn it on.

The console speaks English and Italian. The administrator manual and the user guide are in Italian, in [docs/](docs/).

---

## Contents

- [Who it is for](#who-it-is-for)
- [What it does](#what-it-does)
- [The agents](#the-agents)
- [How changes are kept safe](#how-changes-are-kept-safe)
- [Installation](#installation)
- [First steps](#first-steps)
- [The console, page by page](#the-console-page-by-page)
- [Automation](#automation)
- [In a company](#in-a-company)
- [Data and privacy](#data-and-privacy)
- [Command line](#command-line)
- [API](#api)
- [Architecture](#architecture)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)

---

## Who it is for

| Who | What they do with it |
|---|---|
| **IT technician** | Visits a customer, starts WMM, scans everything in a couple of minutes, applies the fixes and hands over a before/after report. |
| **Office or small business** | Leaves WMM installed: the agents and the schedules do the maintenance, alerts arrive by e-mail or Telegram, the PCs stay updated and safe. |
| **IT department** | Manages every PC from the central server: inventory, software, Windows Update rings, compliance, approvals, and sign-in with company accounts (Entra ID, Active Directory). |
| **Managed service provider (MSP)** | Looks after several customer companies from one server, with technicians limited to the clients they look after. |
| **Non-expert user** | Uses Simple mode: the dashboard says the one thing to do now, and every recommendation has a plain-language "Why?". |

## What it does

### Scans and recommendations

- **Nine areas** with a score: Cleanup, System Integrity, Services, Performance, Storage, Network, Startup & Apps, Security, Updates & Drivers.
- **To do now**, at the top of the dashboard: one thing, one button.
- **Boost**: ten checks on what slows this PC down, with the figures before and after.
- **Recommendations** sorted by impact. Each one has a **Why?** that explains:
  - what was found and why it matters;
  - what the fix does and its risk;
  - how long it takes and how to go back.
- **Since your last visit**: what ran by itself, space freed, failures, programs installed or updated, areas that changed.
- **Goals** (for example "free space on C: at least 20%"), with an alert when the PC drifts outside them.

### 372 tools

There are **212 fixes**, which change something, and **160 reports**, which only read. Each tool is rated *safe*, *moderate* or *high risk*.

| Area | Examples |
|---|---|
| Cleanup | temporary files, Windows Update cache, caches of browsers, Teams, Office, games and editors, superseded components, Recycle Bin, crash dumps |
| Integrity | SFC, DISM, CHKDSK, blue screens explained, signs of a coming failure, Windows Update reset, USB rescue drive |
| Services | an analysis of the services of this PC (never a fixed list), with what you lose for each one; the ones with a high impact are confirmed one by one |
| Performance | power plans, visual effects, page file, one-click profiles (Game, Work, Quiet), "what slowed the PC at 15:32?", speed and stress tests, time of use |
| Storage | SMART health, TRIM, largest folders, folder map, duplicate and forgotten files, disk-full forecast, moving a folder to another disk, finding files and who keeps them locked, backups to a disk or NAS (copy, mirror, encrypted dated archives with restore) |
| Network | DNS (encrypted too), proxy, Winsock, Wi-Fi, speed test, where the delay starts, traffic of each program and no internet for one of them, speed between two PCs, Wake on LAN |
| Startup & Apps | startup programs, what slows the boot, unsafe or unused applications, several programs removed or installed at once, leftovers, moving to a new PC |
| Security | Defender, firewall, BitLocker and the recovery key, TPM and Secure Boot, who used the webcam and the microphone, stolen passwords, browser extensions, listening ports explained, suspicious programs with a quarantine, ransomware decoy files |
| Updates | Windows Update, removing or pausing an update, old drivers and a copy of the good ones, winget with exceptions, end of support of this Windows |

### System tools

- Task Manager, with the programs that can be closed, and Event Viewer.
- Registry editor, with an automatic backup before every change.
- Hardware, with temperatures, printers and their queues, tests of screen, keyboard, sound, webcam and mouse, and an inventory label with a QR code.
- Network scanner: devices, Wi-Fi, Bluetooth, router, known exploited vulnerabilities. You choose the network adapter.
- A toolbox searchable by symptom.

### Reports

- HTML and PDF reports with your company branding: full, per area, or the before/after of a visit. You choose which sections to include.
- An executive PDF report for the central server.
- CSV and JSON export.
- A diagnostic package (zip) for the technician, without passwords or tokens.

## The agents

Twenty agents, each with a name, a part of the PC and its own playbook: when an action helps, what you gain, what you may notice, when it is
better to wait, how to go back. They are off until you turn them on in **Overview › Agents**.

| Part of the PC | Agents |
|---|---|
| Space and disks | Vesta (space), Lindo (cleaning), Argo (health of the disks), Noè (copies and way back) |
| Windows | Vulcano (repair), Sherlock (crashes), Atlante (services), Cronos (updates), Dedalo (drivers and devices) |
| Speed | Fulmine (speed), Volta (energy and battery), Ludo (games), Alba (start of Windows) |
| Network | Marconi (internet), Radar (Wi‑Fi and home network) |
| Security | Scudo (antivirus), Cerbero (doors of the PC), Ombra (privacy) |
| Desktop and programs | Iris (desktop and Start), Ada (programs) |

### What they do alone

You choose for each agent, and you see the list of the actions before you say yes:

| Choice | What happens |
|---|---|
| **Off** | It does not look and does not propose. |
| **Proposes** | It looks and tells you what it would do, why, and what you gain. Nothing changes until you answer. |
| **Safe things** | It also does alone the 14 actions that take nothing away from you, such as old error reports, updating the antivirus, a restore point. |
| **Reversible** | It also does alone 29 more: settings it writes down before changing them, and caches that the programs make again. |

Updates, services, programs of others, anything that cannot be put back and anything that sends something of yours to another company **always ask**.
So do the settings of a PC that belongs to a company.

### How a round works

1. Once a day, while nobody uses the PC, the areas are read three at a time. The search for updates, the slowest one, is
   good for twelve hours.
2. The **coordinator** puts the proposals of all the agents in one order, first what brings more on this PC, and drops doubles and opposites.
3. The **supervisor** decides what may start alone, and looks again right before each action: not during a call, a program on the whole screen, on
   battery, while Windows Update works or outside the maintenance window. What had to wait is tried again later.
4. After each action a check reads the result. A setting that did not help is **put back by the agent itself**; after two bad results the agent stops
   and tells you.
5. Areas that changed are read a second time, because one action can open the way to another. A round does at most 12 actions in 20 minutes.

### The register: what they did, what it brought, the way back

**Agents › Register** writes every action by itself: when, which agent, why, who decided, the value before and after, what it brought (problem solved,
space freed, nothing). **Put it back** returns the settings of one action, or of a whole round, to exactly what they were; what you take back is not proposed
again for thirty days. The table can be downloaded as CSV. Files deleted by a cleaning do not come back: the page says so.

### Talking with them

Ask one agent or the whole team, have something checked, give an order or a task for every week. When an agent is not sure it looks the answer up on
Microsoft Learn and Super User, shows the source and writes it in its notes for the next time.

### What they need

| For | Requirement |
|---|---|
| Reading, proposing, doing | Nothing more than WMM. The playbooks and the common questions work **without any model and without internet** |
| Acting alone | The console, or its background agent, with administrator rights. Without them the agents only read and propose |
| Answering freely with a model on this PC | [Ollama](https://ollama.com/download) (Windows 10 22H2 or newer; it installs without administrator rights), or LM Studio, llama.cpp, LocalAI, Jan, GPT4All, already open |
| Space on the disk | About 4 GB for Ollama, plus the size of the model (kept in `%USERPROFILE%\.ollama\models`, or where `OLLAMA_MODELS` says) |
| Memory | See the table below. 8 GB is the least |
| Graphics card | Not needed, but it makes the difference: when the whole model fits in its memory, answers take seconds instead of minutes. NVIDIA wants driver 551.61 or newer |
| A model outside the PC | A key of Claude, OpenAI, Gemini, Mistral, Groq or OpenRouter, or the address of a server that speaks like OpenAI. Names, folders, addresses and keys are taken out of what is sent, and there is a limit of 200 requests a day, which you can change |
| Looking up doubts | Internet. Settings › Connections and console turns it off |

### Recommended models

They are in **Agents › Models**, with the one that suits this PC marked: **Download it**, then **Use this model**. Only the models of this list can be
downloaded from the page. The download goes on from where it was if it stops.

| Model | Download | Memory of the PC | Good for |
|---|---|---|---|
| `granite4.2:3b` | 2.2 GB | 8 GB | The lightest one, by IBM; Italian among its languages |
| `qwen3.5:4b` | 3.3 GB | 8 GB | Small, thinks before it answers |
| `granite4.2:8b` | 5.3 GB | 16 GB | Made for agents that use tools |
| `ministral-3:8b` | 6.0 GB | 16 GB | European, by Mistral; Italian among its languages |
| `qwen3.5:9b` | 6.6 GB | 16 GB | Thinks before it answers, many languages |
| `gemma4:12b` | 8.0 GB | 24 GB | By Google, thinks before it answers |
| `ministral-3:14b` | 9.1 GB | 24 GB | The big sister of the 8B |
| `gpt-oss:20b` | 13.8 GB | 32 GB | By OpenAI, the heaviest |

All of them are under the Apache 2.0 licence, as written in the catalog of Ollama (December 2026). The memory is our estimate: the model, what it keeps
in mind and Windows. The two Ministral want Ollama 0.13.1 or newer. From a command prompt the same download is `ollama pull granite4.2:8b`.

## How changes are kept safe

- **Risk levels.** *Safe* tools can run unattended. *Moderate* and *high-risk* tools ask for confirmation, also when scheduled.
- **Restore point first.** Before any change that is not safe, a Windows restore point is created; if that fails, nothing runs.
- **Precise undo.** History shows what every run changed. Where possible, **Undo** puts the previous values back: registry, services, power plans, Defender, firewall, TCP and DNS. What Windows did not accept is told. With automatic undo, a fix that made things worse is reverted by itself.
- **Protected services.** Defender, Windows Update, firewall, networking, audio, graphics and virtualization services are never touched.
- **High impact always asks.** Updaters, helpers and other services that something else needs are confirmed one by one, by a person.
- **One job at a time.** Only one job changes the PC at a time, across consoles and schedules.
- **Company rules** (Settings › Runs and safety):
  - block high-risk tools;
  - require a reason or ticket number;
  - confirm with the PC name;
  - **approval by a second person**;
  - maintenance window.
- **Local only.** The console listens on `127.0.0.1`, checks the `Host` and `Origin` headers, and accepts changes only with the token of the link opened at start. With accounts on, every route checks the permissions of the role; tests call every route with every kind of role.

## Installation

### One PC

| Requirement | Notes |
|---|---|
| Windows 10 or 11 | PowerShell 5.1, included in Windows |
| Python 3.9 or newer | Standard library only. The setup and the launcher install it for all users when it is missing |
| Administrator rights | Needed to apply fixes; without them the console is read-only |
| A modern browser | Edge or Chrome |
| For the agents | Nothing more; a model is optional: see [What they need](#what-they-need) |

**With the setup**, `WindowsMaintenanceManager-Setup-<version>.exe` (built for every release; `tools/build_installer.ps1`
makes one by hand):

1. choose the language, which is also the one of the console;
2. the setup shows what the PC needs and downloads Python from python.org if it is missing;
3. it closes an open console, installs in `C:\Program Files\WindowsMaintenanceManager`, puts the shortcuts on the desktop
   and in the Start menu, and opens the console.

Nothing changes when a maintenance is in progress or the new version does not work on this PC. For a silent installation:
`/VERYSILENT /LANG=italian /TASKS="desktopicon,autostart" /LOG=setup.log`. Without `/LANG` the console asks the language at
its first start.

**From the folder**: copy it to the PC, or clone this repository, and double-click **`start_wmm.bat`**. It finds or installs
Python, installs or updates the protected copy in Program Files (UAC prompt), puts the shortcut on the desktop, runs the
health check and opens the console.

Every start repeats these checks: if Python was removed it is installed again, and scheduled tasks that pointed to it are
mended.

To look around without changing anything:

```
python wmm.py --preview
```

### Many PCs

Every release has an MSI, `WindowsMaintenanceManager-<version>.msi`, for Group Policy and Intune. It wants Python 3.12 installed for all users:

```
msiexec /i WindowsMaintenanceManager-<version>.msi /qn CONFIG="\\server\share\wmm-config.json" BACKGROUND=1
```

The details (Entra ID, roles, central server) are in the [administrator manual](docs/manuale-amministratore.md).

### Updates

Settings › This agent looks for new versions on GitHub. **Update now** does everything, in about a minute:

1. it downloads the version, checks its checksum and tries it with the Python of this PC, before anything changes;
2. the console closes, the databases are copied and the program is replaced as a whole;
3. the new version starts and has to answer. If it does not, the previous one comes back with its data.

**Go back to version …** returns to the version you had before. Copies installed with the MSI update with the MSI, whose
signature is checked too. A copy started from the project folder is updated with git and `start_wmm.bat`.

### Uninstallation

From **Settings › This agent › Uninstall**, or from Windows › Settings › Apps › Installed apps: the program is listed there however it
was installed. Both say no when a maintenance is in progress.

| Goes | Stays |
|---|---|
| The program, its shortcuts, its consoles | The changes made to Windows: undo first, from History, the ones you do not want |
| Its tasks in Task Scheduler, the background agent | History, settings and backups (`dati`), unless you ask to delete them too |
| Its firewall rules and the decoy files | Python, Ollama and its models, and the programs you left without internet (Network › Programs gives it back) |

Without questions, for scripts and for Intune (the data stays unless the option says otherwise):

| Installed with | Command |
|---|---|
| The setup | `"C:\Program Files\WindowsMaintenanceManager\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES` and, for the data, `/DELETEDATA` |
| The MSI | `msiexec /x WindowsMaintenanceManager-<version>.msi /qn` and, for the data, `DELETEDATA=1` |
| `start_wmm.bat` | `python "C:\Program Files\WindowsMaintenanceManager\wmm.py" --uninstall --quiet` and, for the data, `--delete-data` |

A copy that only runs from its folder is not installed: close it and delete the folder.

## First steps

1. **Dashboard › Scan everything.** In one to three minutes every area has a score, and the scan changes nothing.
2. **To do now** and **Recommendations.** Start from the high-impact ones. Press **Why?** to understand, then **Apply**.
3. **Agents › Turn on the agents.** Read the list, choose how much they may do alone, press **Look now**.
4. **Reports.** Download the report for the customer, or the before/after of the visit.
5. **Schedules.** Make maintenance automatic, for example a cleanup every week or a copy of your files every day.
6. **Settings › Overview.** See at a glance what is missing: alerts, backup, protection.

## The console, page by page

| Section | Pages |
|---|---|
| **Overview** | Dashboard · Recommendations · Agents (today, the team, register, notes and tasks, models) |
| **Optimize** | Performance · Cleanup · Storage · Startup & Apps · Applications · Services |
| **Health** | System Integrity · Security · Updates & Drivers · Network |
| **System** | Hardware · Event Viewer · Task Manager · Registry · Network scanner |
| **Operations** | Toolbox · Activity · Playbooks · Schedules · PCs · Company centre · Scripts · History · Reports |
| **Help & settings** | Support · Settings · Users and roles |

Conveniences:

- **One search** (Ctrl K) for pages, tools, single settings, programs and answers, in English or Italian, with everyday words.
- **Icon next to the clock**: how the PC is, what is running, the quick tune-up, the profiles. It can be hidden.
- **What is running** in one line on every page, with the time left.
- **Two pages side by side**, and pages seen before that come back at once.
- **Pinned and recent pages** at the top of the menu; the ones opened rarely wait under More.
- **Simple words first**: every technical tool has a plain name, with the technical one a touch away and found by the search. A glossary explains the words that remain.
- **Cards you arrange**: move and resize the cards of each page, with the mouse or the keyboard.
- **Simple mode**, which hides the pages for experts.
- **Keyboard and screen reader**: everything can be done without a mouse; each control has a name and the colors have enough contrast.
- **Phone and tablet**: every page fits a small screen, and a paired phone has its own console (paired from the page PCs) with the areas, the
  safe tools, what is running and what ran.
- **Themes**: light and dark, high contrast, color-blind friendly colors, larger text.
- **The whole interface in English or Italian**, asked at the first start.
- **Tables** with search, filters, saved views, column choice, row selection with bulk actions, and export to CSV, JSON and Markdown.

**Settings** come in six groups, with a search that finds a single option:

| Group | Sections |
|---|---|
| Personal | My account, Appearance, Behaviour, Dashboard, Guides and shortcuts |
| Alerts | Sounds and desktop alerts, Alert channels (e-mail, Telegram, webhook) |
| Maintenance | Runs and safety, Automation, Schedule defaults, Start-up |
| Security and access | Accounts and passwords, Company sign-in, API tokens, Protection, Privacy |
| Organization and integrations | Organization and reports, Connections and console, Integrations |
| System and data | This agent, Backup of your files, Data and backup |

## Automation

- **The twenty agents**, described [above](#the-agents).
- **Schedules** in Windows Task Scheduler, run as SYSTEM even with the console closed. They can run once, daily, weekly or monthly, at startup, at sign-in, or **when the PC is idle**.
- **Playbooks and routines**: several tools in a row, such as "Quick tune-up" or "Full maintenance".
- **Rules "when this happens, run a tool"**: for example, when the disk is almost full, clean the temporary files. Rules run only safe tools.
- **Profiles** (Game, Work, Quiet) that start with a program and put everything back when it closes.
- **Goals**, with an alert when they are not met.
- **Nightly program updates** with winget, except the programs you exclude.
- **Copy of your files** to another disk or a NAS: only new and changed files, nothing deleted at the destination.
- **Alerts** by e-mail, Telegram, Teams, Slack or Discord, with quiet hours, routing per alert type, and incidents to take charge of.

## In a company

- **Accounts and roles.**
  - Five built-in roles: Administrator, Technician, Operator, Viewer, Auditor.
  - Custom roles with more than 100 permissions: what each role sees, runs and manages. The shared pages (Dashboard, History, Reports, Agents...) tell only about the areas of the role.
  - An agent never does alone what the person who allows it could not run.
  - Two-step verification, password policies, sessions.
  - Temporary roles that end by themselves, and periodic access reviews.
- **Company sign-in** with Microsoft Entra ID (OpenID Connect with PKCE) or Windows and Active Directory accounts. The role comes from the groups.
- **Tamper-evident audit log**, hash-chained and verifiable, forwarded to a SIEM (syslog) or a webhook.
- **Central server**: every PC contacts it over HTTPS with a pinned certificate, also from other offices. From the server you manage:
  - hardware and software inventory, and assets;
  - a software catalog with winget;
  - Windows Update rings;
  - compliance baselines with their fixes;
  - **campaigns** with a deadline and progress;
  - a ranking of the PCs that need attention first;
  - an executive PDF report.
- **Several clients** (MSP): every PC belongs to a client, and a technician can be limited to their own clients.
- **Backup and move of the server**: one password-encrypted file. The PCs follow the server to a new address without enrolling again.
- **Linux too**: the central server of Linux Maintenance Manager can manage these PCs, remote desktop included.
- **Integrations**: tickets in Jira, ServiceNow or GLPI, scoped API tokens, and a PowerShell module (`tools/WMM.psm1`).

## Data and privacy

Everything stays on the PC, in the `dati` folder next to the program:

| File | Content |
|---|---|
| `dati/wmm.db` | History: scans, runs with the values they changed, schedules, the rounds, conversations and notes of the agents |
| `dati/accounts.db` | Users, roles, sessions, audit log, tokens, approvals |
| `dati/central.db` | Central server (only on the PC that hosts it) |
| `dati/recorder.db` | What slowed the PC, seven days (only if it is on) |
| `dati/db-backups/` | Copies of the databases made before every schema upgrade |
| `dati/backups.json`, `dati/backup_history.json` | Backup profiles of Storage › Backup (passwords protected with DPAPI) and the last 500 runs |
| `dati/app_settings.json`, `dati/integrations.json` | Settings |
| `dati/*.json` | Network, Wi-Fi and alert history, snapshots; can be encrypted with DPAPI |

Nothing leaves the PC, except:
- the network tests you start;
- Windows Update and winget, when you use them;
- the alerts and integrations you set up;
- the check for new versions, when it is on;
- what you write to the agents, only if you choose a model outside the PC, and the words of a doubt they look up on Microsoft Learn and Super User, without
  names, folders, addresses and keys;
- the download of a model, done by Ollama when you ask for it.

**Offline mode** turns off everything that uses the internet. The agents then go on with their playbooks and with a model of this PC.

## Command line

```
python wmm.py                       start the console (asks for administrator rights)
python wmm.py --preview             read-only console: changes are simulated
python wmm.py --port 9000           another local port (default 8765, or the one in Settings)
python wmm.py --no-browser          do not open the browser
python wmm.py --install             install or update the protected copy in Program Files
python wmm.py --auto-install        install or update, then start the installed copy (used by start_wmm.bat)
python wmm.py --background          background agent: schedules, alerts and central server without a console
python wmm.py --uninstall           remove the installed copy (it asks first; --quiet does not, --delete-data deletes the data too)
python wmm.py --install-background  install the background agent task (as administrator)
python wmm.py --apply-config FILE   apply a configuration backup (silent installations)
python wmm.py --run-schedule ID     run a schedule and exit (used by Task Scheduler)
python wmm.py --sandbox-test        try every fix in Windows Sandbox, with its check and its undo
```

The original command-line tool `ottimizza_pc.py` (Italian) is still included and works on its own; the suite reuses its logic.

## API

The console uses a local JSON API (`/api/v1/…`). Scripts and integrations call it with an API token. The full description, with the permissions of every route, is in [docs/openapi.json](docs/openapi.json); the console also serves it at `/api/v1/openapi.json`. Examples are in [docs/api.md](docs/api.md).

## Architecture

```
start_wmm.bat            launcher: finds or installs Python, installation, start (--hidden: no window)
wmm.py                   entry point (console, installation, schedules, background agent)
ottimizza_pc.py          original maintenance engine, reused by the suite
wmm/
  prepare.ps1, setup.py    finds or installs Python; what setup, starts and uninstallation put in order
  swap.py, uninstall.py    replaces the program as a whole, with the way back; removes it, whatever put it on the PC
  agent/                 the work on the PC
    actions.py           catalog of the 372 tools, playbooks
    collectors.py, inventory.py   data of the areas; advisor.py scores and recommendations
    tools*.py            the fixes and the reports
    jobs.py              one job at a time, automatic undo
    verify.py, undo.py, exact.py  the check before and after; the values changed and how they go back
    agents/              the twenty agents: roster.py and playbook.py (who they are, what they know), rounds.py, coordinator.py and
                         supervisor.py (a round, its order, what may start alone), gains.py and register.py (what it brought, the way
                         back), chat.py and research.py (conversations and doubts), models.py and pool.py (models, the recommended ones)
    scheduler.py         Task Scheduler (also "when the PC is idle")
    accounts.py, governance.py, sso.py   accounts, roles, approvals, tokens, company sign-in
    areas.py                             which areas a role sees, for every shared answer
    central.py, centralmove.py   central server, clients, campaigns, backup and move
    migrations.py        versioned databases, copied before every upgrade
    store.py             SQLite history
  data/playbooks/        what each agent knows, in JSON
  server/                HTTP server and API (api.py, accounts_api.py, enterprise_api.py, routes*.py,
                         permissions.py, openapi.py)
  web/                   console: HTML, CSS, JavaScript without a build step, SVG charts, Italian
packaging/, tools/       MSI (WiX), setup, release, docs, type check
tests/                   unit, API, permission and browser tests (Playwright), real installations (tests/setup)
docs/                    manuals, OpenAPI
```

## Development

```
python -m unittest discover -s tests -t .   every test (also in a browser when Playwright is installed)
python -m ruff check .                     lint
python tools/typecheck.py                  type check: no file may get worse
python tools/build_docs.py                 rebuild docs/openapi.json after changing a route
python wmm.py --preview                    try the console without changing the PC
```

On GitHub every change goes through:
- unit and API tests;
- the permission matrix on every route;
- browser tests (every page, the Italian text, the sign-in and approval flows);
- lint and types;
- the MSI, built and used for real: installation, update, removal with and without the data;
- the setup, used for real on a Windows without Python: installation, start, update, repair, removal; then the copy made without the setup, and its removal;
- the agents, on a real Windows: they clean, change settings and put them back.

`main` accepts only changes whose checks are green.

The tests use temporary folders and mock PowerShell, Task Scheduler and the registry, so they never change the system. The JavaScript has no build step: edit the files in `wmm/web` and reload the page.

To publish a version: Actions › Release › Run workflow (or push a tag such as `v2.30.0`). With the repository variable
`AUTO_RELEASE` set to `true`, every new version that reaches `main` is published by itself.

## Troubleshooting

| Problem | Fix |
|---|---|
| *Python was not installed* | Without internet, install Python 3.9 or newer from python.org choosing *for all users*, then start again |
| The address is not `127.0.0.1:8765` | Another program uses that port: the console took a free one. Choose yours in Settings › Connections and console |
| *This window is not connected* | Click **Request access** and answer **Yes** on the desktop of the PC, or open the link printed in the WMM window |
| *Read-only* | Click **Restart as administrator** and approve UAC |
| Schedules refused | Run from Program Files and install Python for all users (see the health check in Settings) |
| *Scan incomplete* | Some data needs administrator rights: scan again as administrator |
| The agents do nothing alone | They need administrator rights and at least one of them on **Safe things** or **Reversible**. **Agents › Today** says why each thing was put off |
| *To download them you need Ollama* | Install Ollama, open it, then press **Look again** in Agents › Models. WMM looks for it at `127.0.0.1:11434` |
| The answers of a model take minutes | The model does not fit in the graphics card, or the PC has little memory: choose a smaller one, or go on without a model |

## Documentation

- [Administrator manual](docs/manuale-amministratore.md) (Italian): company installation, MSI, roles, Entra ID step by step, central server, clients, moving the server, migrations
- [User guide](docs/guida-utente.md) (Italian)
- [API and OpenAPI](docs/api.md) (Italian)
- [What changed in every version](CHANGELOG.md)
