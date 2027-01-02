@echo off
setlocal
where python >nul 2>nul
if errorlevel 1 (
  py -3 -I -B -X utf8 "%~dp0tools\update.py" desktop %*
) else (
  python -I -B -X utf8 "%~dp0tools\update.py" desktop %*
)
if errorlevel 1 pause
