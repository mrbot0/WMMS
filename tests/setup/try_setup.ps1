<#
  Tries the setup from beginning to end on a throwaway Windows: the job "setup" of .github/workflows/tests.yml.
  It removes Python, installs, starts, updates and uninstalls for real, so it refuses to run anywhere else.
#>
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Logs)
$ErrorActionPreference = "Stop"
$Logs = [IO.Path]::GetFullPath($Logs, $PWD.Path)  # the uninstaller works from another folder
$Setup = [IO.Path]::GetFullPath($Setup, $PWD.Path)
if ($env:GITHUB_ACTIONS -ne "true") { throw "Only on a GitHub runner: this script uninstalls Python and the console of the PC it runs on." }
New-Item -ItemType Directory $Logs -Force | Out-Null
$app = "$env:ProgramFiles\WindowsMaintenanceManager"
$task = "\WindowsMaintenanceManager\WMM-Autostart"
$script:bad = 0

function Check($Ok, [string]$What) {
  $Ok = [bool]$Ok
  Write-Host ("  [{0}] {1}" -f $(if ($Ok) { " OK " } else { "FAIL" }), $What)
  if (-not $Ok) { $script:bad++ }
}
function Get-Info { try { Invoke-RestMethod "http://127.0.0.1:8765/api/v1/agent/info" -TimeoutSec 3 } catch { $null } }
function Wait-Info([int]$Seconds) {
  $end = (Get-Date).AddSeconds($Seconds)
  do { $i = Get-Info; if ($i) { return $i }; Start-Sleep 1 } while ((Get-Date) -lt $end)
}
function Invoke-Setup([string]$Name, [string[]]$Options) {
  $time = Measure-Command { $script:run = Start-Process $Setup -ArgumentList (@("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$Logs\$Name.log`"") + $Options) -PassThru; $script:run.WaitForExit() }
  Write-Host ("{0}: exit code {1} in {2:n0} s" -f $Name, $script:run.ExitCode, $time.TotalSeconds)
  Check ($script:run.ExitCode -eq 0) "the setup ends well"
}
function Remove-Python {
  $keys = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*"
  $installed = { @(Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match "^Python 3\.12\.\d+ " }) }
  foreach ($one in & $installed | Where-Object QuietUninstallString) {
    Write-Host "Removing $($one.DisplayName)"
    $exe, $rest = [regex]::Match($one.QuietUninstallString, '^"([^"]+)"\s*(.*)$').Groups[1, 2].Value
    if (Test-Path $exe) { Start-Process $exe -ArgumentList $rest -Wait }
  }
  # The runner keeps its Python in a folder of its own, with only the parts registered and their packages gone: they cannot be
  # removed, and the installer of the same version finds them, says that all is well and installs nothing. They are forgotten
  # instead, like actions/python-versions does before it installs another one.
  $products = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\UserData\S-1-5-18\Products"
  foreach ($key in @(Get-ChildItem $products -ErrorAction SilentlyContinue)) {
    $name = (Get-ItemProperty (Join-Path $key.PSPath "InstallProperties") -ErrorAction SilentlyContinue).DisplayName
    if ($name -match "^Python 3\.12\.\d+ ") { Write-Host "Forgetting $name"; Remove-Item $key.PSPath -Recurse -Force }
  }
  foreach ($key in @(Get-ChildItem "HKLM:\SOFTWARE\Classes\Installer\Products" -ErrorAction SilentlyContinue)) {
    if ((Get-ItemProperty $key.PSPath).ProductName -match "^Python 3\.12\.\d+ ") { Remove-Item $key.PSPath -Recurse -Force }
  }
  & $installed | ForEach-Object { Remove-Item $_.PSPath -Recurse -Force }
  Remove-Item "HKLM:\SOFTWARE\Python", "HKLM:\SOFTWARE\WOW6432Node\Python" -Recurse -Force -ErrorAction SilentlyContinue
}
# 2.29: the removal asked from the page. The console takes its key from the environment, as after an update.
$env:WMM_NEXT_KEY = [guid]::NewGuid().ToString("N")
$secret = $env:WMM_NEXT_KEY
function Request-Removal([bool]$Data) {
  $address, $headers = "http://127.0.0.1:8765/api/v1/agent/uninstall", @{ "X-WMM-Token" = $secret }
  Write-Host "  $(Invoke-RestMethod $address -Headers $headers | ConvertTo-Json -Compress)"
  for ($n = 0; $n -lt 30; $n++) {  # the first looks of a console that has just opened may still be in progress
    try { return Invoke-RestMethod $address -Method Post -Headers $headers -ContentType "application/json" -Body (@{ confirmed = $true; delete_data = $Data } | ConvertTo-Json) }
    catch { $why = "$($_.ErrorDetails.Message)"; Start-Sleep 2 }
  }
  Write-Host "  refused: $why"
}
function Wait-Gone([string]$Path, [int]$Seconds) { $end = (Get-Date).AddSeconds($Seconds); while ((Test-Path $Path) -and (Get-Date) -lt $end) { Start-Sleep 1 }; -not (Test-Path $Path) }
$entry = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\WindowsMaintenanceManager"

function Get-TaskXml { (schtasks /Query /TN $task /XML 2>$null) -join "`n" }

# The runner comes with Python: a new PC does not.
Remove-Python
$env:PATH = ($env:PATH -split ";" | Where-Object { $_ -notmatch "Python" }) -join ";"
foreach ($name in "pythonLocation", "PYTHONHOME", "PYTHONPATH", "Python3_ROOT_DIR", "Python_ROOT_DIR") { Remove-Item "env:$name" -ErrorAction SilentlyContinue }
Check (-not (Test-Path "$env:ProgramFiles\Python312")) "there is no Python for all users"

Write-Host "`n1. First installation, in Italian, without Python"
Invoke-Setup "1-first" "/LANG=italian", "/TASKS=desktopicon,autostart"
if ($script:run.ExitCode) {
  Copy-Item "$env:TEMP\Python 3.12*.log" $Logs -ErrorAction SilentlyContinue
  throw "Nothing was installed: the logs say why."
}
Check (Test-Path "$env:ProgramFiles\Python312\python.exe") "Python was downloaded and installed for all users"
Check ((Get-Content "$app\python.path" -ErrorAction SilentlyContinue) -eq "$env:ProgramFiles\Python312\python.exe") "the Python of every start is recorded"
$settings = Get-Content "$app\dati\app_settings.json" -Raw -ErrorAction SilentlyContinue
Check ($settings -match '"console_lang": "it"') "the language of the setup is the one of the console"
Check ((Get-TaskXml) -match "Python312\\pythonw.exe") "the start at sign-in is registered"
Check (Test-Path "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\Windows Maintenance Manager.lnk") "the Start menu has the console"
Check (Test-Path "$env:PUBLIC\Desktop\Windows Maintenance Manager.lnk") "the desktop has the console"
$writers = (Get-Acl "$app\wmm\setup.py").Access | Where-Object { $_.IdentityReference -match "\\Users$|Everyone" -and "$($_.FileSystemRights)" -match "Write|Modify|FullControl" }
Check (-not $writers) "only administrators can change the program"
Check ($null -eq (Get-Info)) "a silent setup opens nothing by itself"

Write-Host "`n2. Start from the shortcut, with a task that points to a Python that is gone"
(Get-TaskXml).Replace("Python312", "Python399") -replace "^\s*<\?xml[^>]*\?>", '<?xml version="1.0" encoding="UTF-16"?>' | Out-File "$Logs\old-task.xml" -Encoding unicode
schtasks /Create /F /TN $task /XML "$Logs\old-task.xml" | Out-Null
Check ((Get-TaskXml) -match "Python399") "the task is broken on purpose"
Start-Process "$app\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden
$info = Wait-Info 90
Check ($null -ne $info) "the console answers"
Check ($info.admin -eq $true) "with administrator rights"
$page = (Invoke-WebRequest "http://127.0.0.1:8765/" -UseBasicParsing).Content
Check ($page -match '<html lang="it" data-lang="it">') "the page is in Italian and does not ask again"
for ($n = 0; $n -lt 60 -and (Get-TaskXml) -match "Python399"; $n++) { Start-Sleep 1 }
Check ((Get-TaskXml) -match "Python312\\pythonw.exe") "the start mended the task"
Start-Process "$app\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden -Wait
Start-Sleep 8
$consoles = @(Get-CimInstance Win32_Process -Filter "Name like 'py%'" | Where-Object { $_.CommandLine -like "*WindowsMaintenanceManager*" })
Check ($consoles.Count -eq 1) "a second start does not open a second console ($($consoles.Count))"

Write-Host "`n3. Update while the console is open, saying nothing about the language"
$before = $consoles[0].ProcessId
Invoke-Setup "3-update" @()
$info = Wait-Info 90
Check ($null -ne $info) "the console is open again"
$now = @(Get-CimInstance Win32_Process -Filter "Name like 'py%'" | Where-Object { $_.CommandLine -like "*WindowsMaintenanceManager*" })
Check ($now.Count -eq 1 -and $now[0].ProcessId -ne $before) "it is a new one"
Check ((Get-Content "$app\dati\app_settings.json" -Raw) -match '"console_lang": "it"') "the language is still Italian"
Check (Test-Path "$app\dati\wmm.db") "the history is still there"

Write-Host "`n4. Somebody removes Python: the next start puts it back"
$now | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Remove-Python
Check (-not (Test-Path "$env:ProgramFiles\Python312\python.exe")) "Python is gone"
Start-Process "$app\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden
$info = Wait-Info 240
Check ($null -ne $info) "the console answers again"
Check (Test-Path "$env:ProgramFiles\Python312\python.exe") "Python is back"

Write-Host "`n5. Uninstallation with the console open"
$uninstall = Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$Logs\5-uninstall.log`"" -PassThru -Wait
Start-Sleep 3
Check ($uninstall.ExitCode -eq 0) "the uninstaller ends well ($($uninstall.ExitCode))"
Check ($null -eq (Get-Info)) "the console is closed"
Check (-not (Test-Path "$app\wmm") -and -not (Test-Path "$app\wmm.py") -and -not (Test-Path "$app\python.path")) "the program is gone"
Check (Test-Path "$app\dati\wmm.db") "the data stays, nobody asked to delete it"
Check (-not (Get-TaskXml)) "the tasks are gone"
Check (-not (Test-Path "$env:PUBLIC\Desktop\Windows Maintenance Manager.lnk")) "the shortcuts are gone"
Check (Test-Path "$env:ProgramFiles\Python312\python.exe") "Python stays: other programs may use it"

Write-Host "`n5b. The same asked from the console, data included"
Invoke-Setup "5b-again" "/LANG=italian"
Check (-not (Test-Path $entry)) "Windows lists the program once"
Start-Process "$app\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden
Check ($null -ne (Wait-Info 90)) "the console answers"
$answer = Request-Removal $true
Check ($answer.removing -and $answer.kind -eq "setup") "the console hands over to the uninstaller of the setup ($($answer.kind))"
Check (Wait-Gone $app 120) "nothing is left, data included"
Check ($null -eq (Get-Info)) "the console is closed"

Write-Host "`n6. Installation from the folder, without the setup"
Start-Process "$PSScriptRoot\..\..\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden
$info = Wait-Info 120
Check ($null -ne $info) "the console answers"
Check (Test-Path "$app\wmm.py") "it is installed in Program Files"
$icon = "$env:PUBLIC\Desktop\Windows Maintenance Manager.lnk"
$line = Get-ItemProperty $entry -ErrorAction SilentlyContinue
Check ($line.DisplayName -eq "Windows Maintenance Manager" -and $line.DisplayVersion -eq $info.version) "Windows › Installed apps lists it ($($line.DisplayVersion))"
Check ((Test-Path $icon) -and (New-Object -ComObject WScript.Shell).CreateShortcut($icon).TargetPath -eq "$app\start_wmm.bat") "the desktop has the console here too"
Write-Host "  $($line.QuietUninstallString)"
$exe, $rest = [regex]::Match($line.QuietUninstallString, '^"([^"]+)"\s*(.*)$').Groups[1, 2].Value  # as Windows starts it
$removal = Start-Process $exe -ArgumentList $rest -PassThru -Wait
Check ($removal.ExitCode -eq 0 -and (Wait-Gone "$app\wmm" 90)) "its line in Windows removes the program, with the console open ($($removal.ExitCode))"
if (Test-Path "$app\dati\uninstall.log") { Copy-Item "$app\dati\uninstall.log" "$Logs\6-removal.log" }
Check ((Wait-Gone $entry 15) -and -not (Test-Path $icon) -and -not (Test-Path "$app\wmm.py") -and $null -eq (Get-Info)) "line, shortcut and console are gone too"
Check (Test-Path "$app\dati\wmm.db") "the data stays, nobody asked to delete it"

Write-Host "`n6b. Again, asked from the console, data included"
Start-Process "$PSScriptRoot\..\..\start_wmm.bat" -ArgumentList "--hidden", "--no-browser" -WindowStyle Hidden
Check ($null -ne (Wait-Info 120)) "the console answers"
$answer = Request-Removal $true
Check ($answer.removing -and $answer.kind -eq "copy") "the console removes itself ($($answer.kind))"
Check (Wait-Gone $app 90) "nothing is left, data included"
Check (-not (Test-Path $entry)) "Windows does not list it any more"
# The last message waits for a click that nobody gives here.
Get-CimInstance Win32_Process -Filter "Name like 'py%'" | Where-Object { $_.CommandLine -like "*wmm.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Write-Host "`n7. Pictures of the setup, for who reads the result"
function Save-Screen([string]$Name) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $area = [Windows.Forms.Screen]::PrimaryScreen.Bounds
  $picture = [Drawing.Bitmap]::new($area.Width, $area.Height)
  [Drawing.Graphics]::FromImage($picture).CopyFromScreen($area.Location, [Drawing.Point]::Empty, $area.Size)
  $picture.Save("$Logs\$Name.png")
}
function Close-Setup { Get-Process | Where-Object { $_.Path -eq $Setup -or $_.Name -like "WindowsMaintenanceManager-Setup*" } | Stop-Process -Force; Start-Sleep 1 }
try {
  Remove-Python
  Start-Process $Setup; Start-Sleep 5; Save-Screen "a-language"; Close-Setup
  Start-Process $Setup -ArgumentList "/LANG=italian"; Start-Sleep 5; Save-Screen "b-choices"
  [Windows.Forms.SendKeys]::SendWait("%a"); Start-Sleep 3; Save-Screen "c-ready"; Close-Setup
} catch { Write-Host "No pictures: $_" }

if (Test-Path "$app\dati\wmm-console.log") { Copy-Item "$app\dati\wmm-console.log" $Logs }
if ($script:bad) { Write-Host "`n$($script:bad) checks failed"; exit 1 }
Write-Host "`nEverything works."
exit 0  # not the code of the last program asked
