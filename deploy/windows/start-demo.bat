@echo off
REM Kairo DEMO on this computer: fresh demo ICU + one-click "Enter as Nurse / Doctor".
REM Demo patients only - never real patient data. Your real Kairo data is not touched.
cd /d "%~dp0..\.."
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
if exist "..\open-icu-sentinel\.venv\Scripts\python.exe" set PY=..\open-icu-sentinel\.venv\Scripts\python.exe
if not exist kairo-data mkdir kairo-data
if exist kairo-data\demo.db del /q kairo-data\demo.db
set KAIRO_DEMO=1
set KAIRO_DB=%cd%\kairo-data\demo.db
echo.
echo  KAIRO DEMO starting at http://localhost:8001  (close this window to stop)
echo.
start "" http://localhost:8001
"%PY%" -m uvicorn app.server.main:app --port 8001
pause
