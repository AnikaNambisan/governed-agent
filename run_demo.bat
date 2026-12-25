@echo off
rem Windows: double-click this file, or type run_demo.bat in a terminal.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% scripts\run_demo.py %*
pause
