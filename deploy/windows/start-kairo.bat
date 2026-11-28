@echo off
REM Starts Kairo for the whole ICU network. Keep this window open while Kairo is in use.
cd /d "%~dp0..\.."
if "%KAIRO_DB%"=="" set KAIRO_DB=%cd%\kairo-data\kairo.db
set KAIRO_DEMO=
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
echo.
echo  KAIRO is starting...
echo  On this computer open:   http://localhost:8000
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo  On ward tablets/phones:  http://%%b:8000  (same hospital network)
echo  To stop Kairo, close this window.
echo.
start "" http://localhost:8000
"%PY%" -m uvicorn app.server.main:app --host 0.0.0.0 --port 8000
pause
