# Clip & Ship installer for Windows (PowerShell).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Say($m) { Write-Host "`n> $m" -ForegroundColor Cyan }

Say "Checking Python (3.10 or newer)"
if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py -3" } else { $py = "python" }
$ver = & cmd /c "$py -c ""import sys; print(sys.version_info >= (3,10))"""
if ($ver -ne "True") { throw "Python 3.10+ not found. Install it from python.org (tick 'Add to PATH')." }

Say "Checking FFmpeg"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw "FFmpeg not found. Install it with: winget install Gyan.FFmpeg" }

Say "Creating the Python environment (backend\.venv)"
if (-not (Test-Path backend\.venv)) { & cmd /c "$py -m venv backend\.venv" }
& backend\.venv\Scripts\python.exe -m pip install --upgrade pip -q
& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt -q

if (Get-Command npm -ErrorAction SilentlyContinue) {
  Say "Building the interface"
  Push-Location frontend; npm install --no-fund --no-audit; npm run build; Pop-Location
} elseif (-not (Test-Path frontend\dist\index.html)) {
  throw "Node.js is needed once to build the interface: winget install OpenJS.NodeJS.LTS"
}

& backend\.venv\Scripts\python.exe scripts\check.py
Write-Host "`nInstalled. Start with: scripts\start.ps1" -ForegroundColor Green
