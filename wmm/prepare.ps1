<#
  Finds the Python the console runs with, or installs it (2.26). Called by start_wmm.bat when none is recorded in
  python.path, or the recorded one no longer works; the setup does the same by itself.
    -Out   file that receives the path of python.exe
    -Lang  it or en; without it, the language of Windows
    -Find  look only: nothing is downloaded
  The installer comes from python.org and runs only when both its SHA-256 and its signature are right. It installs for
  all users: the scheduled tasks run as SYSTEM, and must not depend on a Python that a standard user can change.
#>
param([string]$Out = "", [string]$Lang = "", [switch]$Find, [switch]$Pause)

# Started from PowerShell 7, its modules would come before the ones of Windows PowerShell and would not load here.
$env:PSModulePath = ($env:PSModulePath -split ";" | Where-Object { "$_\" -notlike "*\PowerShell\*" }) -join ";"

$Version = "3.12.10"
$Url = "https://www.python.org/ftp/python/$Version/python-$Version-amd64.exe"
$Sha256 = "67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb"
$Signer = "Python Software Foundation"
$WingetId = "Python.Python.3.12"
$Folder = Join-Path $env:ProgramFiles "Python312"

if (-not $Lang) { $Lang = (Get-UICulture).TwoLetterISOLanguageName }
$Words = if ($Lang -eq "it") { @{
  Looking   = "Cerco Python, il programma con cui funziona la console..."
  Found     = "Trovato:"
  Old       = "La console richiede Windows 10 versione 1809 o successiva, a 64 bit."
  Missing   = "Python non c'è o non funziona: lo scarico da python.org (circa 26 MB)."
  Rights    = "Windows chiede il permesso di installarlo per tutti gli utenti: rispondi Sì."
  Wrong     = "Il file scaricato non è quello pubblicato da python.org: non viene eseguito."
  Failed    = "Non riuscito:"
  Winget    = "Provo con winget..."
  PerUser   = "Uso il Python del tuo utente: le pianificazioni restano spente finché non ne installi uno per tutti gli utenti."
  Nothing   = "Python non è stato installato. Controlla la connessione a Internet e riprova, oppure installalo da https://www.python.org/downloads/ scegliendo l'installazione per tutti gli utenti."
  Close     = "Premi Invio per chiudere"
} } else { @{
  Looking   = "Looking for Python, the program the console runs with..."
  Found     = "Found:"
  Old       = "The console needs Windows 10 version 1809 or later, 64-bit."
  Missing   = "Python is missing or does not work: downloading it from python.org (about 26 MB)."
  Rights    = "Windows asks for the permission to install it for all users: answer Yes."
  Wrong     = "The downloaded file is not the one published by python.org: it is not run."
  Failed    = "Did not work:"
  Winget    = "Trying with winget..."
  PerUser   = "Using the Python of your user: schedules stay off until one is installed for all users."
  Nothing   = "Python was not installed. Check the internet connection and try again, or install it from https://www.python.org/downloads/ choosing the installation for all users."
  Close     = "Press Enter to close"
} }

function Test-Python([string]$Exe) {
  # The alias of the Microsoft Store is not a Python: it opens the Store.
  if (-not $Exe -or $Exe -like "*\WindowsApps\*" -or -not (Test-Path -LiteralPath $Exe -PathType Leaf)) { return $false }
  $ErrorActionPreference = "Continue"
  try { & $Exe -I -c "import ctypes, sqlite3, ssl, sys; sys.exit(sys.version_info[:2] < (3, 9))" *> $null } catch { return $false }
  return $LASTEXITCODE -eq 0
}

function Get-Registered([string[]]$Roots) {
  foreach ($root in $Roots) {
    foreach ($key in @(Get-ChildItem $root -ErrorAction SilentlyContinue)) {
      $path = Get-ItemProperty (Join-Path $key.PSPath "InstallPath") -ErrorAction SilentlyContinue
      if (-not $path) { continue }
      $exe = if ($path.ExecutablePath) { $path.ExecutablePath } elseif ($path."(default)") { Join-Path $path."(default)" "python.exe" }
      if ($exe) { [pscustomobject]@{ Version = [version]("0" + ($key.PSChildName -replace "[^\d.].*$", "")); Exe = $exe } }
    }
  }
}

function Find-Python([switch]$PerUser) {
  if ($PerUser) {
    $all = @(Get-Registered "HKCU:\SOFTWARE\Python\PythonCore") + @(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object { [pscustomobject]@{ Version = [version]"0.0"; Exe = $_.Source } })
  } else {
    $all = @(Get-Registered "HKLM:\SOFTWARE\Python\PythonCore", "HKLM:\SOFTWARE\WOW6432Node\Python\PythonCore") +
      @(Get-ChildItem (Join-Path $env:ProgramFiles "Python3*\python.exe") -ErrorAction SilentlyContinue | ForEach-Object {
        [pscustomobject]@{ Version = [version]("0" + ($_.Directory.Name -replace "^Python(\d)(\d+).*$", '$1.$2')); Exe = $_.FullName } })
  }
  foreach ($one in $all | Sort-Object Version -Descending) { if (Test-Python $one.Exe) { return $one.Exe } }
}

function Install-Downloaded {
  $work = Join-Path $env:TEMP ("wmm-python-" + [guid]::NewGuid().ToString("N"))
  New-Item -ItemType Directory $work | Out-Null
  $file = Join-Path $work "python-$Version-amd64.exe"
  $held = $null
  try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"  # the bar of PowerShell 5.1 makes the download ten times slower
    Invoke-WebRequest -Uri $Url -OutFile $file -UseBasicParsing
    # Nobody can change the file between the check and the installation, which runs as administrator.
    $held = [IO.File]::Open($file, "Open", "Read", "Read")
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $Sha256 -or $signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notlike "*$Signer*") {
      Write-Host $Words.Wrong -ForegroundColor Red
      return
    }
    Write-Host $Words.Rights
    # The second time it repairs: the same version may be registered in Windows with its files gone.
    foreach ($repair in $false, $true) {
      $options = if ($repair) { "/repair", "/passive" } else { "/passive", "InstallAllUsers=1", "PrependPath=0", "Include_test=0", "Include_launcher=0", "Shortcuts=0", "TargetDir=`"$Folder`"" }
      $run = Start-Process -FilePath $file -ArgumentList $options -Verb RunAs -Wait -PassThru
      $python = Find-Python
      if ($python) { return $python }
      if ($run.ExitCode -notin 0, 3010) { throw "python-$Version-amd64.exe: $($run.ExitCode)" }
    }
  } catch {
    Write-Host "$($Words.Failed) $($_.Exception.Message)" -ForegroundColor Yellow
  } finally {
    if ($held) { $held.Dispose() }
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
  }
}

function Install-WithWinget {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { return }
  Write-Host $Words.Winget
  winget install --id $WingetId --exact --scope machine --silent --accept-package-agreements --accept-source-agreements | Out-Host
  Find-Python
}

$os = [Environment]::OSVersion.Version
if ($os.Build -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) { Write-Host $Words.Old -ForegroundColor Red; $python = $null }
else {
  Write-Host $Words.Looking
  $python = Find-Python
  if (-not $python -and -not $Find) {
    Write-Host $Words.Missing
    $python = Install-Downloaded
    if (-not $python) { $python = Install-WithWinget }
  }
  if (-not $python) {
    $python = Find-Python -PerUser
    if ($python) { Write-Host $Words.PerUser -ForegroundColor Yellow }
  }
  if (-not $python) { Write-Host $Words.Nothing -ForegroundColor Red }
}
if (-not $python) {
  if ($Pause) { Read-Host $Words.Close | Out-Null }
  exit 1
}
Write-Host "$($Words.Found) $python"
# Read by start_wmm.bat, which uses the code page of the console.
if ($Out) { [IO.File]::WriteAllText($Out, "$python`r`n", [Text.Encoding]::GetEncoding([Globalization.CultureInfo]::CurrentCulture.TextInfo.OEMCodePage)) }
