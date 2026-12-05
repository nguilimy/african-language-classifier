# Share the web app on the internet from this PC with a free Cloudflare quick tunnel.
#
#   .\start_public.ps1          -> prints a public link https://<random>.trycloudflare.com that opens on any PC or phone
#   .\start_public.ps1 -Vercel  -> also publishes the pages on Vercel (fixed address https://<project>.vercel.app)
#                                  with the /api calls forwarded here; needs  npx vercel login  once
#   Ctrl+C                      -> closes the link and stops the app
#
# The link works only while this window is open and the PC is awake; it changes every time you start it.
# Training is switched off for visitors (ALLOW_TRAINING=0). Nothing else on this PC is reachable - only the website.
# Needs cloudflared once:  winget install Cloudflare.cloudflared
param([switch]$Vercel)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) { throw "cloudflared is not installed: run  winget install Cloudflare.cloudflared" }

# Stop an older copy of the app on port 8000 (from start_app.ps1 or a previous run).
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
    Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }

Write-Host "Starting the app (training switched off for visitors)..." -ForegroundColor Cyan
$env:ALLOW_TRAINING = "0"
$app = Start-Process $py -ArgumentList "-m", "uvicorn", "webapp.server:app", "--host", "127.0.0.1", "--port", "8000" `
    -PassThru -NoNewWindow
try {
    for ($i = 0; $i -lt 90; $i++) {
        try { Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; break }
        catch { Start-Sleep 1 }
    }
    Write-Host "Opening the public link (look for https://...trycloudflare.com below)..." -ForegroundColor Cyan
    # cloudflared writes its log to stderr; Windows PowerShell would treat that as an error under "Stop".
    $ErrorActionPreference = "Continue"
    & $cf tunnel --no-autoupdate --url "http://127.0.0.1:8000" 2>&1 | ForEach-Object {
        $line = "$_"
        if ($line -match "https://[a-z0-9-]+\.trycloudflare\.com") {
            Write-Host ""
            Write-Host "  PUBLIC LINK:  $($Matches[0])" -ForegroundColor Green
            Write-Host "  (keep this window open; Ctrl+C to stop)" -ForegroundColor Green
            Write-Host ""
            if ($Vercel -and -not $published) {
                $published = $true
                Write-Host "Publishing the pages on Vercel..." -ForegroundColor Cyan
                Start-Process powershell.exe -NoNewWindow -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", "`"$(Join-Path $PSScriptRoot 'scripts\deploy_vercel.ps1')`"", "-Backend", $Matches[0]   # quoted: the folder name has spaces
            }
        }
    }
}
finally {
    Write-Host "Stopping the app..." -ForegroundColor Cyan
    Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue
}
