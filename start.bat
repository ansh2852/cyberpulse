@echo off
rem ---------------------------------------------------------------
rem  CyberPulse: get the latest code, build it, and start it.
rem  Double-click this file, or type start.bat in a terminal.
rem
rem  What it does, step by step:
rem    1. git pull      downloads any changes pushed to GitHub
rem    2. npm install   gets the web app's packages (fast if nothing changed)
rem    3. npm run build turns the React code into plain files in frontend\dist
rem    4. pip install   gets the Python packages into backend\.venv
rem    5. uvicorn       starts the server, which shows the app and collects news
rem ---------------------------------------------------------------
cd /d "%~dp0"

echo.
echo [1/5] Getting the latest version from GitHub...
git pull --ff-only
if errorlevel 1 echo Could not update, so starting the version already on this computer.

echo.
echo [2/5] Installing the web app's packages...
cd frontend
call npm install --no-audit --no-fund
if errorlevel 1 goto failed

echo.
echo [3/5] Building the web app...
call npm run build
if errorlevel 1 goto failed

echo.
echo [4/5] Installing the Python packages...
cd ..\backend
if not exist .venv\Scripts\python.exe py -m venv .venv
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

echo.
echo [5/5] Starting CyberPulse. Open http://localhost:8000 in your browser.
echo       Leave this window open while you use it. Press Ctrl+C to stop.
echo.
.venv\Scripts\python -m uvicorn app.main:app
goto end

:failed
echo.
echo Something went wrong in the step above. The error message is just above this line.
pause

:end
