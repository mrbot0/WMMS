"""Release notes shown in the console ("What's new") and served by /api/v1/changelog."""

CHANGELOG = [
    {
        "version": "2.30.1",
        "date": "2026-12-28",
        "title": "Free standby memory works",
        "highlights": [
            "The step Free standby memory had never worked: the program asked Windows for the permission in the wrong way and was always refused",
        ],
        "changes": [
            "Because of it the quick maintenance and the routines that contain it ended with an error even when everything else had gone well",
        ],
    },
    {
        "version": "2.30.0",
        "date": "2026-12-28",
        "title": "The agents do more by themselves, write it down and can put it back",
        "highlights": [
            "A new choice for each agent, Reversible: besides the safe things it does alone 29 more actions, which are settings written down before they change and caches that the programs make again",
            "Agents › Register: every action with its reason, who decided it, the value before and after and what it brought. One button puts back one action, another the whole round",
            "Agents › Models: eight recommended models to download from the page, with the one that suits this PC marked",
        ],
        "changes": [
            "A round reads three areas at a time, does first what brought more on this PC, and reads again the areas it changed",
            "A setting that did not help is put back by the agent itself; after two bad results the agent stops and tells you",
            "Undo covers Defender, firewall, TCP and DNS too, and says when Windows did not take a value back",
            "Updates, services, programs of others and what sends something of yours to another company still always ask",
            "The README and the manuals describe the twenty agents, what they need and the recommended models",
        ],
    },
    {
        "version": "2.29.0",
        "date": "2026-12-28",
        "title": "The program can be removed, whatever put it on the PC",
        "highlights": [
            "Settings › This agent › Uninstall: it says what goes and what stays, then the console closes and the program is removed",
            "The copy installed with start_wmm.bat is now listed in Windows › Installed apps too, with an uninstaller of its own: before, only the setup and the MSI could be removed",
        ],
        "changes": [
            "History, settings and backups stay unless you ask to delete them: without them the changes made to Windows can no longer be undone from the console",
            "The uninstallation says no while a maintenance is in progress, instead of cutting it halfway",
            "The MSI closes the consoles and removes schedules, firewall rules and decoy files, can be removed on a PC where Python is gone, and an update with it no longer deletes the background agent",
            "For scripts and Intune: /DELETEDATA with the setup, DELETEDATA=1 with the MSI, python wmm.py --uninstall --quiet for the copy without setup",
            "Started from its own page of the programs, the uninstaller no longer closes itself together with the console",
        ],
    },
    {
        "version": "2.28.2",
        "date": "2026-12-28",
        "title": "The Auditor can make the reports again",
        "highlights": [
            "With accounts on, the Full report and the report of one area work for the Auditor too: they were refused",
        ],
        "changes": [
            "The Auditor reads the last scan of an area and nothing more: no page of an area, no scan and no tool",
            "The pages of the categories no longer say 0 open improvements to a role that does not see the Recommendations: they leave the number out",
            "The console no longer asks for programs and new versions on behalf of a role that may not know them",
            "The titles of the reports and the last English words in those of Security, Storage and System Integrity are in Italian",
        ],
    },
    {
        "version": "2.28.1",
        "date": "2026-12-28",
        "title": "The shared pages show only the areas of your role",
        "highlights": [
            "With accounts on, a role made by you that does not see some areas no longer reads about them in Dashboard, History, Recommendations, Reports and the other shared pages",
            "Those pages say it: You see only the areas your role allows. The roles that come with the console see what they saw before",
        ],
        "changes": [
            "The agent decides it, not the page: scores, improvements, runs with their logs, exports, goals, Boost, the summary PDF and the periodic report on screen follow the role",
            "The overall health of such a role is the average of the areas it sees, and a page never says that the whole PC is in order to someone who sees only a part of it",
            "The pages of the categories, like Health and Optimize, and some titles of the reports are in Italian too",
        ],
    },
    {
        "version": "2.28.0",
        "date": "2026-12-28",
        "title": "Twenty agents with a name, and you can talk with them",
        "highlights": [
            "Twenty agents instead of three, each with its name, its part of the PC and its own playbook: Vesta for the space, Sherlock for the crashes, Marconi for the internet, Scudo for the antivirus and the others",
            "Talk with one of them or with the whole team: ask how something is, have it checked, give an order or a task for every week. Whoever knows about it answers",
            "They think with the model you choose, on this PC (Ollama, LM Studio, llama.cpp, Jan, GPT4All) or outside (Claude, OpenAI, Gemini, Mistral, Groq, OpenRouter or your own server), and work without one too",
            "When an agent is not sure it looks the answer up on Microsoft Learn and Super User, says where it found it and writes it in its notes, so the next time it knows",
        ],
        "changes": [
            "The page Agents has four tabs: Today, The team, Notes and tasks, Models. What you allowed to the three agents of before is allowed to those who took over their work",
            "What an agent does alone is still decided by the rules and by you, never by a model: eleven safe things, and only if you allow them. Updates, services and programs of others always ask",
            "Names of people, networks and folders, addresses, serial numbers and keys are taken out of what goes to a model outside this PC, also when Ollama runs it on its own servers. At most 200 requests a day; your keys are kept encrypted",
            "Without internet the doubt is written down and looked up later. Notes are kept for six months and you can delete them one by one",
            "Each person sees only their own conversations, tasks and what they had looked up; an agent reads and proposes only what their role allows",
            "Settings › Connections can turn off the models outside this PC and the searches of the agents",
        ],
    },
    {
        "version": "2.27.0",
        "date": "2026-12-28",
        "title": "The first agents: they look, propose, and do alone only the safe things you allow",
        "highlights": [
            "The new page Agents: one for Storage, one for Network and one for Security. Once a day, while nobody uses the PC, each one compares its area with its playbook and proposes what helps",
            "Each proposal says why, what you gain, what you may notice and how to go back; you answer Do it or No, and a no lasts thirty days",
            "If you allow it, an agent does nine safe things by itself, one at a time, and checks each one: after two bad results it stops and tells you",
        ],
        "changes": [
            "The agents are off until you turn them on, and Stop them all is always on the page. Updates, services, programs of others and what cannot be undone always ask you",
            "They wait when you are in a call, use the whole screen or run on battery, while Windows Update works, and outside your maintenance window",
            "What the agent knows shows its whole playbook: you can hold an action back or never have it proposed",
            "History says which runs were of an agent, for which reason and who said yes",
            "At the end of every installation there is a shortcut on the desktop, also when you install without the setup. If you delete it, the updates do not bring it back",
            "In Italian: the reasons of the recommendations that contain a figure are translated too, and a few words were translated twice (Date was shown as Dati)",
            "The activity log sent to the event log of Windows (Settings › Integrations) really gets there: before, nothing was written",
            "An antivirus scan that was never done is no longer shown as billions of days old",
        ],
    },
    {
        "version": "2.26.0",
        "date": "2026-12-27",
        "title": "The language at the first start, and a setup that takes care of everything",
        "highlights": [
            "The first time you open the console it asks the language, English or Italian, and uses it everywhere: pages, phone, alerts, report and the icon next to the clock",
            "A real setup in English and Italian: it finds Python or downloads it from python.org, closes the open console, installs and opens it again",
            "Every start puts right what it needs: a Python that was removed is installed again, and the scheduled tasks that pointed to it are mended",
        ],
        "changes": [
            "Settings › App › Language of this PC changes the choice later; each browser and each user can still have their own",
            "Python runs its installer only when both its checksum and its signature are the ones of python.org",
            "The setup changes nothing when a maintenance is in progress, Python cannot be installed or the new version does not work on this PC",
            "Opening the console when it is already open shows it instead of an error, and when another program uses its port it takes a free one",
            "The shortcuts have an icon and open the console without a black window; if something stops the start, a message says what",
            "Uninstalling removes tasks, firewall rules and shortcuts, and asks whether to delete history and settings too: without an answer they stay",
            "The definition of a scheduled task is protected while Windows reads it: no other program can put a different one in its place",
        ],
    },
    {
        "version": "2.25.1",
        "date": "2026-12-26",
        "title": "The cards of a page, fixed: they move and resize without breaking it",
        "highlights": [
            "While you drag a card the page stands still: a blue line shows where the card goes, and it moves when you let go",
            "The cards no longer grow without end, cover each other or stretch: the ones you do not move stay as they are",
        ],
        "changes": [
            "The corner of a card shows the new size with a frame and applies it when you let go; Esc leaves everything as it was",
            "A page that is read again while you drag no longer stops the drag halfway",
            "The arrangements made with 2.25.0 are kept, and on a narrow window the cards arrange themselves like the rest of the page",
            "An error from the agent is in Italian too when it ends with its code, like (HTTP 409)",
        ],
    },
    {
        "version": "2.25.0",
        "date": "2026-12-26",
        "title": "For everyone: simple words, cards you arrange, the whole console with the keyboard and on a phone",
        "highlights": [
            "Every tool with a technical name now has a simple one; the technical name is a touch away, and the search knows both",
            "Move and resize the cards of a page with the mouse or the keyboard, and put them back when you like",
            "The console works with the keyboard alone and with a screen reader, and every page fits a phone and a tablet",
        ],
        "changes": [
            "On the phone paired with this PC: a page for each area with its improvements, all the safe tools with a search, the scan of an area, what is running with the time left and what ran, in Italian too",
            "Settings › Appearance › Show technical names brings the technical names back everywhere",
            "Dialogs keep the focus and give it back, the arrows move among tabs and choices, and what changes on the page is said aloud",
            "On a narrow screen the menu opens over the page, the wide tables become lists and the buttons used less fold under one",
            "Texts, badges and icons with weak colors are now readable in the light and in the dark theme",
            "When your rules ask for a reason before a change, the phone asks for it too, and it is written in the audit log",
            "The names of the accounts of this PC are never sent to the phone",
            "The working copy of the Windows list of who used the camera and the microphone is made in a folder closed to other people from the first moment",
        ],
    },
    {
        "version": "2.24.0",
        "date": "2026-12-26",
        "title": "Finding the way: a shorter menu, one search for everything, two pages side by side, an icon next to the clock",
        "highlights": [
            "One search (Ctrl K) for pages, tools, single settings, programs and answers: in your language, with everyday words and small typing mistakes",
            "An icon next to the clock: how the PC is, what is running, and the quick tune-up one click away",
            "What is running stays in sight on every page, with the time left",
        ],
        "changes": [
            "Shorter menu: the pages opened rarely wait under More, and you choose which ones stay in sight",
            "Two pages side by side: a second page beside the first, with a line to drag and a button to swap them",
            "The search has filters (pages, tools, settings, programs, guides), says how many results there are and points at the setting you chose",
            "Pages seen before come back at once while their data are read again, and keep your place; the first time, grey blocks in the shape of the page and the reason of a long wait",
            "The time left of a run comes from how long the same tools took on this PC; when a step takes much longer than usual, no number is shown",
            "The icon follows its setting (Settings › Start-up); with the accounts turned on it only opens the console",
            "The tips of the pages and some words of Task Manager are now in Italian too",
        ],
    },
    {
        "version": "2.23.0",
        "date": "2026-12-26",
        "title": "Support: printers, tests of the devices, time of use, a USB drive for emergencies",
        "highlights": [
            "Printers on one page: what each one needs, its documents, the default one, a test page",
            "Try the screen, the keyboard, the audio, the microphone and the webcam, then copy the results",
            "A USB drive that repairs the PC the day it no longer starts, with a simple menu",
        ],
        "changes": [
            "Printers (Hardware): paper, ink, door open or not reachable in plain words, with what to do; pause, cancel and empty the queue",
            "The default printer, and a network printer that was removed, can be put back with Undo",
            "Try the devices (Hardware): six tests in the page, nothing is sent or kept but what you answer",
            "Time of use (Performance): how long each person uses this PC and with which programs, off until you turn it on, only on this PC",
            "When the PC was on, day by day, and the time Windows itself counts for each program",
            "Rescue drive (Disks & integrity): the program of Windows makes it, the console adds a menu and the drivers of the network and the disks",
            "A new tool turns the recovery environment of Windows back on",
        ],
    },
    {
        "version": "2.22.0",
        "date": "2026-12-26",
        "title": "Privacy, programs and updates: who uses the webcam, several programs at once, a new PC",
        "highlights": [
            "Who used the webcam, the microphone and the location, when and for how long, and what each app may do",
            "Uninstall several programs together, with what they leave behind",
            "A new PC: the programs you want in one go, and Wi-Fi, printers and preferences from the old one",
        ],
        "changes": [
            "Privacy (Security): every use of webcam, microphone and location in the last 30 days, and the permissions of the Store apps on one page, with a block for everyone",
            "Was my password stolen? The password never leaves the page: only five characters of its fingerprint do",
            "Quarantine for the suspicious programs: closed, scrambled in a closed folder, and back in place with one click",
            "Applications: tick the programs to remove, they go one after the other and the leftovers are listed at the end",
            "New PC (Applications): six groups of programs installed with winget, and a file with a password to move from the old PC",
            "Installed updates (Updates): remove the one that broke something, after a restore point, and pause the next ones",
            "Copy of the drivers (Updates): keep the ones that work, also on a USB drive, and put back only those you choose",
            "The apps of the Store have the name you see in Start, also in the traffic of the network",
        ],
    },
    {
        "version": "2.21.0",
        "date": "2026-12-26",
        "title": "The network of the house: who uses the internet, where the delay starts, the other PCs",
        "highlights": [
            "Which program used the internet in the last month, and no internet for the one you choose",
            "Why is it slow? The way to a site, router by router, says whether the delay is at home, at your provider or far away",
            "Turn on another PC, measure the speed between two of them, give the Wi-Fi to your guests with a code",
        ],
        "changes": [
            "Programs (Network): what each program received and sent in a day, a week or a month, and right now",
            "No internet for one program: a rule of Windows Firewall, never for the programs of Windows; Undo and Allow again put it back",
            "Connection (Network): the path to a site in about six seconds, with the step where the delay or the loss begins",
            "Encrypted DNS with Cloudflare, Quad9 or Google: tried before the change and checked after it; if the sites are not found everything goes back",
            "At home (Network): the speed between two PCs without the internet, with what holds it back: cable, router or Wi-Fi",
            "Wake on LAN: turns on another PC of the network and waits for it to answer; and lets this one be turned on",
            "The Wi-Fi as a QR code for the phones of your guests, also on paper",
            "Changing page while the one before is still loading no longer brings the old one back",
        ],
    },
    {
        "version": "2.20.0",
        "date": "2026-12-26",
        "title": "Faster and roomier: what slowed the PC, one-click profiles, move and find files",
        "highlights": [
            "What happened at 15:32? The PC remembers what was busy and which program did it, for seven days",
            "Game, Work and Quiet: one click, or together with a program, and everything goes back at the end",
            "Move heavy games to another disk, find any file, see who keeps it locked, recover an earlier version",
        ],
        "changes": [
            "Slowdowns (Performance): choose a day and a time, or click the chart; the slow moments of the day with the program behind each one. The recordings stay on this PC and can be turned off or deleted",
            "Electricity: kWh and euro in a month, with the price you set, and the hours the PC is on for nothing. It is an estimate",
            "Profiles: Game, Work and Quiet, by hand or when a program opens; no program is closed and no service is stopped",
            "Speed in points: processor, memory, disk and the opening of a program, compared with the measure before; Boost can measure before and after",
            "Why a game stutters (with PresentMon by Intel): frames per second, stutters and what was busy at that moment",
            "Stress test: full load with a temperature limit; it stops at the limit, at the first wrong calculation or when the page is closed",
            "Move to another disk (Storage): the folder is copied, compared and replaced by a link, so games keep working; Move back undoes it",
            "Find files (Storage): the whole disk by name in an instant, which program keeps a file locked, and its earlier versions from the restore points",
            "The text of the red buttons is readable again",
        ],
    },
    {
        "version": "2.19.0",
        "date": "2026-12-26",
        "title": "Clearer: what to do now, in your language",
        "highlights": [
            "To do now: the dashboard opens with the one thing that matters most and its button",
            "Undo in the message after a change, and the outcome of every run in one sentence",
            "Technical words explained when you rest on them, dates and short texts in the language of the console",
        ],
        "changes": [
            "To do now (dashboard): a pending restart, a full C:, antivirus or firewall off, an old check, then the most useful improvement. One card, one button, Later hides it until tomorrow",
            "Boost moved near the top, next to it; the ten checks open on request",
            "Since your last visit: what ran by itself, space freed, failures, programs installed or updated, areas that changed",
            "Undo in the message: startup items, services, registry values, process priority and every tool that changed something it can put back",
            "The outcome of a run in one sentence: fixed, already fine, still there, freed, not everything worked",
            "Glossary: more than 40 technical words underlined with dots, explained in plain words when you rest on them or tap them; Settings > Appearance turns it off",
            "Areas not checked for a week are scanned by themselves, one at a time (administrator only; Settings > Behaviour changes it)",
            "Dates, times and decimals follow the language of the console; the Italian check now covers short texts too",
            "The top bar no longer cuts the title on medium windows: extras give way first",
        ],
    },
    {
        "version": "2.18.0",
        "date": "2026-12-26",
        "title": "An update of the console that cannot leave it broken",
        "highlights": [
            "Update now, in Settings › This agent: the console downloads the new version, checks it, tries it, replaces itself and opens again on the same page, in about a minute.",
            "If the new version does not start, the previous one comes back by itself, with the databases as they were, and the console says why.",
            "Go back to the previous version with one click, also days later.",
        ],
        "changes": [
            "The program is replaced with two renames: there is no moment in which it is half copied. start_wmm.bat uses the same way.",
            "What changes in the new version is shown before you install it.",
            "An update waits for the end of runs and schedules, and is refused in the project folder, which is updated with git.",
            "Releases can be published by hand from GitHub (Actions › Release) or by themselves when AUTO_RELEASE is on. No release had ever been published, so the update had nothing to find.",
            "New routes: GET /update/status and POST /update/back.",
        ],
    },
    {
        "version": "2.17.0",
        "date": "2026-12-26",
        "title": "Boost, programs that can be closed, and services that ask first",
        "highlights": [
            "Boost on the dashboard: ten checks on what slows this PC down (programs in memory, services, start-up, disk space, TRIM, processor speed, game recording, "
            "Edge, uploads, page file). Each reads the state of the PC first and proposes only what is not right, then shows the figures before and after.",
            "Task Manager › Can be closed: the running programs are analysed with everything they started, and the useless ones can be closed. "
            "Nothing with a window open is ever proposed.",
            "Updaters, helpers, makers' utilities and other programs' services or processes never change without your confirmation, one by one: "
            "not from the page, not from a schedule, not from the API.",
        ],
        "changes": [
            "Services say what you lose, what else needs them, and whether the program really has an update task: before, the page promised it without checking.",
            "On a Windows in Italian (and other languages) turning services off had no effect: the start type was read by its English label. Fixed.",
            "After a change the start type is read back: a service its program protects or turns on again is reported, not counted as done.",
            "Restore modified services no longer fails on services that do not exist any more, such as the old versions of Google Updater.",
            "Live tables (Task Manager) keep the scroll position, the search box and the focus when they refresh.",
            "New tool: Close programs you are not using. New routes: GET /boost, GET /processes/audit, POST /processes/audit/end; "
            "POST /services/audit/apply wants the high-impact names in \"confirmed\" (409 otherwise).",
        ],
    },
    {
        "version": "2.16.0",
        "date": "2026-11-29",
        "title": "Remote desktop through the central server",
        "highlights": [
            "A technician at the console of the central server (Linux Maintenance Manager) can open a remote desktop "
            "session to this PC, also behind NAT: the PC connects out to the centre with the pinned certificate and a "
            "one-time token, and joins its own Remote Desktop (RDP) on localhost to it for the time of the session.",
            "Only with the level 'everything' in Settings, and only when Remote Desktop is already on in Windows: WMM "
            "never turns it on by itself, and the person still signs in with a Windows account of this PC.",
        ],
        "changes": [
            "New job remote_desktop of protocol v2; the session lasts at most 4 hours and ends when either side closes.",
        ],
    },
    {
        "version": "2.15.0",
        "date": "2026-11-28",
        "title": "Central server: protocol v2, for one centre with Linux Maintenance Manager",
        "highlights": [
            "The PC tells the central server which version of the protocol it speaks (v2). The central server of Linux "
            "Maintenance Manager manages these PCs together with Linux machines, and imports the backup of this server.",
            "A central server that speaks v2 may set a few company rules on this PC: maintenance window, high-risk block, "
            "reason, confirmation with the PC name, approvals, automatic rollback, data retention, organisation name and "
            "offline mode. Only with the level 'everything' in Settings, each value checked as if typed here.",
        ],
        "changes": [
            "Jobs of a kind this PC does not know (tools, packages, modules, access of Linux machines) are refused with the "
            "reason, instead of reaching the runner.",
            "With the central server of WMM nothing changes: it ignores the version and keeps sending the jobs of 2.12.",
        ],
    },
    {
        "version": "2.14.0",
        "date": "2026-11-09",
        "title": "Services: an analysis of this PC instead of a fixed list",
        "highlights": [
            "Disable unnecessary services now analyses the services of the PC it runs on: what each one is, who makes it, where its program lives, "
            "how much memory it takes, and what the PC has (printers, Bluetooth, fingerprint reader, smart card reader, scanner, Xbox app, Phone Link, SSD).",
            "It turns off telemetry, updaters of other programs left running all day (set to Manual: the programs still update themselves), "
            "risky services such as Remote Registry, Telnet and SNMP, and services for hardware or apps the PC does not have.",
            "Services shows the analysis: why each service is proposed, its memory, the start type now and after; the safe ones are ticked, "
            "remote-control tools, programs in unusual folders and heavy services are there to review.",
        ],
        "changes": [
            "Never proposed: protected services, antivirus and security software, drivers and hardware tools, backup and sync, licences, VPNs, "
            "virtual machines, databases and anti-cheat.",
            "On company PCs (domain or MDM) updaters and remote management are left for IT to decide.",
            "Every change goes through the service backup and Restore modified services puts it back; Apply selected makes a restore point first.",
            "The three services of one particular PC (Aorus, Asus, Razer) are gone from the fixed list: vendor tools are judged by the analysis.",
            "New routes: GET /services/audit and POST /services/audit/apply (only services the analysis proposes).",
        ],
    },
    {
        "version": "2.13.0",
        "date": "2026-11-07",
        "title": "Backups in Storage",
        "highlights": [
            "Storage has a Backup tab: backups of the folders you choose to another disk or a NAS, as a copy, a mirror or dated archives, run by hand, every day or every week.",
            "Dated archives keep the versions you choose, can be encrypted with a password and can be browsed: restore every file or only the chosen ones, into a new folder or back to their place.",
            "Check a backup (every file read back), measure it against the free space at the destination, try it without writing anything; the history of every run.",
        ],
        "changes": [
            "New tool Run the backups that are due: schedule it every hour or when the PC is idle.",
            "The space analysis cards of Storage (folder map, duplicates, forgotten files, disk-full forecast) have their own tab.",
        ],
    },
    {
        "version": "2.12.1",
        "date": "2026-11-06",
        "title": "A clearer Settings page",
        "highlights": [
            "Every setting is a row: its name and explanation on the left, the control on the right; switches instead of checkboxes.",
            "Appearance and Behaviour split by topic; every section opens with its title and description; a compact side menu that scrolls by itself.",
        ],
        "changes": [],
    },
    {
        "version": "2.12.0",
        "date": "2026-11-05",
        "title": "Settings reorganized, a refreshed console and thirty everyday features",
        "highlights": [
            "Settings in six groups (Personal, Alerts, Maintenance, Security and access, Organization, System and data) with clearer names and an Overview that shows at a glance what is missing.",
            "Why is the PC slow right now, when the disk will be full, a folder map, duplicate and forgotten files, a step-by-step internet check, listening ports and browser extensions explained.",
            "Rules (when something happens, run a tool), goals with an alert, schedules when the PC is idle, nightly program updates with exceptions and a copy of your files to a disk or NAS.",
            "Every recommendation explains why, what it changes and how to undo it; tables can select rows, choose columns and save views.",
        ],
        "changes": [
            "Company: campaigns with a deadline on the central server, PCs that need attention first, temporary roles that end by themselves, access review, diagnostic package for the technician, inventory label with a QR code.",
            "Updates: end of support of this Windows and the calendar of the updates; reports: choose the sections to include.",
            "Console: pinned and recent pages in the menu, simple mode, a calmer and clearer look; the README explains what WMM is and does.",
        ],
    },
    {
        "version": "2.11.0",
        "date": "2026-11-05",
        "title": "Several clients on the central server, server backup and move, versioned databases",
        "highlights": [
            "Clients on the central server: for a provider that looks after several companies, every PC belongs to a client and a technician "
            "can be limited to the clients they look after.",
            "Backup and move of the central server: one file encrypted with a password; restored on another PC, the PCs follow it to the new "
            "address without enrolling again.",
            "Versioned databases: before an upgrade changes a database, a copy is kept in dati\\db-backups; if a step fails nothing changes.",
            "The MSI is built (and signed when the certificate is set) by GitHub with every release; MSI installations update with the MSI.",
        ],
        "changes": [
            "Quality: every API route is called by every kind of role in the tests, the console is checked in a browser (every page, the Italian "
            "text and the sign-in, role and approval flows), lint and type checks run on GitHub and main only accepts changes that pass.",
            "Documentation: an administrator manual and a user guide in Italian, and the OpenAPI description of the API (/api/v1/openapi.json).",
            "Italian: more than 100 phrases translated, among them the Company centre, the first scan and the security notes of programs.",
            "Fixed: a job could look finished before the agent was free again.",
        ],
    },
    {
        "version": "2.10.0",
        "date": "2026-11-05",
        "title": "Company centre: central server, company sign-in, approvals and compliance",
        "highlights": [
            "Central server: every PC of the company contacts one server over HTTPS (also from other offices), sends its summary and inventory "
            "and runs the jobs queued for it, within what that PC allows.",
            "Groups, assets and inventory: groups of PCs, asset tag, owner, location, warranty and licenses, hardware and software of every PC, CSV export.",
            "Software from a company catalog with winget, Windows Update rings, compliance baselines with a percentage and the fixes.",
            "Company sign-in with Microsoft Entra ID (OpenID Connect) or Windows and Active Directory accounts, approval by a second person, "
            "API tokens and a PowerShell module.",
        ],
        "changes": [
            "Security: HTTPS on the local network with a certificate made on this PC, encrypted data files, ransomware decoy files and "
            "controlled folder access, a tamper-evident audit log forwarded to syslog or the Windows log.",
            "Reliability: a background agent that runs as SYSTEM from boot, automatic undo of a fix that made things worse, tests on GitHub at every change, "
            "an MSI package for Group Policy or Intune.",
            "Operations: incidents to take charge of with escalation, tickets in Jira, ServiceNow or GLPI, and a monthly executive report as PDF.",
        ],
    },
    {
        "version": "2.9.0",
        "date": "2026-11-05",
        "title": "Accounts, roles and permissions, and much richer settings",
        "highlights": [
            "Accounts: turn them on in Settings › Accounts and security by creating the first administrator. From then on everyone signs in "
            "with a user name and password (and a 6-digit code with two-step verification), and every request is checked against their role.",
            "Users and roles, a page of its own: users with access hours, expiry, temporary passwords, lockout, sessions and bulk actions; "
            "roles that decide which pages are seen, which tools may run in every area and up to which risk, and what may be managed.",
            "Audit log of every sign-in, refusal and change, with filters and CSV export.",
            "Six new sections in Settings: My account, Accounts and security, E-mail/Telegram/webhook, App and connections, Runs and safety, Data and backup.",
        ],
        "changes": [
            "Alerts: SMTP presets, Telegram bot check and chat detection, a webhook for Teams, Slack or Discord, a test per channel, routing per "
            "alert, repeat interval, quiet hours, Italian alerts, a subject prefix, alerts to the users of chosen roles, and the history of what was sent.",
            "Connections: a proxy for the internet, offline mode or a switch per service, and the networks allowed to reach the phone console and the PC sharing.",
            "Runs: a maintenance window for scheduled fixes, a lock on high-risk tools, a reason or ticket number before changes, and confirmation with the PC name.",
            "Data: retention per kind of data, database check and compaction, configuration backup and restore, reset per group and a diagnostic file for support.",
        ],
    },
    {
        "version": "2.8.0",
        "date": "2026-11-05",
        "title": "Blue screens explained, a way back to a good day and the console on your phone",
        "highlights": [
            "Blue screens explained: the stop code of every crash read from its dump, what it means in plain words, what to do, and the drivers "
            "installed in the week before the first crash.",
            "Back to the last good configuration: choose a day when the PC worked well, see every startup value, service, task, hosts line, proxy "
            "setting and antivirus exclusion that changed since, and put back the ones you tick. One click undoes the return.",
            "The console on your phone: pair it once with a code shown on the PC, then read the state of the PC and run reports and safe fixes "
            "from the same network. The code never travels: every request is signed.",
            "An optional assistant: describe the problem in your words and Claude reads this PC with read-only reports, then proposes the fixes in "
            "order as buttons. It never runs a fix by itself.",
        ],
        "changes": [
            "Who slows the startup: boot times over 90 days and the programs, drivers and services Windows measured as slowing them; startup "
            "programs can be removed from startup right there and put back.",
            "Signs of a coming failure: hardware errors, disk retries and resets, file system damage, sudden power losses and blue screens counted "
            "week by week, with the disk and battery forecasts, and an alert when a sign grows.",
            "Suspicious programs: signature and location of every program running or starting with Windows, with optional VirusTotal lookups of "
            "their fingerprints (never the files).",
            "The same reports or safe fixes on several PCs at once, with one table of results and checks.",
            "A periodic report by e-mail or Telegram, in Italian or English: scores, fixes and their checks, failures, alerts, outages and forecasts.",
            "The requests between PCs are now tested against a second PC running in its own process.",
        ],
    },
    {
        "version": "2.7.0",
        "date": "2026-11-05",
        "title": "Guided diagnosis, your own tools and a console fully in Italian",
        "highlights": [
            "Guided diagnosis: next to each problem found by the symptom search, the console reads this PC and tells which fixes are really needed "
            "(for example: network marked Public, discovery service stopped) and which are already fine. Nothing is changed until you choose.",
            "Checks and undo on many more fixes: 82 fixes with a check of their own, the space freed by 30 cleanups, and the precise undo now also "
            "covers power settings, the active power plan and the start type of services.",
            "Your own tools in the Toolbox: a PowerShell script with area, risk, a check read before and after, and an undo script.",
            "The whole console in Italian, not only the Toolbox: pages, help, settings, recommendations, playbooks, routines and script templates.",
        ],
        "changes": [
            "Connection log: router, internet and DNS timed every few minutes, with the outages and their cause; an alert when the connection comes back.",
            "Suspicious changes: startup programs, tasks, services, extensions, proxy, hosts, antivirus exclusions and administrators compared "
            "with the previous check, with an alert.",
            "Network devices against the CISA catalog of known exploited vulnerabilities, to know which firmware to update first.",
            "Disk and battery trend: one reading a day and an estimate of when a disk wears out or the battery drops below 60%.",
            "Remote runs on the PCs of the network: only reports or safe fixes, only where the PC's user allowed them, with signed requests.",
            "Customer report with evidence: the before/after reading of every checked fix and what can still be undone.",
        ],
    },
    {
        "version": "2.6.0",
        "date": "2026-11-04",
        "title": "Toolbox in Italian, search by symptom and fixes that check themselves",
        "highlights": [
            "The Toolbox speaks Italian: the names, descriptions and warnings of all 355 tools, and the search finds them in both languages.",
            "Search by symptom: type \"non vedo gli altri PC\", \"Internet lento\" or \"Start non si apre\" and the Toolbox proposes the reports to read "
            "first and the fixes to try after, in order (43 common problems).",
            "Every fix with a check reads the state before and after it runs and says \"Fixed\", \"Already fine\" or \"Not fixed\" (60 fixes, "
            "from the internet connection to the camera, Defender and Windows Update).",
            "Precise undo for registry fixes: the values a fix is about to change are saved first, and Undo puts back only those. "
            "The restore point stays as the safety net for the whole PC.",
        ],
        "changes": [
            "Network watch: a schedulable scan that sends an e-mail or Telegram alert when a device never seen before joins the network.",
            "Router exposure: the ports the router opened to the internet through UPnP and the device behind each one, with the risky ones explained.",
            "Bluetooth trackers: an unknown device (AirTag, Tile, SmartTag or unnamed) seen in 3 or more scans over an hour is flagged and can raise an alert; "
            "devices you know can be marked as known.",
            "Wi-Fi history: signal, channel and crowding of your network over time, by hour of the day, with every channel or access point change.",
            "Real tests in Windows Sandbox: python wmm.py --sandbox-test runs every fix for real in a throw-away Windows, checks it and tests its undo.",
            "Signed setup and winget package: the release builds a setup (signed when a code-signing certificate is configured) and the winget manifests.",
        ],
    },
    {
        "version": "2.5.0",
        "date": "2026-11-04",
        "title": "30 new fixes in the Toolbox",
        "highlights": [
            "30 new fixes (351 tools in total) for everyday things that stop working: the \"No internet\" warning while the internet works, "
            "Start menu and search, typing in Start, camera, Windows Hello, notifications, Windows Security, Office, Windows Installer, restore points.",
            "Network sharing in two clicks: network discovery and file sharing on Private networks, and a home network marked Public by mistake.",
            "Cleanups that free gigabytes: Windows upgrade leftovers, unpacked NVIDIA and AMD installers, old driver versions.",
        ],
        "changes": [
            "Updates: repair stuck background downloads (BITS), remove update blocks left by tweaking tools, updates for other Microsoft products.",
            "Explorer and display: reset folder views, open big folders faster, full right-click menu on Windows 11 (and back), "
            "no web results in Start search, End task from the taskbar, a fix for screen flicker (MPO) and its undo.",
            "Security: show file extensions, turn off Remote Assistance; reset local Group Policy left by tweaking tools.",
            "Every new fix asks first; the ones that change policies refuse on company (domain) PCs and keep a backup; "
            "old drivers are removed only when no device uses them.",
        ],
    },
    {
        "version": "2.4.0",
        "date": "2026-11-04",
        "title": "Choose the interface each scanner uses",
        "highlights": [
            "Network devices, Wi-Fi and Bluetooth each have an Interface menu next to the scan button; the active adapter is chosen by default.",
            "Network devices can scan any connected adapter, also ones without a gateway (VirtualBox, Hyper-V, a second network card).",
            "Wi-Fi scans with the chosen adapter only, and tells you whether that adapter is connected and to which network.",
        ],
        "changes": [
            "The active network adapter is the one with a gateway and the lowest metric, the route Windows itself uses.",
            "Bluetooth lists the adapters, but Windows always searches with its active one, and the tab says so.",
            "An adapter that disappeared since the page loaded gives a clear message instead of a failed scan.",
            "New and missing devices are compared per network: scanning another adapter no longer marks the devices of your home network as gone.",
            "New route GET /network/interfaces; the scan routes accept {\"interface\": name}.",
        ],
    },
    {
        "version": "2.3.0",
        "date": "2026-11-04",
        "title": "Wi-Fi and Bluetooth scanners in the Network scanner",
        "highlights": [
            "Network scanner in three tabs: Network devices, Wi-Fi and Bluetooth.",
            "Wi-Fi: every network and access point around, with security (open, WEP, TKIP, WPA2, WPA3), signal in % and dBm, band, channel, "
            "connected stations, the channels in use and the least crowded channel for your router.",
            "Bluetooth: paired and nearby devices (Classic and Low Energy), with kind, signal, a rough distance and the ones that are new.",
        ],
        "changes": [
            "Wi-Fi asks Windows for a fresh scan first (WlanScan), so the list is not the cached one; netsh is read in English and Italian.",
            "Advice for your network on each band: weak signal, outdated security, a crowded or overlapping channel; open networks nearby are listed.",
            "When Windows blocks the Wi-Fi list until Location is on, the tab says so and links to the setting.",
            "Bluetooth uses the Windows device enumeration (both kinds at the same time, about 30 seconds); readings are filtered by type.",
        ],
    },
    {
        "version": "2.2.0",
        "date": "2026-11-04",
        "title": "Network scanner, alerts by email and Telegram, program updates, the PCs of the network and browser tests",
        "highlights": [
            "Network scanner (System): every device on your network with name, maker, MAC, open ports, web page and what it is; new devices are flagged.",
            "Alerts by email and Telegram when a scheduled run fails, drive C: is almost full or unsafe programs appear, even with the console closed.",
            "Program updates: the console checks the GitHub releases once a day and installs a new version after checking its SHA-256.",
            "PCs (Operations): the health of other PCs of the network side by side, read-only, through a summary they share with a key.",
            "Every page is now checked in a real browser by the tests, which found and fixed a security score that failed without the administrators list.",
        ],
        "changes": [
            "Network scanner: only private networks of adapters with a gateway, at most 1022 addresses; ping through the Windows ICMP API, the ARP table, "
            "names, 26 common ports and the title of web pages. Telnet, FTP, VNC and Remote Desktop open on a device are pointed out.",
            "Alerts: secrets encrypted with Windows DPAPI, STARTTLS or SSL for email, the same alert at most once a day, a test button.",
            "Updates: .github/workflows/release.yml builds the zip and SHA256SUMS.txt when a v* tag is pushed (tools/build_release.py); "
            "the package is refused if its checksum, its paths or its version do not match.",
            "PCs: sharing is off until you create a key; the key is kept only as a hash, summaries are filtered by type and size, "
            "only local network addresses are contacted, and the firewall rule is limited to the local subnet.",
            "Code: Applications, System Restore and the new features live in wmm/server/features.py; the styles of the newer pages in pages.css.",
        ],
    },
    {
        "version": "2.1.0",
        "date": "2026-11-03",
        "title": "Restore point and undo, complete uninstall, updatable rules, before/after report, Italian interface",
        "highlights": [
            "A restore point before uninstalling a program, removing a Store app or deleting a registry key; History › Undo opens System Restore on it.",
            "Uninstall waits for the program's uninstaller, then offers its leftovers: folders to the Recycle Bin, registry keys with a backup.",
            "The rules of the Applications page (end of support, minimum safe versions, adware) are a data file that can be updated from the project.",
            "Before / After report for the customer: scores at the start of the visit and now, everything done, what is still recommended.",
            "The console speaks Italian: Settings › Appearance › Language (automatic, English, Italiano); the report follows the same language.",
        ],
        "changes": [
            "A restore point made in the last hour is reused; when Windows makes none, nothing changes until you choose to go on without it.",
            "Settings › Start-up: turn the restore point before manual changes off or on.",
            "Leftovers are only folders and keys that belong to the removed program: never a publisher folder, never something another installed program uses.",
            "The rules file is checked before use (dates, versions, patterns) and used only when newer than the one shipped with the program.",
            "The Italian layer translates menus, pages, buttons, tables, dates and the report; paths, commands and program names stay as they are.",
        ],
    },
    {
        "version": "2.0.0",
        "date": "2026-11-03",
        "title": "Applications page, 40 new tools, a sturdier agent and 20 new console functions",
        "highlights": [
            "New Applications page: every installed program with a safety verdict (end of support, versions with known holes, adware), "
            "when it was last used, uninstall, Store apps, app updates with winget and browser cache cleanup.",
            "40 new toolbox tools (321 in total): DNS benchmark, Wi-Fi channels, suspicious scheduled tasks, unquoted service paths, "
            "failed sign-ins, Windows and Office end of support, duplicate files, TCP/IP reset, search index rebuild and more.",
            "Sturdier agent: closed tabs no longer leave errors in the log, more requests answered in parallel, idle connections freed, "
            "History in write-ahead mode, reads that hang end with a clear message.",
            "20 new console functions: notes for this PC, On this page, table search highlight, Markdown and JSON export, "
            "programs in the command palette, links to a page tab and more.",
        ],
        "changes": [
            "Applications: suggestions (unsafe programs, two antivirus, remote access tools, programs unused for months, several versions "
            "of the same product, leftover entries, preinstalled Store extras, large browser caches).",
            "Applications: last use from Windows (Start menu, taskbar, running programs; Prefetch when run as administrator), "
            "programs installed in the last 30 days, size of an install folder on request.",
            "Applications: uninstall starts the program's own uninstaller read again from Windows, never a command sent by the page; "
            "leftover entries are removed with a registry backup; every change is recorded in History and simulated in preview.",
            "Applications: clear the cache of Chrome, Edge, Brave, Vivaldi, Opera and Firefox (logins, passwords and history stay), "
            "and the list of old setup files left in Downloads.",
            "Toolbox: 11 fixes (TCP/IP and adapters, IPv4 preference, power plans, performance counters, search index, winget sources, "
            "component store reset, Driver Verifier off, RemoteSigned policy) and 29 reports.",
            "Toolbox: duplicate files compares a quick fingerprint before the full hash and stops after a minute; folder sizes use robocopy.",
            "Tables: the search text is highlighted, a double-click copies a cell, MD copies a Markdown table, JSON downloads the rows, "
            "the sort is remembered.",
            "Navigation: links open a page tab (#/apps?tab=security), Shift and the arrows change tab, Shift J jumps to a card, "
            "Shift F searches the table, the menu shows the number of unsafe programs.",
            "Console: notes for this PC (Shift N), auto-refresh of a page, agent response time in the status bar, a log of page errors "
            "to copy for support, scroll progress, refresh after five minutes away, offline notice.",
        ],
    },
    {
        "version": "1.9.0",
        "date": "2026-11-03",
        "title": "47 new tools, tabs on long pages, a better script editor and a hidden start with Windows",
        "highlights": [
            "47 new toolbox tools (281 in total): energy and sleep analysis, speed test, drivers, runtimes, Secure Boot 2023, Defender exclusions, unexpected shutdowns and more.",
            "Long pages are split into tabs: the area pages, the dashboard, Hardware and Schedules show the overview first and the details after.",
            "Script editor: Edit button, snippets, line and column, warnings for dangerous commands, Ctrl S and Save and run.",
            "Start with Windows opens the console in the browser and keeps the Python window hidden.",
            "21 more settings and 40 more functions across the pages.",
        ],
        "changes": [
            "Appearance: menu width, shadows, typeface, centered page, hide the status bar, no hover tooltips.",
            "Behaviour: split long pages into tabs, actions in the search, scan at start, live figures refresh, only warnings and errors as messages.",
            "Notifications: blinking tab title, the result read aloud, scheduled runs since the last visit.",
            "Maintenance: Activity panel at the start of a run, ask before long runs, temperature alert and sensor refresh.",
            "Data: hide the device name, show hidden improvements again, reset page filters; Reset this section in every section.",
            "Dashboard: weakest area, copy the visit checklist, time stamp in the notes. Recommendations: group by area, snooze for 7 days.",
            "Area pages: score change since the previous scan, summary as .txt. History: only failures, most run actions, reset filters.",
            "Event Viewer: saved filters, copy sources. Task Manager: copy the top 10. Registry: recent keys, copy a value as a .reg line.",
            "Hardware: snapshot and compare, old drivers flagged and filtered, copy the IDs of devices with problems.",
            "Schedules: duplicate a schedule, CSV export. Scripts: search and sort, Add and edit for ready-made scripts.",
            "My playbooks: save a selection from Actions, copy any playbook and delete your own. Toolbox: list view, copy the selection.",
            "Activity: copy the session summary. Reports: notes saved as a draft, common phrases. Support: Windows settings shortcuts, problem report.",
            "Category pages: weakest page and copy summary. Focus mode (F), [ and ] for the previous and next page, recent runs and Windows settings in the search.",
            "The console can run hidden (--hidden): output goes to dati\\wmm-console.log and the programs it starts open no window.",
            "Toolbox and Actions are one page: areas and filters on the side (kind, risk, sort, favorites, never run), stars on every tool, "
            "Select visible, Save as playbook and a selection bar. Old links to Actions open the Toolbox.",
            "Schedules: New schedule offers a searchable list of actions and of routines; the Task Scheduler column shows what Windows itself "
            "reports (last result in words); Test starts the Windows task now, as SYSTEM.",
            "Schedules: one-time schedules start an hour from now and cannot be set in the past; the default time of the others is midday.",
        ],
    },
    {
        "version": "1.8.0",
        "date": "2026-11-03",
        "title": "20 new settings and 40 new functions across the pages",
        "highlights": [
            "Settings has two new sections, Notifications and Maintenance, a search box and 20 new options.",
            "Pin any page to the dashboard with the star in its header.",
            "Privacy mode (Shift P) hides serial numbers, MAC addresses and IDs for screen sharing.",
            "Copy and export everywhere: status, improvements, area summaries, playbook steps, reports, hardware inventory.",
            "Schedules: run now, pause all, and the next 7 days at a glance.",
        ],
        "changes": [
            "Appearance: square corners, color-blind friendly status colors, reduced transparency, wider text spacing, underlined links.",
            "Formats: 24 or 12-hour time, three date styles, Windows or decimal sizes.",
            "Behaviour: ask before closing the tab during a run, single-key shortcuts can be turned off.",
            "Notifications: sound volume and test, quiet hours, desktop alerts only for problems, progress in the tab title on or off.",
            "Maintenance: default time and startup wait for new schedules, warning before long runs on battery, report outputs opened or not.",
            "Data: privacy mode and clearing recent commands and pages.",
            "Dashboard: pinned pages, Copy status, change of the overall score since the last visit; the auto-refresh label shows the chosen interval.",
            "Recommendations: copy as a Markdown checklist, CSV export, select every one-click fix.",
            "Every area page: Copy summary, a warning when the scan is a week old, a link to all its runs in History.",
            "Cleanup: free space on C: after the cleanup.",
            "History: Today period, Run again on every row, Copy log, area filter from links.",
            "Event Viewer and Task Manager: search online; Task Manager: copy the path.",
            "Registry: copy the key as a PowerShell path or a reg query command.",
            "Hardware: JSON export, temperature history per sensor, an alert when a sensor gets too hot.",
            "Scripts: duplicate and copy the content. Playbooks: copy the steps, estimated end time.",
            "Activity: estimated end time of the run. Toolbox: Favorites and Safe only filters.",
            "Reports: copy as text and an email draft. Support: copy the PC specifications.",
            "Command palette: pin this page, copy a link to it, open any Settings section, privacy mode, clear recent items.",
        ],
    },
    {
        "version": "1.7.0",
        "date": "2026-11-02",
        "title": "Routines in Schedules and the Hardware page",
        "highlights": [
            "Routines: several actions run together at every startup, at every sign-in, or every day, week or month.",
            "12 suggested routines with their frequency ready (Fresh start, Daily protection, Weekly tune-up, Monthly Windows check…); every playbook can run as a routine too.",
            "New Hardware page (System): every component with its hardware IDs and links to the driver catalog, live temperatures and fans.",
            "One click installs and starts LibreHardwareMonitor, so processor, motherboard and fan sensors appear on desktops too.",
        ],
        "changes": [
            "New frequencies for actions, routines and scripts: at startup or sign-in (with an optional wait), and monthly.",
            "Schedules shows routines with their steps, which ones are active, and the next startup or sign-in run.",
            "Playbooks: Schedule button next to Run playbook.",
            "Hardware: system and motherboard, BIOS, processor, memory modules with part numbers, graphics, disks, network, monitors, audio and battery.",
            "All devices: every device Windows sees with class, hardware ID, driver and status; filter by problems, open every ID, copy or export CSV.",
            "Search links for each device: the web, the Microsoft Update Catalog and the PCI/USB ID database.",
            "Copy summary: the PC specifications as text, without serial numbers, for a ticket or a forum.",
            "Shortcut G then Y opens the Hardware page.",
        ],
    },
    {
        "version": "1.6.0",
        "date": "2026-11-02",
        "title": "Settings menu, 10 new preferences, scripts in Schedules and 10 more playbooks",
        "highlights": [
            "Settings has a side menu: General, Appearance, Behaviour, Dashboard, Start-up, Data and security, Guides and shortcuts, This agent.",
            "10 new preferences: start page, dashboard refresh, rows per table, message duration, confirm safe actions, completion sound, "
            "high contrast, live CPU/RAM in the top bar, disconnect after inactivity and history cleanup.",
            "Scripts can be scheduled from the Schedules page too, which now lists every scheduled script.",
            "15 playbooks in five groups: every visit, fix a problem, read-only checks, tune for a use, secure.",
        ],
        "changes": [
            "New playbooks: full health check, security audit, deep cleanup, fix the internet connection, update everything, gaming, privacy, laptop, new PC setup, fix printing.",
            "New schedule asks whether to run a maintenance action or a script.",
            "Figures that are names (a power plan, an event source) wrap on two lines instead of being cut.",
            "History cleanup keeps unfinished runs, scores and schedules and is recorded in History itself.",
        ],
    },
    {
        "version": "1.5.0",
        "date": "2026-11-02",
        "title": "Scripts, the shutdown timer and 40 more tools",
        "highlights": [
            "New Scripts page: upload .bat and .cmd files or write them, run them now or schedule them once, daily or weekly.",
            "Automatic shutdown: shut down or restart in the minutes you choose, with a live countdown you can change or cancel.",
            "13 ready-made scripts: power (shutdown or restart in N minutes, hibernate, sleep, sign out, cancel), maintenance and files.",
            "40 more tools (234 in total): 22 reports and 18 fixes for cleanup, startup, updates, services, network, integrity and security.",
        ],
        "changes": [
            "Startup and security checks: Run keys, Startup folders, sign-in shell, WMI persistence, program hijacks (IFEO), automatic sign-in.",
            "Update tools: Windows Update services, pause status, resume updates, driver updates off or on, Windows version.",
            "Service tools: clear stuck print jobs, restart Network Location and Cryptographic Services, disabled and delayed services.",
            "Network tools: ARP, routing table, DNS cache, saved Wi-Fi networks, AdGuard DNS, Winsock reset.",
            "Integrity tools: restore points, blue screen settings, application crashes, small crash dumps, memory test at the next restart.",
            "Security tools: firewall rules on public networks, shared folders, password policy, WDigest off, PowerShell script logging.",
            "Cleanup: font cache, Windows Installer size, Java, chat and music apps, game launchers and code editors.",
            "Scripts keep the console code page, so accents in paths and messages work in cmd.exe.",
            "Scheduled scripts run as SYSTEM only from the protected installation; every run, schedule and timer is recorded in History.",
        ],
    },
    {
        "version": "1.4.0",
        "date": "2026-11-02",
        "title": "A livelier, more polished console",
        "highlights": [
            "Cards and sections are revealed as you scroll; a soft glow follows the pointer and tiles tilt in 3D.",
            "The sidebar indicator glides to the active page; tabs get an underline that grows into place.",
            "The theme switch spreads the new theme in a circle from the button.",
            "Charts draw themselves: bars grow, lines trace, the score gauge sweeps.",
            "Settings › Appearance › Try them shows the effects; Subtle and Off still keep the console calm.",
        ],
        "changes": [
            "Filter cards keep their distance from the figures below (Event Viewer, Toolbox, Task Manager).",
            "Primary buttons lean toward the pointer; a card pulses when its action starts.",
            "The overall score shows a rising +N when it improved since the last visit.",
            "Toasts show the time left and pause while the pointer is over them.",
            "Back to top shows how far the page is scrolled; the top bar gains a shadow when the page scrolls under it.",
            "A loading line runs under the top bar while a page opens.",
            "Live CPU and memory figures tick when they change.",
            "The dashboard hero has a slow aurora behind the gauge.",
            "Command palette results and dialog buttons arrive one after the other; dialogs blur the page behind.",
            "Links get an underline that slides in; checkboxes pop when ticked; the sidebar animates in at start.",
            "A small secret for the curious (↑ ↑ ↓ ↓ ← → ← → B A).",
        ],
    },
    {
        "version": "1.3.0",
        "date": "2026-11-02",
        "title": "30 performance tools, category pages and built-in guides",
        "highlights": [
            "30 new performance tools: 10 reports (CPU, memory, GPU, power, temperatures, disk latency, leaks…) and 20 tweaks (194 tools in total).",
            "Every category is a page: Overview, Optimize, Health, System, Operations and Help, each with its child pages, score and safe fixes.",
            "The dashboard shows all the categories with every page and its score.",
            "Guides: a short tip the first time each page opens, the full guide with ? or F1, and a guided tour.",
            "Hints next to the delicate controls: risks, reports and fixes, process priority, registry backups, schedules.",
        ],
        "changes": [
            "Performance tweaks for CPU (core parking, minimum state, turbo boost), power (PCI Express, disks, sleep), GPU scheduling and network throttling.",
            "Game and foreground priority, animations, tips, Widgets, Copilot and search highlights, frozen app timeouts, prefetch, NTFS cache, adapter power saving.",
            "Sidebar categories open their page; the chevron folds their pages away and is remembered.",
            "Breadcrumbs link back to the dashboard and to the category.",
            "Previous, next and All of… links at the bottom of every page.",
            "Category pages: score, open improvements, tools, scan the whole category and apply its safe fixes.",
            "Command palette: categories, Guide for this page, Take the guided tour, Show all page tips again.",
            "Settings › Guides and help: tips on or off, show them again, take the tour.",
            "The first scan screen shows every category and a link to the guide.",
            "Keyboard focus moves to the new page and screen readers announce it.",
        ],
    },
    {
        "version": "1.2.0",
        "date": "2026-11-02",
        "title": "Event Viewer, Task Manager, Registry editor and one-click protected installation",
        "highlights": [
            "Event Viewer: critical Windows, hardware, application, service and security events in under a second, with live refresh.",
            "Task Manager: every process with CPU, memory, I/O, user, parent, command line and more; end, end tree, priority and start new processes.",
            "Live services: start, stop and restart, with essential services protected.",
            "Registry editor: tree, favorites, search, edit, rename, new and delete, .reg export, with a backup before every change.",
            "Fix automatically: schedules work on any PC, with Python installed for all users when it is missing.",
        ],
        "changes": [
            "Event Viewer presets: critical and errors, hardware, applications, services, security and Defender, everything.",
            "Event filters: time range, log, levels, source, event ID, limit, instant search and column filters, CSV export.",
            "Event timeline coloured by the worst level and the top sources at a glance; full event details with copy.",
            "Task Manager quick filters: apps, background, Windows, service hosts, high CPU, high memory, my processes; user and priority filters.",
            "Task Manager: choose the columns, sort, multi-select and end several processes, pause or change the refresh interval.",
            "Essential processes and services are marked and cannot be ended or stopped; a reused process ID is detected before ending.",
            "Start a process as administrator or with standard user rights (programs, scripts and management consoles).",
            "Registry: protected keys (boot, drivers, accounts, Windows) cannot be deleted; backups listed and restorable.",
            "Every process, service and registry change is recorded in History; preview mode records without changing anything.",
            "The installation warning now explains whether the program or Python is the problem.",
            "New System section in the menu; shortcuts G then L (events), G then M (Task Manager), G then W (registry).",
        ],
    },
    {
        "version": "1.1.0",
        "date": "2026-11-02",
        "title": "Toolbox, report viewer and a faster console",
        "highlights": [
            "50 new tools across every area: 30 read-only reports and 20 fixes (164 tools in total).",
            "New Toolbox page: every tool by area, with Fixes / Reports tabs, search, multi-select and keyboard navigation.",
            "Report viewer: the output of a diagnostic opens in a window you can search, copy, download and print.",
            "Every area page lists its own tools, split into fixes and diagnostics, with Run all diagnostics.",
            "What's new window after every upgrade, also reachable from the sidebar version.",
        ],
        "changes": [
            "Read-only diagnostics are marked as reports and skipped by Apply safe actions.",
            "Apply safe actions appears only where an area has safe fixes.",
            "Actions page: filter by kind (fixes or reports) and a reports counter.",
            "Report and fix badges on every tool card.",
            "Command palette: matches every word in any order, remembers recent commands, opens the Toolbox and What's new.",
            "Shortcut G then K opens the Toolbox.",
            "The browser tab icon shows the progress of a run.",
            "Background polling pauses while the tab is hidden and resumes at once when it is shown.",
            "Live CPU and memory in the top bar turn amber and red under load.",
            "Activity drawer: each finished tool links to its own output.",
            "Toasts can be dismissed with a click and show an icon for their tone.",
            "Error messages from the agent include the HTTP status.",
            "Status bar shows the version and the number of tools.",
            "Refreshed look: translucent top bar, softer cards that lift on hover, accent-tinted page background.",
            "Tool grids, tabs and the report viewer adapt to phone width.",
            "Print stylesheet for the report viewer.",
            "Toolbox remembers the last tab, kind and search.",
            "Toolbox header with tool, fix and report counts and the tools used in the last 7 days.",
            "Toolbox: sort by name, duration or last run, and a Never run filter; / focuses its search.",
            "Accessible tabs with arrow-key navigation and visible focus.",
            "Enter on a focused tool card opens its details.",
            "Report viewer: find in the output with highlighted matches and a match counter.",
            "Report viewer: copy as a Markdown block, ready for a ticket.",
            "Tool details show the kind and open the output of the last run.",
            "Sidebar Toolbox entry shows the number of tools.",
            "Area pages link straight to their area in the Toolbox.",
            "Agent: gzip compression for pages, scripts and data.",
            "Agent: static files revalidated with ETag (304 when unchanged).",
            "Agent: scripts and styles carry the version, so an upgrade never runs a stale cached file.",
            "Agent: Referrer-Policy, Permissions-Policy and Cross-Origin-Opener-Policy headers.",
            "Agent: Server-Timing header on every response.",
            "Agent: /actions accepts area, kind, risk and q filters.",
            "Agent: /agent/info reports tool counts, agent uptime and Python version.",
            "Agent: run results carry the history id of each tool, for direct access to its log.",
            "Agent: error responses carry their HTTP status.",
            "Tests for the toolbox tools, the report kind and the new agent headers.",
            "Version 1.1.0 with release notes in CHANGELOG.md.",
        ],
    },
    {
        "version": "1.0.0",
        "date": "2026-11-02",
        "title": "First release",
        "highlights": ["Web console, 114 maintenance actions, playbooks, schedules, history and reports."],
        "changes": [],
    },
]
