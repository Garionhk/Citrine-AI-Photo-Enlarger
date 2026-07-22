@echo off
REM Citrine Photo launcher.
REM (Keep this file pure ASCII: cmd.exe mis-parses non-ASCII REM lines.)
REM Runs the app from this folder regardless of where the .bat is invoked from.

setlocal
cd /d "%~dp0"

REM UTF-8 so Traditional Chinese strings print correctly in the console.
set "PYTHONUTF8=1"
chcp 65001 >nul

REM Prefer a local virtual env if one exists, else fall back to the launcher.
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=py -3"
    where py >nul 2>nul || set "PY=python"
)

echo Starting Citrine Photo...
%PY% run.py %*
set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (
    echo.
    echo Citrine Photo exited with error code %RC%.
    pause
)

endlocal & exit /b %RC%
