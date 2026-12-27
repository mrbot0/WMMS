@echo off
rem Windows Maintenance Manager launcher.
rem Finds the Python of the console, or installs it when it is missing (wmm\prepare.ps1), then installs or updates the
rem protected copy in Program Files and starts the console. With --hidden there is no window: the page opens in the browser.
setlocal
cd /d "%~dp0"
title Windows Maintenance Manager

set "WMM_HIDDEN="
for %%a in (%*) do if /i "%%~a"=="--hidden" set "WMM_HIDDEN=1"

set "WMM_PY="
if exist python.path set /p WMM_PY=<python.path
if defined WMM_PY call :works
if defined WMM_PY goto start

rem No Python recorded, or it no longer works: look for one, else install it. The window shows what happens.
set "WMM_OUT=%TEMP%\wmm-python-%RANDOM%%RANDOM%.txt"
if defined WMM_HIDDEN (
  start "Windows Maintenance Manager" /wait powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0wmm\prepare.ps1" -Out "%WMM_OUT%" -Pause
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0wmm\prepare.ps1" -Out "%WMM_OUT%"
)
if exist "%WMM_OUT%" set /p WMM_PY=<"%WMM_OUT%"
if exist "%WMM_OUT%" del "%WMM_OUT%"
if defined WMM_PY goto start
if not defined WMM_HIDDEN pause
exit /b 1

:start
if defined WMM_HIDDEN goto hidden
"%WMM_PY%" -I "%~dp0wmm.py" --auto-install %*
if errorlevel 1 pause
exit /b

:hidden
set "WMM_PYW=%WMM_PY:python.exe=pythonw.exe%"
if not exist "%WMM_PYW%" set "WMM_PYW=%WMM_PY%"
start "" "%WMM_PYW%" -I "%~dp0wmm.py" --auto-install %*
exit /b 0

:works
if not exist "%WMM_PY%" set "WMM_PY=" & goto :eof
"%WMM_PY%" -I -c "import ctypes, sqlite3, ssl, sys; sys.exit(sys.version_info[:2] < (3, 9))" >nul 2>&1
if not %errorlevel% equ 0 set "WMM_PY="
goto :eof
