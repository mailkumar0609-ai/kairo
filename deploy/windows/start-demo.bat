@echo off
setlocal
title KAIRO demo
REM ==== Kairo DEMO on this laptop: fresh demo ICU, works with no internet ====
REM Demo patients only - never real patient data. Your real Kairo data is not touched.
cd /d "%~dp0..\.."

REM 1) Find Python
set PY=
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
if not defined PY if exist "..\open-icu-sentinel\.venv\Scripts\python.exe" set PY=..\open-icu-sentinel\.venv\Scripts\python.exe
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo  [X] Python not found. Install Python 3.12 from python.org and tick "Add Python to PATH".
  pause & exit /b 1
)

REM 2) Make sure the libraries are installed (only needs internet the first time)
"%PY%" -c "import fastapi, uvicorn, pandas, numpy" 2>nul
if errorlevel 1 (
  echo  Installing Kairo libraries, one moment...
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 ( echo  [X] Could not install libraries. Connect to the internet once and run this again. & pause & exit /b 1 )
)

REM 3) Is port 8001 already in use (an earlier demo still open)?
netstat -ano | findstr /r /c:":8001 .*LISTENING" >nul
if not errorlevel 1 (
  echo  Kairo demo is already running. Opening it...
  start "" http://localhost:8001
  timeout /t 3 >nul & exit /b 0
)

REM 4) Fresh demo ICU
if not exist kairo-data mkdir kairo-data
if exist kairo-data\demo.db del /q kairo-data\demo.db
set KAIRO_DEMO=1
set KAIRO_DB=%cd%\kairo-data\demo.db

echo.
echo  ==========================================================
echo   KAIRO DEMO
echo   On this laptop:   http://localhost:8001
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo   On phones (same Wi-Fi/hotspot):  http://%%b:8001
echo   If Windows Firewall asks, click "Allow access".
echo   Keep this window open. Close it to stop the demo.
echo  ==========================================================
echo.
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8001"
"%PY%" -m uvicorn app.server.main:app --host 0.0.0.0 --port 8001
echo.
echo  Kairo stopped. If you saw an error above, send a screenshot of this window.
pause
