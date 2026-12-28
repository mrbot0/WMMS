<#
  Tries the MSI from beginning to end on a throwaway Windows: the job "msi" of .github/workflows/tests.yml.
  Installation, update to a newer package, removal that keeps the data, removal without Python that deletes it. It installs
  and removes the console of the PC for real, so it refuses to run anywhere else.
#>
param([Parameter(Mandatory)][string]$Msi, [Parameter(Mandatory)][string]$Newer, [Parameter(Mandatory)][string]$Logs)
$ErrorActionPreference = "Stop"
if ($env:GITHUB_ACTIONS -ne "true") { throw "Only on a GitHub runner: this script installs and removes the console of the PC it runs on." }
New-Item -ItemType Directory $Logs -Force | Out-Null
$Logs = (Resolve-Path $Logs).Path
$app = "$env:ProgramFiles\Windows Maintenance Manager"
$python = (Get-Command python).Source
$key = "HKLM:\SOFTWARE\Windows Maintenance Manager"
$tasks = "\WindowsMaintenanceManager\WMM-Autostart", "\Windows Maintenance Manager\Background agent"
$script:bad = 0

function Check($Ok, [string]$What) {
  $Ok = [bool]$Ok
  Write-Host ("  [{0}] {1}" -f $(if ($Ok) { " OK " } else { "FAIL" }), $What)
  if (-not $Ok) { $script:bad++ }
}
function Invoke-Msi([string]$Name, [string[]]$Options) {
  $run = Start-Process msiexec -ArgumentList ($Options + @("/qn", "/norestart", "/l*v", "`"$Logs\$Name.log`"")) -PassThru -Wait
  Check ($run.ExitCode -in 0, 3010) "Windows Installer ends well ($Name`: $($run.ExitCode))"
}
function Get-Info { try { Invoke-RestMethod "http://127.0.0.1:8765/api/v1/agent/info" -TimeoutSec 3 } catch { $null } }
function Start-Console {
  Start-Process $python -ArgumentList "-I", "`"$app\wmm.py`"", "--no-browser" -WindowStyle Hidden
  $end = (Get-Date).AddSeconds(60)
  do { $i = Get-Info; if ($i) { return $i }; Start-Sleep 1 } while ((Get-Date) -lt $end)
}
function Add-Tasks { foreach ($t in $tasks) { schtasks /Create /F /TN $t /SC ONCE /ST 23:59 /TR "`"$python`" -I `"$app\wmm.py`" --background" | Out-Null } }
function Get-Tasks { @($tasks | Where-Object { schtasks /Query /TN $_ 2>$null }).Count }

Write-Host "1. Installation"
Invoke-Msi "1-install" "/i", "`"$Msi`"", "PYTHONEXE=`"$python`""
Check (Test-Path "$app\wmm.py") "the program is in Program Files"
Check ((Get-ItemProperty $key -ErrorAction SilentlyContinue).Installed -eq 1) "Windows knows it"
Check ($null -ne (Start-Console)) "the console answers"
Add-Tasks
Check ((Get-Tasks) -eq 2) "it has its tasks"

Write-Host "`n2. Update: the tasks must survive it"
Get-CimInstance Win32_Process -Filter "Name like 'py%'" | Where-Object { $_.CommandLine -like "*$app\wmm.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Invoke-Msi "2-update" "/i", "`"$Newer`"", "PYTHONEXE=`"$python`""
Check (Test-Path "$app\wmm.py") "the program is there"
Check ((Get-Tasks) -eq 2) "the tasks are still there"
Check (Test-Path "$app\dati\wmm.db") "the history is still there"

Write-Host "`n3. Removal with the console open: the data stays"
Check ($null -ne (Start-Console)) "the console answers"
Invoke-Msi "3-remove" "/x", "`"$Newer`"", "PYTHONEXE=`"$python`""
Check ($null -eq (Get-Info)) "the console is closed"
Check (-not (Test-Path "$app\wmm") -and -not (Test-Path "$app\wmm.py")) "the program is gone, caches included"
Check ((Get-Tasks) -eq 0) "the tasks are gone"
Check (-not (Test-Path $key)) "Windows forgot it"
Check (Test-Path "$app\dati\wmm.db") "the data stays, nobody asked to delete it"

Write-Host "`n4. Removal on a PC where Python is gone, with the data"
Invoke-Msi "4-install" "/i", "`"$Newer`"", "PYTHONEXE=`"$python`""
Remove-Item "HKLM:\SOFTWARE\Python" -Recurse -Force -ErrorAction SilentlyContinue
Invoke-Msi "4-remove" "/x", "`"$Newer`"", "DELETEDATA=1"
Check (-not (Test-Path $app)) "nothing is left, data included"

if ($script:bad) { Write-Host "`n$($script:bad) checks failed"; exit 1 }
Write-Host "`nEverything works."
exit 0
