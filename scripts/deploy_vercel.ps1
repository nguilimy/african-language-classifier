# Publish the web interface on Vercel, with its /api calls forwarded to the models running on this PC.
#
#   npx vercel login                                         # once (opens the browser)
#   .\start_public.ps1 -Vercel                               # usual way: starts the app + tunnel, then runs this script
#   .\scripts\deploy_vercel.ps1 -Backend https://<x>.trycloudflare.com   # by hand, with a backend URL you already have
#
# Why the split: Vercel's free functions are limited to about 250 MB, while the classifier needs PyTorch and about
# 5 GB of models. Vercel therefore serves the pages (a fixed address: https://<project>.vercel.app) and forwards
# /api/* to the backend. The backend address changes on every tunnel start, so the site is redeployed each time
# (about 20 seconds). The build goes to dist/vercel, which is not committed: no stale backend URL ends up in git.
param(
    [Parameter(Mandatory = $true)][string]$Backend,
    [string]$Project = "african-language-classifier"
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$out = Join-Path $root "dist\vercel"
$Backend = $Backend.TrimEnd("/")

# 1. The site: index.html at the top, everything else under /static, exactly as the Python server serves it.
if (Test-Path (Join-Path $out "static")) { Remove-Item (Join-Path $out "static") -Recurse -Force }
New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item (Join-Path $root "webapp\static") (Join-Path $out "static") -Recurse
Copy-Item (Join-Path $root "webapp\static\index.html") (Join-Path $out "index.html") -Force

# 2. Routing: API calls go to the backend; the rest is served by Vercel. Pages are revalidated on each visit,
#    so a redeploy is picked up at once.
$config = [ordered]@{
    rewrites = @(
        @{ source = "/api/:path*"; destination = "$Backend/api/:path*" },
        @{ source = "/docs"; destination = "$Backend/docs" },
        @{ source = "/openapi.json"; destination = "$Backend/openapi.json" }
    )
    headers  = @(@{ source = "/(.*)"; headers = @(@{ key = "Cache-Control"; value = "public, max-age=0, must-revalidate" }) })
}
$json = $config | ConvertTo-Json -Depth 6
[IO.File]::WriteAllText((Join-Path $out "vercel.json"), $json, (New-Object Text.UTF8Encoding $false))

# 3. Deploy (the first run creates the Vercel project and links the folder to it).
Push-Location $out
try {
    $ErrorActionPreference = "Continue"           # npx and vercel write progress to stderr
    if (-not (Test-Path ".vercel\project.json")) {
        npx --yes vercel@latest project add $Project 2>&1 | Out-Null   # fails harmlessly if it already exists
        npx --yes vercel@latest link --yes --project $Project
        if ($LASTEXITCODE -ne 0) { throw "vercel link failed: run  npx vercel login  first" }
    }
    $log = npx --yes vercel@latest deploy --prod --yes 2>&1 | ForEach-Object { "$_" }
    $log | ForEach-Object { Write-Host "  $_" }
    if ($LASTEXITCODE -ne 0) { throw "vercel deploy failed" }
    $alias = ($log | Select-String -Pattern "Aliased:?\s+(https://\S+?)(\s|$)" | Select-Object -Last 1)
    $url = if ($alias) { $alias.Matches[0].Groups[1].Value } else { "https://$Project.vercel.app" }
    Write-Host ""
    Write-Host "  VERCEL LINK:  $url" -ForegroundColor Green
    Write-Host "  (it forwards to $Backend while this PC keeps the app running)" -ForegroundColor Green
    Write-Host ""
}
finally { Pop-Location }
