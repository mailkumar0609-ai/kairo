# Kairo - one-time install on a hospital Windows computer.
# Run from the kairo folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
# Needs Python 3.10+ (python.org, "Add Python to PATH" ticked). Internet is needed
# only during this install; Kairo then runs fully offline.

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
Write-Host "`n=== Installing Kairo in $Root ===`n" -ForegroundColor Cyan

# 1. Python
try { $v = (python --version) 2>&1 } catch { $v = "" }
if ($v -notmatch "Python 3\.(1[0-9])") {
    Write-Host "Python 3.10+ not found. Install it from https://www.python.org (tick 'Add Python to PATH'), then run this again." -ForegroundColor Red
    exit 1
}
Write-Host "[1/5] Found $v"

# 2. Private Python environment for Kairo
if (-not (Test-Path ".venv")) { python -m venv .venv }
$Py = Join-Path $Root ".venv\Scripts\python.exe"
Write-Host "[2/5] Python environment ready"

# 3. Libraries
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install -r requirements.txt --quiet
Write-Host "[3/5] Libraries installed"

# 4. Data folder (database, secret key) - kept outside the code folder's git history
$Data = Join-Path $Root "kairo-data"
New-Item -ItemType Directory -Force -Path $Data | Out-Null
[Environment]::SetEnvironmentVariable("KAIRO_DB", (Join-Path $Data "kairo.db"), "User")
$env:KAIRO_DB = Join-Path $Data "kairo.db"
Write-Host "[4/5] Data folder: $Data"

# 5. First admin account
Write-Host "[5/5] Create the first administrator account"
$admin = Read-Host "Admin username (e.g. icu.admin)"
& $Py scripts\create_user.py $admin --role admin --name "ICU Administrator"

# Desktop shortcut to start Kairo
$Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:USERPROFILE\Desktop\Kairo.lnk")
$Shortcut.TargetPath = Join-Path $Root "deploy\windows\start-kairo.bat"
$Shortcut.WorkingDirectory = $Root
$Shortcut.Save()

Write-Host "`nDone. Double-click 'Kairo' on the desktop to start it." -ForegroundColor Green
Write-Host "Add nurses and doctors with:  .venv\Scripts\python.exe scripts\create_user.py NAME --role nurse"
