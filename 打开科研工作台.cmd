@echo off
setlocal
where python >nul 2>nul
if errorlevel 1 (
  py -3 -B -X utf8 "%~dp0tools\update.py" launch
) else (
  python -B -X utf8 "%~dp0tools\update.py" launch
)
if errorlevel 1 pause
