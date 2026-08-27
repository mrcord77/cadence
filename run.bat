@echo off
cd /d "%~dp0"
if "%CADENCE_HOST%"=="" set CADENCE_HOST=127.0.0.1
if "%CADENCE_PORT%"=="" set CADENCE_PORT=8877
echo.
echo   Cadence - craft, clone, create
echo   Starting on http://%CADENCE_HOST%:%CADENCE_PORT%
echo.
if not exist "cloned-voices" mkdir cloned-voices
if not exist "uploads" mkdir uploads
if not exist "generated" mkdir generated
if not exist "previews" mkdir previews
if not exist "projects" mkdir projects
py -m uvicorn app:app --reload --port %CADENCE_PORT% --host %CADENCE_HOST%
