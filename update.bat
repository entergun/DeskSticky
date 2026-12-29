@echo off
setlocal
rem One-click update: close running sticky, sync to origin/main, start.
rem Local code edits in this folder are overwritten; data lives in %APPDATA%.
cd /d "%~dp0"
echo [DeskSticky] closing running sticky if any...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*DeskSticky*main.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
taskkill /IM DeskSticky.exe /F >nul 2>nul
if exist ".git" goto :have_git
echo [DeskSticky] This folder is not a git repo yet, cannot auto-update.
echo Clone the GitHub repo instead, or extract the new zip over this folder.
pause
exit /b 1
:have_git
echo [DeskSticky] syncing latest code...
git fetch origin
if errorlevel 1 goto :fetch_failed
git reset --hard origin/main
if not errorlevel 1 goto :pulled
:fetch_failed
echo [ERROR] update failed. Check network.
pause
exit /b 1
:pulled
echo [DeskSticky] updated. Starting app...
call "%~dp0run.bat"
endlocal
