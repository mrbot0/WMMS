; Windows Maintenance Manager setup (Inno Setup 6). Built by tools/build_installer.ps1:
;   ISCC /DAppVersion=2.6.0 /DSourceDir=<unzipped release folder> /DOutputDir=<folder> [/DSignToolCmd /Swmmsign=...] WindowsMaintenanceManager.iss
; With a code-signing certificate the setup and its uninstaller are both signed (SmartScreen and antivirus trust them);
; without one the build still works and the setup is simply unsigned.
; It installs into Program Files\WindowsMaintenanceManager, the protected folder the scheduled runs need, and keeps the
; data folder (dati) on upgrade, and on uninstall unless the person asks to delete it.
; 2.26: the person chooses the language, which becomes the language of the console; Python is found, or downloaded from
; python.org when it is missing; an open console is closed and opened again; what is left to do in Windows (tasks,
; permissions) is done by wmm/setup.py. 2.29: the uninstaller waits for the end of a maintenance, and takes from the console
; the answer about the data (/DELETEDATA, /KEEPDATA; wmm/uninstall.py). The whole journey is tried by the job "setup" of .github/workflows/tests.yml.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\release\WindowsMaintenanceManager"
#endif
#ifndef OutputDir
  #define OutputDir "..\release"
#endif
; The same three values as wmm/runtime.py and wmm/prepare.ps1 (a test compares them).
#define PythonVersion "3.12.10"
#define PythonUrl "https://www.python.org/ftp/python/" + PythonVersion + "/python-" + PythonVersion + "-amd64.exe"
#define PythonSha256 "67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb"

[Setup]
AppId={{6E0B8E52-3C7B-4C1E-9B8F-6A2D5C1F7E31}
AppName=Windows Maintenance Manager
AppVersion={#AppVersion}
AppVerName=Windows Maintenance Manager {#AppVersion}
AppPublisher=mrbot0
AppPublisherURL=https://github.com/mrbot0/WMMS
AppSupportURL=https://github.com/mrbot0/WMMS/issues
AppUpdatesURL=https://github.com/mrbot0/WMMS/releases
DefaultDirName={autopf}\WindowsMaintenanceManager
DisableDirPage=yes
DefaultGroupName=Windows Maintenance Manager
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename=WindowsMaintenanceManager-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=yes
SetupLogging=yes
; The consoles are closed by PrepareToInstall, which knows whether a maintenance run is in progress.
CloseApplications=no
SetupIconFile={#SourceDir}\wmm\wmm.ico
UninstallDisplayIcon={app}\wmm\wmm.ico
UninstallDisplayName=Windows Maintenance Manager
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Windows Maintenance Manager setup
#ifdef SignToolCmd
SignTool=wmmsign
SignedUninstaller=yes
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
english.AppComment=Maintenance console for this PC
italian.AppComment=Console di manutenzione di questo PC
english.Autostart=Start the console when I sign in to Windows
italian.Autostart=Avvia la console quando accedo a Windows
english.StartGroup=Start:
italian.StartGroup=Avvio:
english.OpenConsole=Open the console (it opens in the browser in a few seconds)
italian.OpenConsole=Apri la console (si apre nel browser tra qualche secondo)
english.Needed=What the console needs:
italian.Needed=Che cosa serve alla console:
english.WindowsOk=Windows %1: fine
italian.WindowsOk=Windows %1: va bene
english.PythonOk=Python: already on this PC (%1)
italian.PythonOk=Python: c'è già su questo PC (%1)
english.PythonMissing=Python {#PythonVersion}: missing, it will be downloaded from python.org and installed (about 26 MB)
italian.PythonMissing=Python {#PythonVersion}: manca, verrà scaricato da python.org e installato (circa 26 MB)
english.LanguageOk=Language of the console: English
italian.LanguageOk=Lingua della console: italiano
english.PythonFailed=Python could not be installed, and the console needs it. Check the internet connection and press Back to try again, or install Python from python.org choosing the installation for all users. Nothing was changed.
italian.PythonFailed=Non è stato possibile installare Python, che serve alla console. Controlla la connessione a Internet e torna indietro per riprovare, oppure installa Python da python.org scegliendo l'installazione per tutti gli utenti. Non è stato modificato niente.
english.Busy=The console is running a maintenance. Wait for its end, then press Back and try again. Nothing was changed.
italian.Busy=La console sta eseguendo una manutenzione. Aspetta la fine, poi torna indietro e riprova. Non è stato modificato niente.
english.StillOpen=A console is still open. Close it with the power button at the top right, then press Back and try again. Nothing was changed.
italian.StillOpen=C'è ancora una console aperta. Chiudila con il pulsante di spegnimento in alto a destra, poi torna indietro e riprova. Non è stato modificato niente.
english.NotWorking=The new version does not work with the Python of this PC (%1). Nothing was changed.
italian.NotWorking=La nuova versione non funziona con il Python di questo PC (%1). Non è stato modificato niente.
english.Finishing=Setting up the console...
italian.Finishing=Preparo la console...
english.AfterWarning=The console is installed, but something is left to do: open Settings › This agent and press Fix automatically.
italian.AfterWarning=La console è installata, ma resta qualcosa da sistemare: apri Impostazioni › Questo agente e premi Correggi automaticamente.
english.MsiInstalled=This PC already has the console installed by its organization (MSI package). Update it from the console, or remove it first from Settings › Apps.
italian.MsiInstalled=Su questo PC la console è già installata dall'organizzazione (pacchetto MSI). Aggiornala dalla console, oppure prima toglila da Impostazioni › App.
english.BusyUninstall=The console is running a maintenance. Wait for its end, then uninstall it again. Nothing was changed.
italian.BusyUninstall=La console sta eseguendo una manutenzione. Aspetta la fine, poi ripeti la disinstallazione. Non è stato modificato niente.
english.DeleteData=Delete the history, the settings and the backups of the console too?%n%nThe changes made to Windows stay as they are. Without this data they can no longer be undone from the console, even if you install it again.
italian.DeleteData=Vuoi eliminare anche la cronologia, le impostazioni e i backup della console?%n%nLe modifiche fatte a Windows restano come sono. Senza questi dati non si potranno più annullare dalla console, nemmeno reinstallandola.

[InstallDelete]
; Modules of an older version must not linger next to the new ones.
Type: filesandordirs; Name: "{app}\wmm"
Type: filesandordirs; Name: "{app}\wmm.new"
Type: filesandordirs; Name: "{app}\wmm.old"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "dati\*,__pycache__\*,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\dati"; Flags: uninsneveruninstall

[UninstallDelete]
; What the updates made from the console added after the setup.
Type: filesandordirs; Name: "{app}\wmm"
Type: filesandordirs; Name: "{app}\wmm.new"
Type: filesandordirs; Name: "{app}\wmm.old"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: files; Name: "{app}\python.path"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:Autostart}"; GroupDescription: "{cm:StartGroup}"; Flags: unchecked

[Icons]
Name: "{autoprograms}\Windows Maintenance Manager"; Filename: "{app}\start_wmm.bat"; Parameters: "--hidden"; WorkingDir: "{app}"; IconFilename: "{app}\wmm\wmm.ico"; Comment: "{cm:AppComment}"; Flags: runminimized
Name: "{autodesktop}\Windows Maintenance Manager"; Filename: "{app}\start_wmm.bat"; Parameters: "--hidden"; WorkingDir: "{app}"; IconFilename: "{app}\wmm\wmm.ico"; Comment: "{cm:AppComment}"; Flags: runminimized; Tasks: desktopicon

[Run]
; The setup already has the administrator rights: Windows does not ask for them a second time.
Filename: "{app}\start_wmm.bat"; Parameters: "--hidden"; Description: "{cm:OpenConsole}"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent runminimized runascurrentuser

[Code]
const
  PythonKey = 'SOFTWARE\Python\PythonCore';
  { The exit codes of "wmm.py --before-setup" (wmm/setup.py). }
  Busy = 3;
  StillOpen = 4;
  WasOpen = 10;

var
  Python: String;
  ConsoleWasOpen: Boolean;
  DownloadPage: TDownloadWizardPage;

{ A Python that starts and has what the console uses. The file alone proves nothing: its folder may be half empty. }
function GoodPython(const Exe: String): Boolean;
var
  Code: Integer;
begin
  Result := (Exe <> '') and FileExists(Exe) and
    Exec(Exe, '-I -c "import ctypes, sqlite3, ssl, sys; sys.exit(sys.version_info[:2] < (3, 9))"', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

function RegisteredPython(const Root: Integer; const Minor: Integer): String;
var
  Names: TArrayOfString;
  Name, Exe, Path: String;
  I: Integer;
begin
  Result := '';
  if not RegGetSubkeyNames(Root, PythonKey, Names) then
    Exit;
  Name := '3.' + IntToStr(Minor);
  for I := 0 to GetArrayLength(Names) - 1 do
    if (Names[I] = Name) or (Pos(Name + '-', Names[I]) = 1) then
    begin
      Path := PythonKey + '\' + Names[I] + '\InstallPath';
      if not RegQueryStringValue(Root, Path, 'ExecutablePath', Exe) then
        if RegQueryStringValue(Root, Path, '', Exe) then
          Exe := AddBackslash(Exe) + 'python.exe';
      if GoodPython(Exe) then
      begin
        Result := Exe;
        Exit;
      end;
    end;
end;

{ Only the ones installed for all users: the scheduled runs work as SYSTEM. The one in use first, then the newest. }
function FindPython(): String;
var
  Recorded: AnsiString;
  Minor: Integer;
begin
  Result := '';
  if LoadStringFromFile(ExpandConstant('{autopf}\WindowsMaintenanceManager\python.path'), Recorded) then
    Result := Trim(String(Recorded));
  if GoodPython(Result) then
    Exit;
  for Minor := 30 downto 9 do
  begin
    Result := RegisteredPython(HKLM64, Minor);
    if Result = '' then
      Result := RegisteredPython(HKLM32, Minor);
    if Result = '' then
      Result := ExpandConstant('{commonpf64}\Python3') + IntToStr(Minor) + '\python.exe';
    if GoodPython(Result) then
      Exit;
  end;
  Result := '';
end;

{ The output of Python goes to the log of the setup (Setup Log in the temporary folder, or /LOG=file). }
function RunPython(const Script, Params: String; var Code: Integer): Boolean;
begin
  Result := ExecAndLogOutput(Python, '-I "' + Script + '" ' + Params, '', SW_HIDE, ewWaitUntilTerminated, Code, nil);
  if not Result then
    Log('Python did not start: ' + SysErrorMessage(Code));
end;

function InstallPython(): String;
var
  Installer, Params, Quiet: String;
  Code, Attempt: Integer;
  Downloaded: Boolean;
begin
  Result := '';
  Downloaded := False;
  DownloadPage.Clear;
  DownloadPage.Add('{#PythonUrl}', 'python-setup.exe', '{#PythonSha256}');
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
      Downloaded := True;
    except
      Log('Python was not downloaded: ' + GetExceptionMessage);
      if DownloadPage.AbortedByUser then
        Exit;
    end;
  finally
    DownloadPage.Hide;
  end;
  if WizardSilent() then
    Quiet := '/quiet '
  else
    Quiet := '/passive ';  { the installer of Python shows its own progress }
  if Downloaded then
  begin
    Installer := ExpandConstant('{tmp}\python-setup.exe');
    { The second time it repairs: the same version may be registered in Windows with its files gone. }
    for Attempt := 1 to 2 do
    begin
      if Attempt = 1 then
        Params := Quiet + 'InstallAllUsers=1 PrependPath=0 Include_test=0 Include_launcher=0 Shortcuts=0 TargetDir="' + ExpandConstant('{commonpf64}\Python312') + '"'
      else
        Params := '/repair ' + Quiet;
      if Exec(Installer, Params, '', SW_SHOW, ewWaitUntilTerminated, Code) then
        Log('Installer of Python: exit code ' + IntToStr(Code))
      else
        Log('The installer of Python did not start: ' + SysErrorMessage(Code));
      Result := FindPython();
      if Result <> '' then
        Exit;
    end;
  end;
  if Exec('winget', 'install --id Python.Python.3.12 --exact --scope machine --silent --accept-package-agreements --accept-source-agreements', '',
      SW_HIDE, ewWaitUntilTerminated, Code) then
    Log('winget: exit code ' + IntToStr(Code));
  Result := FindPython();
end;

function InitializeSetup(): Boolean;
begin
  Result := not RegValueExists(HKLM64, 'SOFTWARE\Windows Maintenance Manager', 'Installed');
  if not Result then
    SuppressibleMsgBox(CustomMessage('MsiInstalled'), mbCriticalError, MB_OK, IDOK);
end;

procedure InitializeWizard();
begin
  DownloadPage := CreateDownloadPage(SetupMessage(msgWizardPreparing), SetupMessage(msgPreparingDesc), nil);
end;

{ An update keeps the language in use (wmm/setup.py), whatever the language of this setup is. }
function LanguageInUse(): Boolean;
var
  Settings: AnsiString;
begin
  Result := LoadStringFromFile(ExpandConstant('{app}\dati\app_settings.json'), Settings) and
    ((Pos('"console_lang": "it"', String(Settings)) > 0) or (Pos('"console_lang": "en"', String(Settings)) > 0));
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if Python = '' then
    Python := FindPython();
  Result := CustomMessage('Needed') + NewLine + Space + FmtMessage(CustomMessage('WindowsOk'), [GetWindowsVersionString()]) + NewLine + Space;
  if Python <> '' then
    Result := Result + FmtMessage(CustomMessage('PythonOk'), [Python])
  else
    Result := Result + CustomMessage('PythonMissing');
  if not LanguageInUse() then
    Result := Result + NewLine + NewLine + CustomMessage('LanguageOk');
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

{ Everything that can go wrong goes wrong here, with the old version still whole: Python, a run in progress, a new
  version that does not start. An answer other than '' stops the setup and is shown to the person. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if Python = '' then
    Python := FindPython();
  if Python = '' then
    Python := InstallPython();
  if Python = '' then
  begin
    Result := CustomMessage('PythonFailed');
    Exit;
  end;
  Log('Python: ' + Python);
  ExtractTemporaryFiles('{app}\*');
  if not RunPython(ExpandConstant('{tmp}') + '\{app}\wmm.py', '--before-setup --target "' + ExpandConstant('{app}') + '"', Code) then
    Code := -1;
  ConsoleWasOpen := Code = WasOpen;
  if Code = Busy then
    Result := CustomMessage('Busy')
  else if Code = StillOpen then
    Result := CustomMessage('StillOpen')
  else if (Code <> 0) and (Code <> WasOpen) then
    Result := FmtMessage(CustomMessage('NotWorking'), [IntToStr(Code)]);
end;

{ Chosen in the first dialog, or with /LANG. A silent setup that says nothing leaves the question to the first start. }
function LanguageOption(): String;
begin
  Result := '';
  if WizardSilent() and (ExpandConstant('{param:LANG|}') = '') then
    Exit;
  if ActiveLanguage() = 'italian' then
    Result := ' --lang it'
  else
    Result := ' --lang en';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Options: String;
  Code: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  WizardForm.StatusLabel.Caption := CustomMessage('Finishing');
  Options := '--after-setup' + LanguageOption();
  if WizardIsTaskSelected('autostart') then
    Options := Options + ' --autostart';
  if not RunPython(ExpandConstant('{app}\wmm.py'), Options, Code) or (Code <> 0) then
    SuppressibleMsgBox(CustomMessage('AfterWarning'), mbInformation, MB_OK, IDOK);
  { An unattended update puts back the console it closed; otherwise the last page asks. }
  if WizardSilent() and ConsoleWasOpen then
    Exec(ExpandConstant('{app}\start_wmm.bat'), '--hidden --no-browser', ExpandConstant('{app}'), SW_HIDE, ewNoWait, Code);
end;

{ A maintenance cut halfway may leave Windows with work half done: here nothing has been touched yet. }
function InitializeUninstall(): Boolean;
var
  Code: Integer;
begin
  Result := True;
  Python := FindPython();
  if Python = '' then
    Exit;
  if Exec(Python, '-I "' + ExpandConstant('{app}\wmm.py') + '" --before-uninstall --busy', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = Busy) then
  begin
    SuppressibleMsgBox(CustomMessage('BusyUninstall'), mbCriticalError, MB_OK, IDOK);
    Result := False;
  end;
end;

function HasOption(const Name: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Name) = 0 then
      Result := True;
end;

{ The console has already asked; a silent uninstallation keeps the data unless /DELETEDATA says otherwise. }
function DataToo(): Boolean;
begin
  if HasOption('/DELETEDATA') or HasOption('/KEEPDATA') then
    Result := HasOption('/DELETEDATA') and not HasOption('/KEEPDATA')
  else
    Result := SuppressibleMsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  Data: String;
begin
  Data := ExpandConstant('{app}\dati');
  if CurUninstallStep = usUninstall then
  begin
    if Python = '' then
      Log('Python is gone: the scheduled tasks of the console, if any, are left in Task Scheduler.')
    else if Exec(Python, '-I "' + ExpandConstant('{app}\wmm.py') + '" --before-uninstall', '', SW_HIDE, ewWaitUntilTerminated, Code) then
      Log('Consoles, tasks and rules removed: exit code ' + IntToStr(Code));
  end;
  if (CurUninstallStep = usPostUninstall) and DirExists(Data) then
    if DataToo() then
    begin
      DelTree(Data, True, True, True);
      RemoveDir(ExpandConstant('{app}'));
    end;
end;
