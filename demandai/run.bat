@echo off
setlocal
cd /d "%~dp0"
REM DemandAI launcher for Windows. Creates .venv, installs packages, starts the server.
echo ============================================================
echo  DemandAI version 6.0 (4 real sales datasets from Kaggle)
echo  Folder: %~dp0
echo ============================================================

if exist ".venv\Scripts\python.exe" goto run

echo [1/3] Creating virtual environment .venv ...
if exist ".venv" rmdir /s /q ".venv"
py -3.12 -m venv .venv 2>nul
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Python not found. Install Python 3.12 from https://www.python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)

echo [2/3] Installing packages, this takes 5-10 minutes the first time ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail

:run
echo [3/3] Starting server. Open http://localhost:8000 in your browser.
echo First start takes 1-3 minutes: loading data and training models. Stop: Ctrl+C
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
exit /b 0

:fail
echo ERROR: package installation failed. See messages above.
pause
exit /b 1
