# Start the web app (JavaScript interface + Python server) with the project's virtual environment.
#   .\start_app.ps1            the browser opens at http://localhost:8000 once the server is ready
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "No .venv yet - running setup first ..." -ForegroundColor Yellow
    & powershell -ExecutionPolicy Bypass -File "$PSScriptRoot\setup.ps1"
}
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

# If an earlier copy of this app is still running, stop it first; otherwise port 8000 is taken
# ("address already in use") and the browser would keep talking to the old version.
Get-CimInstance Win32_Process -Filter "name='python.exe'" |
    Where-Object { $_.CommandLine -like "*uvicorn*webapp.server*--port 8000*" } |
    ForEach-Object { Write-Host "Stopping the previous copy of the app (process $($_.ProcessId)) ..." -ForegroundColor Yellow
                     Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# (with auto-reload, the process holding the port is a child whose command line doesn't name the app)
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue } |
    Where-Object { $_.ProcessName -eq "python" } |
    ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 800
Write-Host "Starting the app (loading the models takes 10-30 seconds) ..." -ForegroundColor Green
Write-Host "It opens at http://localhost:8000 when ready. Keep this window open; press Ctrl+C to stop." -ForegroundColor Green

# Open the browser only once the server answers, so the page never shows "connection refused".
Start-Job {
    for ($i = 0; $i -lt 120; $i++) {
        try { Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; break }
        catch { Start-Sleep 1 }
    }
    Start-Process "http://localhost:8000"
} | Out-Null

# --reload: when the code in webapp/ or src/ changes, the server restarts by itself with the new code.
& ".venv\Scripts\python.exe" -m uvicorn webapp.server:app --host 127.0.0.1 --port 8000 --reload --reload-dir webapp --reload-dir src
