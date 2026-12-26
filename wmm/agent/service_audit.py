"""Service analysis: which services of THIS PC can be switched off, and what happens if they are.

Nothing is decided from a list made on one PC. The script reads every installed service (maker, program, memory and
processor use, what depends on it), the update tasks in the Task Scheduler and what the PC has (printers, Bluetooth,
readers, scanner, Xbox app, Phone Link, company management, SSD). Every finding gets an impact:

- low: Microsoft services known by name that only send telemetry, open the PC to the network or serve hardware and apps
  this PC does not have. "Disable unnecessary services" applies these;
- high: updaters, helpers, makers' utilities, remote control, other makers' telemetry, heavy or odd services, and
  anything another active service needs. They are NEVER changed without the user confirming that very service: apply()
  refuses, whoever calls it (page, API, playbook, schedule).

What cannot be read is "unknown", never "missing": without administrator rights Windows hides the update tasks, and as
SYSTEM it hides the apps of the user. An unknown never turns into a proposal or a promise.

Never proposed: anything protected by the suite, security software, drivers, backup and sync, licensing, virtualization
and VPNs. Changes go through ottimizza_pc.imposta_servizi, so "Restore modified services" puts them back."""
from __future__ import annotations

import re
import winreg
from typing import Dict, Iterable, List, Optional

import ottimizza_pc as op

SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$now = Get-Date
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$procs = @{}
Get-Process | ForEach-Object { $procs[$_.Id] = $_ }
$all = @(Get-CimInstance Win32_Service)
$perPid = $all | Where-Object { $_.ProcessId -gt 0 } | Group-Object ProcessId -AsHashTable -AsString
$needed = @{}
Get-Service | ForEach-Object {
  $d = @($_.DependentServices | Where-Object { $_.Status -eq 'Running' -or $_.StartType -eq 'Automatic' } | ForEach-Object Name)
  if ($d.Count) { $needed[$_.Name] = $d }
}
$company = @{}
$services = foreach ($s in $all) {
  $path = "$($s.PathName)"
  $exe = if ($path -match '^\s*"([^"]+)"') { $Matches[1] } elseif ($path -match '^\s*(.+?\.exe)\b') { $Matches[1] } else { $path.Trim() }
  $exe = [Environment]::ExpandEnvironmentVariables($exe)
  if (-not $company.ContainsKey($exe)) {
    $company[$exe] = if ($exe -and (Test-Path -LiteralPath $exe)) { "$([Diagnostics.FileVersionInfo]::GetVersionInfo($exe).CompanyName)".Trim() } else { '' }
  }
  $p = if ($s.ProcessId -gt 0) { $procs[[int]$s.ProcessId] }
  $cpu = $null
  if ($p -and $p.StartTime -and $p.TotalProcessorTime) {
    $sec = ($now - $p.StartTime).TotalSeconds
    if ($sec -gt 60) { $cpu = [math]::Round(100 * $p.TotalProcessorTime.TotalSeconds / $sec, 1) }
  }
  $about = "$($s.Description)"
  if ($about.Length -gt 240) { $about = $about.Substring(0, 240) }
  [ordered]@{ name = "$($s.Name)"; display = "$($s.DisplayName)"; about = $about; start = "$($s.StartMode)";
    delayed = [bool]$s.DelayedAutoStart; state = "$($s.State)"; path = $exe; company = $company[$exe]; account = "$($s.StartName)";
    shared = $(if ($s.ProcessId -gt 0) { @($perPid["$($s.ProcessId)"]).Count } else { 0 });
    memory_mb = $(if ($p) { [math]::Round($p.WorkingSet64 / 1MB) } else { 0 }); cpu_pct = $cpu;
    dependents = @($needed["$($s.Name)"] | Where-Object { $_ }) }
}
$tasks = @(Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\Microsoft\Windows\*' -and "$($_.State)" -ne 'Disabled' } | ForEach-Object {
  $t = $_
  $t.Actions | Where-Object Execute | Select-Object -First 1 | ForEach-Object {
    [ordered]@{ name = "$($t.TaskPath)$($t.TaskName)"; exe = [Environment]::ExpandEnvironmentVariables("$($_.Execute)".Trim('" ')) } }
})
# One read for every kind of hardware: an empty answer means "could not read", not "this PC has nothing".
$pnp = @(Get-PnpDevice -PresentOnly)
function Count($class, $skip) {
  if (-not $pnp.Count) { return $null }
  @($pnp | Where-Object { $_.Class -eq $class -and (-not $skip -or $_.InstanceId -notmatch $skip) }).Count
}
$printers = $null
try { $printers = @(Get-CimInstance Win32_Printer -ErrorAction Stop | Where-Object {
  $_.Name -notmatch 'PDF|XPS|OneNote|Fax' -and $_.PortName -notmatch '^(PORTPROMPT:|nul:|SHRFAX:|FILE:)' }).Count } catch { }
$apps = @($(if ($admin) { Get-AppxPackage -AllUsers } else { Get-AppxPackage }) | ForEach-Object Name)
$mdm = @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Enrollments' | Where-Object { (Get-ItemProperty $_.PSPath).UPN }).Count -gt 0
$ssd = $null
try { $ssd = "$((Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':')) | Get-Disk | Get-PhysicalDisk).MediaType)" -eq 'SSD' } catch { }
[ordered]@{
  services = @($services)
  tasks = $tasks
  context = [ordered]@{
    admin = $admin
    printers = $printers
    bluetooth = (Count 'Bluetooth' '^(BTHENUM|BTHLEDEVICE|BTHLE|BTH|SWD)\\')
    biometric = (Count 'Biometric' $null)
    scanners = (Count 'Image' $null)
    smartcard = (Count 'SmartCardReader' $null)
    xbox = $(if ($apps.Count) { [bool]($apps -match '^Microsoft\.(GamingApp|XboxApp)$') })
    phone_link = $(if ($apps.Count) { [bool]($apps -match '^Microsoft\.YourPhone$') })
    domain = [bool](Get-CimInstance Win32_ComputerSystem).PartOfDomain
    mdm = $mdm
    ssd = $ssd
  }
} | ConvertTo-Json -Depth 5 -Compress
"""

# Start types in the words of sc.exe, from the most to the least active.
RANK = {"auto": 3, "delayed-auto": 3, "demand": 2, "disabled": 1}
WMI_START = {"auto": "auto", "manual": "demand", "disabled": "disabled", "boot": "boot", "system": "system"}
AUTO = ("auto", "delayed-auto")

CATEGORIES = {
    "telemetry": "Telemetry",
    "insecure": "Security risk",
    "unused": "Not used on this PC",
    "updater": "Updater",
    "helper": "Helper",
    "vendor": "Maker's utility",
    "remote": "Remote control",
    "suspicious": "Unusual location",
    "heavy": "Heavy",
}

NOTHING_LOST = "Nothing you use changes."
IT_FIRST = "This PC is managed by a company: check with IT first."

# Microsoft services that every Windows has and almost nobody needs: (category, target, why).
MICROSOFT_OPTIONAL = {
    "DiagTrack": ("telemetry", "disabled", "Sends usage and diagnostic data to Microsoft all the time."),
    "RetailDemo": ("unused", "disabled", "The demo mode of PCs on display in shops."),
    "MapsBroker": ("unused", "disabled", "Downloads offline maps for the Maps app, which current Windows no longer has."),
    "Fax": ("unused", "disabled", "Sends faxes through a modem."),
    "WMPNetworkSvc": ("unused", "disabled", "Shares the Windows Media Player library with other devices on the network."),
    "WalletService": ("unused", "disabled", "Payments inside Windows apps, a feature nobody uses."),
    "RemoteRegistry": ("insecure", "disabled", "Lets other computers read and change the registry of this PC over the network."),
    "TlntSvr": ("insecure", "disabled", "Telnet server: remote control without encryption."),
    "SNMP": ("insecure", "disabled", "An old network management protocol that sends its passwords in clear text."),
    "SNMPTRAP": ("insecure", "disabled", "Receives SNMP messages, an old protocol without encryption."),
    "RemoteAccess": ("insecure", "disabled", "Routing and Remote Access: makes the PC a router or a dial-in server."),
}
MICROSOFT_UPDATERS = ("edgeupdate", "edgeupdatem")
XBOX = ("XblAuthManager", "XblGameSave", "XboxNetApiSvc", "GamingServices", "GamingServicesNet")  # not XboxGipSvc: controllers
# Services of a kind of hardware: (context key, why). Only proposed when that hardware is missing and the service is on.
HARDWARE = {
    "bthserv": ("bluetooth", "Bluetooth support, but this PC has no Bluetooth adapter."),
    "BTAGService": ("bluetooth", "Bluetooth audio, but this PC has no Bluetooth adapter."),
    "BthAvctpSvc": ("bluetooth", "Bluetooth remote controls, but this PC has no Bluetooth adapter."),
    "WbioSrvc": ("biometric", "Fingerprint and face sign-in, but this PC has no such reader or camera."),
    "SCardSvr": ("smartcard", "Smart cards, but this PC has no card reader."),
    "ScDeviceEnum": ("smartcard", "Smart cards, but this PC has no card reader."),
    "stisvc": ("scanners", "Scanners and cameras through WIA, but this PC has none."),
}

# Never proposed, whatever they do: security, data, licences, development and virtualization, encryption, anti-cheat.
KEEP_ALWAYS = re.compile(
    r"defender|antivir|anti-virus|antimalware|malware|avast|\bavg\b|bitdefender|\beset\b|kaspersky|norton|symantec|mcafee|sophos|"
    r"trend ?micro|f-secure|webroot|panda|avira|comodo|emsisoft|crowdstrike|sentinel ?one|carbon ?black|cylance|firewall|endpoint|"
    r"backup|onedrive|dropbox|google ?drive|icloud|box ?drive|nextcloud|veeam|acronis|macrium|"
    r"licen[cs]|flexnet|flexera|sentinel|hasp|codemeter|wibu|"
    r"vmware|virtualbox|\bvbox|hyper-v|docker|\bwsl|\b(?:my|ms|postgre)?sql|postgres|\bmongo|\bredis\b|apache|nginx|tomcat|"
    r"password|bitwarden|1password|keepass|lastpass|dashlane|crypt|bitlocker|veracrypt|"
    r"anti-?cheat|easyanticheat|battleye|vanguard|faceit|\bvg[ck]\b|"
    r"\bvpn|openvpn|wireguard|tap-windows|forti|cisco|globalprotect|zscaler",
    re.I)
# Drivers: only their updaters and telemetry can be proposed, the rest is never touched.
KEEP_DRIVERS = re.compile(
    r"audio|sound|realtek|nahimic|dolby|waves|\bdts\b|nvidia|nvdisplay|nvcontainer|radeon|\bamd\b|advanced micro|intel|thunderbolt|"
    r"synaptics|\belan|touchpad|precision|bluetooth|wireless|wlan|wi-?fi|ethernet|killer|network|\bfan\b|thermal|cooling|battery|power|"
    r"hotkey|print|scan|epson|canon|brother|xerox|ricoh|lexmark|kyocera|camera|webcam|tablet|wacom|pen\b|display|monitor",
    re.I)
VENDOR = re.compile(r"logitech|\blogi|corsair|razer|steelseries|hyperx|asus|armoury|\bmsi\b|micro-star|gigabyte|aorus|\bdell\b|alienware|"
                    r"lenovo|\bhp\b|hewlett|\bacer\b|samsung|elgato|nzxt|evga|asrock", re.I)
UPDATER = re.compile(r"updat|upgrad|maintenance ?service|\bupd(?:svc|ater)?\b", re.I)
HELPER = re.compile(r"helper|elevation|assistant|companion|\bagent\b|supportassist|launcher|quick ?(?:launch|start)|notif|\btray\b", re.I)
TELEMETRY = re.compile(r"telemetr|analytic|crash ?report|usage ?(?:data|stat)|customer experience|experience improvement|"
                       r"feedback|promot|\bads? ?service", re.I)
REMOTE = re.compile(r"teamviewer|anydesk|rustdesk|splashtop|logmein|screenconnect|connectwise|atera|chrome ?remote|chromoting|"
                    r"ammyy|vnc|remote ?utilities|supremo|dameware|bomgar|beyondtrust|parsec|nomachine|zoho ?assist|getscreen", re.I)
USER_WRITABLE = re.compile(r"\\(?:appdata|temp|downloads)\\|\\users\\public\\|^[a-z]:\\programdata\\[^\\]+\.exe$", re.I)
HEAVY_MB = 150
HEAVY_CPU = 2.0


class ConfirmationNeeded(ValueError):
    """High-impact services were asked for without confirming each of them."""

    def __init__(self, findings: List[dict]):
        self.findings = findings
        super().__init__("Confirm each of these services first: " + ", ".join(f["display"] for f in findings) + ".")


def _start(servizio: dict) -> str:
    avvio = WMI_START.get(str(servizio.get("start") or "").lower(), str(servizio.get("start") or "").lower())
    return "delayed-auto" if avvio == "auto" and servizio.get("delayed") else avvio


def is_microsoft(servizio: dict) -> bool:
    azienda = str(servizio.get("company") or "")
    if azienda:
        # Some Windows components (Xbox, GameInput) carry the name of the old Windows driver kit instead.
        return "microsoft" in azienda.lower() or azienda.lower().startswith("windows (r)")
    # No company in the file (or the file cannot be read): Windows folder means Windows.
    return bool(re.match(r"^[a-z]:\\windows\\", str(servizio.get("path") or ""), re.I))


def _text(servizio: dict) -> str:
    return " ".join(str(servizio.get(k) or "") for k in ("name", "display", "company", "path"))


def _family(percorso: str) -> str:
    """The maker's folder under Program Files ("google", "adobe"); for Microsoft, the product too ("microsoft\\edgeupdate")."""
    m = re.match(r'^"?[a-z]:\\program files(?: \(x86\))?\\(?:common files\\)?(.+)$', percorso, re.I)
    if not m:
        return ""
    parti = m.group(1).lower().split("\\")[:-1]
    if parti and parti[0] == "microsoft":
        return "\\".join(parti[:2]) if len(parti) > 1 else ""
    return parti[0] if parti else ""


def has_update_task(servizio: dict, attivita: Iterable[dict], admin: bool) -> Optional[bool]:
    """Is there an active update task of the same program? None: it cannot be known (tasks hidden without admin rights)."""
    famiglia = _family(str(servizio.get("path") or ""))
    if famiglia:
        for t in attivita:
            if _family(str(t.get("exe") or "")) == famiglia and UPDATER.search(f"{t.get('name')} {t.get('exe')}"):
                return True
    return False if famiglia and admin else None


def _base_name(nome: str) -> str:
    """GoogleUpdaterService160.0.8193.0 -> googleupdaterservice: the same service under a new version."""
    return re.sub(r"[\d.]+$", "", nome).lower()


class _Pc:
    """What the rules know about the PC besides the service they are looking at."""

    def __init__(self, contesto: dict, attivita: List[dict], cambiati: Iterable[str]):
        self.ctx = contesto
        self.managed = bool(contesto.get("domain") or contesto.get("mdm"))
        self.admin = contesto.get("admin") is True
        self.tasks = attivita
        self.changed = {_base_name(n) for n in cambiati}

    def finding(self, servizio: dict, categoria: str, obiettivo: str, motivo: str, conseguenza: str = NOTHING_LOST, high: bool = True,
                update_task: Optional[bool] = None) -> Optional[dict]:
        attuale = _start(servizio)
        if attuale not in RANK or RANK[obiettivo] >= RANK[attuale]:
            return None  # boot/system drivers, or already at (or below) the target
        dipendenti = [str(d) for d in op.come_lista(servizio.get("dependents")) if d]
        return {"name": servizio["name"], "display": servizio.get("display") or servizio["name"], "company": servizio.get("company") or "",
                "about": servizio.get("about") or "", "category": categoria, "label": CATEGORIES[categoria], "start": attuale, "target": obiettivo,
                "running": servizio.get("state") == "Running", "memory_mb": servizio.get("memory_mb") or 0, "cpu_pct": servizio.get("cpu_pct"),
                "shared": (servizio.get("shared") or 0) > 1, "reason": motivo, "consequence": conseguenza, "dependents": dipendenti[:8],
                "update_task": update_task, "came_back": _base_name(servizio["name"]) in self.changed,
                "impact": "high" if high or dipendenti else "low", "selected": not (high or dipendenti)}

    def updater(self, servizio: dict) -> Optional[dict]:
        if _start(servizio) not in AUTO:
            return None
        if servizio.get("state") == "Running":
            motivo = "Stays in memory only to look for new versions of its program."
        else:
            motivo = "Starts with Windows to look for new versions, then stops: right now it uses nothing."
        attivita = has_update_task(servizio, self.tasks, self.admin)
        if attivita:
            conseguenza = "The program also has a scheduled update task on this PC: it keeps updating itself."
        elif attivita is False:
            conseguenza = "No scheduled update task was found: the program may stop updating itself, and you would have to update it by hand."
        else:
            conseguenza = "Whether the program can update itself without it is not known: updates might stop."
        return self.finding(servizio, "updater", "demand", motivo, f"{conseguenza} {IT_FIRST}" if self.managed else conseguenza, update_task=attivita)


def _microsoft(servizio: dict, pc: _Pc) -> Optional[dict]:
    nome, ctx = servizio["name"], pc.ctx
    automatico = _start(servizio) in AUTO
    on = automatico or servizio.get("state") == "Running"
    if nome in MICROSOFT_OPTIONAL:
        categoria, obiettivo, motivo = MICROSOFT_OPTIONAL[nome]
        if pc.managed and categoria == "insecure":
            return pc.finding(servizio, categoria, obiettivo, motivo, IT_FIRST)
        return pc.finding(servizio, categoria, obiettivo, motivo, high=False)
    if nome in MICROSOFT_UPDATERS:
        return pc.updater(servizio)
    if nome == "dmwappushservice" and not pc.managed:
        return pc.finding(servizio, "telemetry", "disabled", "Delivers telemetry and device-management messages; this PC is not managed by a company.", high=False)
    if nome == "WinRM" and not pc.managed and automatico:
        return pc.finding(servizio, "insecure", "demand", "Remote management of the PC is always listening, and no company manages this PC.", high=False)
    if nome in XBOX and ctx.get("xbox") is False:
        return pc.finding(servizio, "unused", "disabled", "Xbox and Game Pass services, but the Xbox app is not installed.",
                          "Games from the Microsoft Store or Game Pass will not start or save online.")
    if nome == "PhoneSvc" and ctx.get("phone_link") is False:
        return pc.finding(servizio, "unused", "disabled", "Phone calls from the PC, but Phone Link is not installed.", high=False)
    if nome in HARDWARE and ctx.get(HARDWARE[nome][0]) == 0 and on:
        return pc.finding(servizio, "unused", "demand", HARDWARE[nome][1], high=False)
    if nome in ("Spooler", "PrintNotify") and ctx.get("printers") == 0:
        return pc.finding(servizio, "unused", "disabled", "No printer is installed.",
                          "Nothing can be printed, Microsoft Print to PDF included, until you turn it back on.")
    if nome == "SysMain" and ctx.get("ssd") is True and on:
        return pc.finding(servizio, "heavy", "disabled", "Preloads apps into memory; on an SSD the gain is small, but it can keep the disk busy.",
                          "The programs you use most may open slightly slower.")
    if nome == "SharedAccess" and automatico and not pc.managed:
        return pc.finding(servizio, "insecure", "demand", "Internet Connection Sharing starts with Windows.",
                          "Virtual machines and the mobile hotspot use it: Windows starts it when they ask for it.")
    return None


def _third_party(servizio: dict, pc: _Pc) -> Optional[dict]:
    """Services of other makers. What they do is read from their names, so every one of them asks for confirmation."""
    testo = _text(servizio)
    if not servizio.get("path") or KEEP_ALWAYS.search(testo):  # no program to look at: nothing to judge
        return None
    automatico = _start(servizio) in AUTO
    in_uso = servizio.get("state") == "Running"
    if UPDATER.search(testo):
        return pc.updater(servizio)
    if TELEMETRY.search(testo):
        return pc.finding(servizio, "telemetry", "disabled", "By its name, it collects usage data or crash reports for its maker.",
                          "The maker no longer receives usage data; the program should work as before.")
    if KEEP_DRIVERS.search(testo):
        return None
    if REMOTE.search(testo) and (automatico or in_uso):
        return pc.finding(servizio, "remote", "demand", "Remote control is always ready to accept connections.",
                          "Nobody can connect to this PC until you open the program: do not change it if you need unattended access.")
    if USER_WRITABLE.search(str(servizio.get("path") or "")) and (automatico or in_uso):
        return pc.finding(servizio, "suspicious", "disabled", "Runs from a folder any program can write to: check what it is.",
                          "The program that installed it may stop working.")
    if not automatico:
        return None  # Manual: its program starts it when it needs it
    if VENDOR.search(testo):
        return pc.finding(servizio, "vendor", "demand", "A utility of the maker of a device: lights, profiles, keys or fans.",
                          "Lights, profiles, special keys or fan curves may stop working until you open the maker's program.")
    if HELPER.search(testo):
        return pc.finding(servizio, "helper", "demand", "Helps another program and starts with Windows even when you do not use that program.",
                          "The program it helps may ask for permission more often, open more slowly or lose some functions.")
    memoria, cpu = servizio.get("memory_mb") or 0, servizio.get("cpu_pct") or 0
    if in_uso and (servizio.get("shared") or 0) <= 1 and (memoria >= HEAVY_MB or cpu >= HEAVY_CPU):
        return pc.finding(servizio, "heavy", "demand", "Uses a lot of memory or processor from the start of Windows.",
                          "The program it belongs to may not work until the service is started.")
    return None


def analyze(raw: object, changed: Iterable[str] = ()) -> dict:
    """Findings for the services of this PC. `changed`: services this suite already changed (to notice the ones that came back)."""
    dati: dict = raw if isinstance(raw, dict) else {}
    contesto = dati.get("context")
    ctx: dict = contesto if isinstance(contesto, dict) else {}
    pc = _Pc(ctx, [t for t in op.come_lista(dati.get("tasks")) if isinstance(t, dict)], changed)
    servizi = [s for s in op.come_lista(dati.get("services")) if isinstance(s, dict) and s.get("name")]
    protetti = {n.lower() for n in op.SERVIZI_PROTETTI}
    risultati: List[dict] = []
    for servizio in servizi:
        if servizio["name"].lower() in protetti:
            continue
        trovato = _microsoft(servizio, pc) if is_microsoft(servizio) else _third_party(servizio, pc)
        if trovato:
            risultati.append(trovato)
    ordine = list(CATEGORIES)
    risultati.sort(key=lambda f: (f["impact"] == "high", ordine.index(f["category"]), str(f["display"]).lower()))
    return {"findings": risultati, "context": ctx, "managed": pc.managed, "admin": pc.admin, "services": len(servizi),
            "third_party": sum(1 for s in servizi if not is_microsoft(s))}


def collect(ctx=None) -> dict:
    ctx = ctx or op.Contesto(anteprima=True)
    try:
        cambiati = list(op.leggi_backup())
    except (OSError, ValueError):
        cambiati = []
    return analyze(ctx.powershell_json(SCRIPT, 180), cambiati)


def apply(ctx, findings: Iterable[dict], names: Optional[Iterable[str]] = None, confirmed: Iterable[str] = ()) -> op.Esito:
    """Applies the low-impact findings, or the named ones, each to its own target start type.
    A high-impact service must also be in `confirmed`: otherwise nothing at all is changed."""
    tutti = list(findings)
    if names is None:
        scelti = [f for f in tutti if f.get("impact") == "low"]
    else:
        richiesti = set(names)
        scelti = [f for f in tutti if f["name"] in richiesti]
    confermati = set(confirmed)
    da_confermare = [f for f in scelti if f.get("impact") != "low" and f["name"] not in confermati]
    if da_confermare:
        raise ConfirmationNeeded(da_confermare)
    per_obiettivo: Dict[str, List[str]] = {}
    for f in scelti:
        per_obiettivo.setdefault(f["target"], []).append(f["name"])
    if not per_obiettivo:
        return op.Esito(op.Stato.OK, "no service to change")
    riusciti = falliti = 0
    for obiettivo, nomi in per_obiettivo.items():
        fatti, errori = op.imposta_servizi(ctx, nomi, obiettivo)
        riusciti, falliti = riusciti + fatti, falliti + errori
    return op.esito_servizi(ctx, riusciti, falliti)


def current_start(nome: str) -> Optional[str]:
    """The start type Windows has now for a service, straight from the registry; None when the service is gone."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{nome}") as chiave:
            return {2: "auto", 3: "demand", 4: "disabled"}.get(winreg.QueryValueEx(chiave, "Start")[0])
    except OSError:
        return None


def verify(findings: Iterable[dict]) -> List[dict]:
    """Reads back what really changed: some programs protect their services or put them back at once."""
    esiti = []
    for f in findings:
        adesso = current_start(f["name"])
        esiti.append({"name": f["name"], "display": f["display"], "target": f["target"], "now": adesso, "ok": adesso == f["target"]})
    return esiti


def apply_recommended(ctx) -> op.Esito:
    """The "Disable unnecessary services" action: analyse this PC, then change only what has a low impact.
    Updaters, helpers and the like are listed and left to the user, also when the action runs from a schedule."""
    analisi = collect(ctx)
    attesa = [f for f in analisi["findings"] if f["impact"] != "low"]
    for f in analisi["findings"]:
        if f["impact"] == "low":
            ctx.scrivi(f"  {f['display']} ({f['name']}): {f['label']}, {f['start']} -> {f['target']}")
    if attesa:
        ctx.scrivi(f"  Not changed, they need your confirmation in Services: {', '.join(f['display'] for f in attesa)}")
    return apply(ctx, analisi["findings"])
