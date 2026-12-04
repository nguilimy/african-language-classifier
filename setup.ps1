# One-time setup on Windows: creates .venv and installs the exact tested package versions.
#   powershell -ExecutionPolicy Bypass -File setup.ps1          (pinned versions, recommended)
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Latest  (newest compatible versions)
param([switch]$Latest)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) { $python = "py"; $pyArgs = @("-3") } else { $python = "python"; $pyArgs = @() }

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment in .venv ..." -ForegroundColor Cyan
    & $python @pyArgs -m venv .venv
}
$venvPy = ".venv\Scripts\python.exe"
& $venvPy -m pip install --upgrade pip
$req = if ($Latest) { "requirements.txt" } else { "requirements-lock.txt" }
Write-Host "Installing packages from $req (first time: a few minutes) ..." -ForegroundColor Cyan
& $venvPy -m pip install -r $req

Write-Host "Running tests ..." -ForegroundColor Cyan
& $venvPy -m pytest -q tests/test_data.py
Write-Host ""
Write-Host "Done. Start the app with:  .\start_app.ps1   (or double-click start_app.bat)" -ForegroundColor Green
