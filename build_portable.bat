@echo off
REM Citrine Photo - portable package builder.
REM (Keep this file pure ASCII: cmd.exe mis-parses non-ASCII REM lines.)
REM
REM Builds dist\CitrinePhoto\ (exe + embedded engines) and the distributable zip.
REM Regenerates the icon pack from icon.png and embeds icon.ico into the exe.
REM
REM   build_portable.bat                 -^> full build + zip  (default)
REM   build_portable.bat --no-zip        -^> folder only, skip the slow zip step
REM   build_portable.bat --only-zip      -^> zip an already-built folder
REM   build_portable.bat --skip-exe      -^> reuse the existing exe
REM   build_portable.bat --skip-engines  -^> reuse copied engines (fast rebuild)
REM   build_portable.bat --no-prune      -^> keep torch dev files
REM
REM Takes ~10-30 min and needs ~25 GB free (11 GB folder + ~11 GB zip).

setlocal
cd /d "%~dp0"

set "PYTHONUTF8=1"
chcp 65001 >nul

REM Prefer a local virtual env if one exists, else fall back to the launcher.
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=py -3"
    where py >nul 2>nul || set "PY=python"
)

REM No arguments -> full build including the zip.
set "ARGS=%*"
if "%ARGS%"=="" set "ARGS=--zip"

REM `--no-zip` is a convenience alias for "build the folder, don't zip it".
if /I "%ARGS%"=="--no-zip" set "ARGS="

echo Building portable Citrine Photo  (args: %ARGS%)
echo.
%PY% build_portable.py %ARGS%
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
    echo Build finished. Output: "%~dp0dist\CitrinePhoto"
    echo Remember: extract/run from a WRITABLE folder ^(not C:\Program Files^).
) else (
    echo Build FAILED with exit code %RC%.
)
pause

endlocal & exit /b %RC%
