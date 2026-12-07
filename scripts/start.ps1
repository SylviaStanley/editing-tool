# Starts Clip & Ship on http://127.0.0.1:8765 and opens your browser.
$Root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Root\backend\.venv\Scripts\python.exe")) { Write-Host "Run scripts\install.ps1 first."; exit 1 }
Set-Location "$Root\backend"
& .\.venv\Scripts\python.exe -m clipship @args
