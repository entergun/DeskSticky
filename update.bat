@echo off
setlocal
rem One-click update: close running sticky, git pull, start the app.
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
echo [DeskSticky] pulling latest code...
git pull
if not errorlevel 1 goto :pulled
echo [ERROR] git pull failed. Check network / local changes.
pause
exit /b 1
:pulled
echo [DeskSticky] updated. Starting app...
call "%~dp0run.bat"
endlocal
