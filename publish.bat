@echo off
rem Windows: double-click this file, or type publish.bat in a terminal.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% scripts\publish.py %*
pause
