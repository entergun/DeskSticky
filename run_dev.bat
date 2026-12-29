@echo off
setlocal
rem Dev mode: app restarts itself whenever source files change.
rem Use with local Claude Code / Codex editing this folder.
set DESKSTICKY_DEV=1
call "%~dp0run.bat"
endlocal
