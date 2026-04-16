@echo off
setlocal EnableDelayedExpansion

REM ═══════════════════════════════════════════════════════════════
REM  GEX Insights Dashboard — Start Script
REM  - Pulls latest code from GitHub
REM  - Installs / updates dependencies
REM  - Launches Streamlit with logs written to file (not console)
REM ═══════════════════════════════════════════════════════════════

SET SCRIPT_DIR=%~dp0
SET LOG_DIR=%SCRIPT_DIR%logs
SET LOG_FILE=%LOG_DIR%\gex_%DATE:~-4,4%%DATE:~-10,2%%DATE:~-7,2%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%.log
SET LOG_FILE=%LOG_FILE: =0%

REM ── Create logs folder if it doesn't exist ──────────────────────
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║         GEX Insights Dashboard           ║
echo  ╚══════════════════════════════════════════╝
echo.

REM ── Step 1: Pull latest from GitHub ────────────────────────────
echo  [1/3] Pulling latest code from GitHub...
cd /d "%SCRIPT_DIR%"
git pull origin main >> "%LOG_FILE%" 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo       WARNING: git pull failed. Running with local version.
    echo       Check %LOG_FILE% for details.
) else (
    echo       Done.
)

REM ── Step 2: Install / update requirements ───────────────────────
echo  [2/3] Checking dependencies...
python -m pip install -r requirements.txt --quiet >> "%LOG_FILE%" 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo       WARNING: pip install encountered issues.
    echo       Check %LOG_FILE% for details.
) else (
    echo       Done.
)

REM ── Step 3: Launch Streamlit ────────────────────────────────────
echo  [3/3] Starting GEX Insights Dashboard...
echo.
echo  App URL  : http://localhost:8501
echo  Log file : %LOG_FILE%
echo.
echo  Press Ctrl+C to stop the server.
echo  ─────────────────────────────────────────────────────────────

REM Redirect all streamlit output (stdout + stderr) to log file
REM The app will still open in your browser automatically.
python -m streamlit run app.py >> "%LOG_FILE%" 2>&1

echo.
echo  Dashboard stopped. Log saved to:
echo  %LOG_FILE%
pause
