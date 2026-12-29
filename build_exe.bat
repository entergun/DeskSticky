@echo off
setlocal
rem Build single-file exe: dist\DeskSticky.exe
rem ASCII + CRLF only, no parenthesized blocks (cmd.exe parsing).
echo [DeskSticky] build exe
cd /d "%~dp0"
echo [DeskSticky] folder: %CD%

if exist "main.pyw" goto :have_main
echo [ERROR] main.pyw not found. Extract the whole zip first.
pause
exit /b 1

:have_main
if exist ".venv\Scripts\python.exe" goto :have_venv
where py >nul 2>nul
if errorlevel 1 goto :venv_with_python
py -3 -m venv .venv
goto :venv_created
:venv_with_python
python -m venv .venv
:venv_created
if exist ".venv\Scripts\python.exe" goto :have_venv
echo [ERROR] Failed to create .venv. Is Python 3.11+ installed?
pause
exit /b 1

:have_venv
".venv\Scripts\python.exe" -c "import PySide6, PyInstaller" >nul 2>nul
if not errorlevel 1 goto :have_deps
echo [DeskSticky] installing build dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if not errorlevel 1 goto :have_deps
echo [ERROR] Dependency install failed. Check network, then run again.
pause
exit /b 1

:have_deps
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name DeskSticky --paths src main.pyw
if not errorlevel 1 goto :built
echo [ERROR] Build failed, see messages above.
pause
exit /b 1

:built
echo.
echo Done: dist\DeskSticky.exe
echo First run may trigger SmartScreen (unsigned exe): More info - Run anyway.
pause
endlocal
