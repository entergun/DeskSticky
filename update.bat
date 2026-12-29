@echo off
setlocal
rem One-click update: git pull latest code, then start the app.
rem Quit the running sticky first (tray icon - right click - quit).
cd /d "%~dp0"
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
