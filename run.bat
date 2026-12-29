@echo off
setlocal
rem DeskSticky launcher. ASCII + CRLF only: cmd.exe misparses
rem non-ASCII or LF-only batch files. No parenthesized blocks.
echo [DeskSticky] launcher
cd /d "%~dp0"
echo [DeskSticky] folder: %CD%

if exist "main.pyw" goto :have_main
echo [ERROR] main.pyw not found in this folder.
echo Extract the whole zip first, then run run.bat in the extracted folder.
echo Expected side by side: run.bat, main.pyw, src, requirements.txt
pause
exit /b 1

:have_main
if exist ".venv\Scripts\python.exe" goto :have_venv
echo [DeskSticky] first run: creating virtual environment...
where py >nul 2>nul
if errorlevel 1 goto :venv_with_python
py -3 -m venv .venv
goto :venv_created
:venv_with_python
python -m venv .venv
:venv_created
if exist ".venv\Scripts\python.exe" goto :have_venv
echo [ERROR] Failed to create .venv. Is Python 3.11+ installed?
echo Check with:  py -V
pause
exit /b 1

:have_venv
".venv\Scripts\python.exe" -c "import PySide6" >nul 2>nul
if not errorlevel 1 goto :have_deps
echo [DeskSticky] installing dependencies, only needed once...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not errorlevel 1 goto :have_deps
echo [ERROR] Dependency install failed. Check network, then run again.
pause
exit /b 1

:have_deps
echo [DeskSticky] starting app...
start "" ".venv\Scripts\pythonw.exe" "main.pyw"
endlocal
