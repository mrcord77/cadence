@echo off
cd /d "%~dp0"
echo.
echo   Cadence - craft, clone, create
echo   Starting on http://127.0.0.1:8877
echo.
if not exist "cloned-voices" mkdir cloned-voices
if not exist "uploads" mkdir uploads
if not exist "generated" mkdir generated
if not exist "previews" mkdir previews
if not exist "projects" mkdir projects
py -m uvicorn app:app --reload --port 8877 --host 127.0.0.1
