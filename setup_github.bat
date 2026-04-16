@echo off
REM ============================================================
REM  GEX Dashboard — One-Shot GitHub Setup Script (Windows)
REM  Run this from inside your gex-dashboard project folder
REM ============================================================

SET TOKEN=YOUR_GITHUB_PERSONAL_ACCESS_TOKEN
SET REPO_NAME=gex-dashboard

REM -- Step 1: Get your GitHub username via API
echo Fetching GitHub username...
FOR /F "tokens=*" %%i IN ('curl -s -H "Authorization: token %TOKEN%" https://api.github.com/user ^| python -c "import sys,json; print(json.load(sys.stdin)[\"login\"])"') DO SET USERNAME=%%i

IF "%USERNAME%"=="" (
    echo ERROR: Could not fetch username. Check your token.
    pause
    exit /b 1
)
echo GitHub user: %USERNAME%

REM -- Step 2: Create the repo
echo Creating repo %REPO_NAME%...
curl -s -X POST ^
  -H "Authorization: token %TOKEN%" ^
  -H "Content-Type: application/json" ^
  -d "{\"name\":\"%REPO_NAME%\",\"description\":\"Real-time Gamma Exposure dashboard — dealer positioning, key levels, and market regime analysis\",\"private\":false,\"auto_init\":false}" ^
  https://api.github.com/user/repos > NUL

echo Repo created (or already exists).

REM -- Step 3: Init git and push
echo Initializing git...
git init
git add .
git commit -m "Initial commit: GEX Insights Dashboard v1.0

- data_fetcher.py: Yahoo Finance options chain integration
- gex_engine.py: Black-Scholes gamma calculation engine
- levels.py: Gamma Flip, Call Wall, Put Wall, Max Pain detection
- visualizer.py: Interactive Plotly charts
- app.py: Streamlit dashboard entry point"

git branch -M main
git remote remove origin 2>NUL
git remote add origin https://%TOKEN%@github.com/%USERNAME%/%REPO_NAME%.git
git push -u origin main

echo.
echo ============================================================
echo  Done! Your repo is live at:
echo  https://github.com/%USERNAME%/%REPO_NAME%
echo ============================================================
pause
