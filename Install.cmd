@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "runner=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%ProgramFiles%\PowerShell\7\pwsh.exe" set "runner=%ProgramFiles%\PowerShell\7\pwsh.exe"
if not exist "%~dp0SkillHub\SkillHub.exe" goto bootstrap
rem Prefer an installed user Python when WebView2 is present, even under Restricted.
set "view="
for %%K in ("HKCU\Software" "HKLM\SOFTWARE\WOW6432Node" "HKLM\SOFTWARE") do (
  "%SystemRoot%\System32\reg.exe" query "%%~K\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" /v pv >nul 2>nul && set "view=1"
)
if not defined view goto bootstrap
if defined SKILLHUB_PYTHON goto bootstrap
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do (
  if exist "%%~D\python.exe" (
    "%%~D\python.exe" -I -B -c "import sys,sqlite3;sys.exit(0 if sys.version_info[:2] >= (3,12) and sys.maxsize > 2**32 else 1)" >nul 2>nul
    if not errorlevel 1 (
      "%%~D\python.exe" -I -B -X utf8 "%~dp0install.py" install
      if errorlevel 1 goto stopped
      goto complete
    )
  )
)
:bootstrap
"%runner%" -NoProfile -File "%~dp0install.ps1" -InstallDependencies
if not errorlevel 1 goto complete
:stopped
echo.
echo Setup stopped. If scripts are restricted and Python and WebView2
echo are installed, ask local Codex to use the Python installer.
echo See README.md for details. System policy has not been changed.
pause
popd
exit /b 1
:complete
popd
exit /b 0
