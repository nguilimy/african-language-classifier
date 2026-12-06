# Publish the web app on Azure Container Apps and print its public link.
#
#   az login                                   # once
#   .\scripts\deploy_azure.ps1                 # first deploy (about 25-40 minutes: the image is built in Azure)
#   .\scripts\deploy_azure.ps1                 # run again after changes: builds a new image and updates the app
#   .\scripts\deploy_azure.ps1 -AlwaysOn       # keep one copy running (no wake-up wait; costs more) - e.g. on presentation day
#   .\scripts\deploy_azure.ps1 -Sleep          # back to scaling to zero when nobody visits
#   az group delete -n lrlc-rg --yes           # remove everything (stops all charges)
#
# What it creates, all in one resource group:
#   - an Azure Container Registry (Basic) that stores the image, built in the cloud with "az acr build"
#   - a Container Apps environment + app: 4 vCPU / 8 GB (the four models need about 5 GB), public HTTPS,
#     scales to zero when idle so you only pay while it is used. Training is switched off (ALLOW_TRAINING=0).
param(
    [string]$ResourceGroup = "lrlc-rg",
    [string]$Location = "westeurope",
    [string]$AppName = "african-language-classifier",
    [switch]$AlwaysOn,
    [switch]$Sleep
)
$ErrorActionPreference = "Stop"
$az = (Get-Command az -ErrorAction SilentlyContinue).Source
if (-not $az) { $az = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd" }
function Invoke-Az { & $az @args; if ($LASTEXITCODE -ne 0) { throw "az $($args[0..2] -join ' ') failed" } }

Set-Location (Split-Path $PSScriptRoot -Parent)
$sub = & $az account show --query id -o tsv 2>$null
if (-not $sub) {
    throw ("No Azure subscription found. 'az login' can succeed without one: the account also needs a subscription to " +
           "deploy into. Create one (Azure for Students, no card: https://azure.microsoft.com/free/students - or the " +
           "free account: https://azure.microsoft.com/free), then run 'az login' again and re-run this script.")
}
# The registry name must be unique in all of Azure: derive it from the subscription.
$acr = "lrlc" + ($sub -replace "-", "").Substring(0, 10)
$envName = "$AppName-env"
$tag = "v" + (Get-Date -Format "yyyyMMdd-HHmm")
$image = "$acr.azurecr.io/lrl-classifier:$tag"

# Only change the scaling of an existing app.
if ($AlwaysOn -or $Sleep) {
    $min = if ($AlwaysOn) { 1 } else { 0 }
    Invoke-Az containerapp update -n $AppName -g $ResourceGroup --min-replicas $min --output none
    Write-Host "Minimum copies running: $min" -ForegroundColor Green
    exit
}

Write-Host "== 1/5 Azure setup" -ForegroundColor Cyan
Invoke-Az extension add --name containerapp --upgrade --yes --only-show-errors
foreach ($ns in "Microsoft.App", "Microsoft.OperationalInsights", "Microsoft.ContainerRegistry") {
    Invoke-Az provider register --namespace $ns --wait --only-show-errors
}
Invoke-Az group create -n $ResourceGroup -l $Location --output none

Write-Host "== 2/5 Container registry $acr" -ForegroundColor Cyan
& $az acr show -n $acr -g $ResourceGroup --output none 2>$null
if ($LASTEXITCODE -ne 0) { Invoke-Az acr create -n $acr -g $ResourceGroup --sku Basic --admin-enabled true --output none }

Write-Host "== 3/5 Building the image in Azure (the first build downloads the models: 20-30 minutes)" -ForegroundColor Cyan
Invoke-Az acr build --registry $acr --image "lrl-classifier:$tag" --timeout 7200 .

Write-Host "== 4/5 Container Apps environment" -ForegroundColor Cyan
& $az containerapp env show -n $envName -g $ResourceGroup --output none 2>$null
if ($LASTEXITCODE -ne 0) { Invoke-Az containerapp env create -n $envName -g $ResourceGroup -l $Location --output none }

Write-Host "== 5/5 Starting the app" -ForegroundColor Cyan
$pass = & $az acr credential show -n $acr --query "passwords[0].value" -o tsv
& $az containerapp show -n $AppName -g $ResourceGroup --output none 2>$null
if ($LASTEXITCODE -ne 0) {
    Invoke-Az containerapp create -n $AppName -g $ResourceGroup --environment $envName --image $image `
        --registry-server "$acr.azurecr.io" --registry-username $acr --registry-password $pass `
        --target-port 7860 --ingress external --cpu 4 --memory 8Gi --min-replicas 0 --max-replicas 1 `
        --env-vars ALLOW_TRAINING=0 WARM_UP=1 --output none
} else {
    Invoke-Az containerapp update -n $AppName -g $ResourceGroup --image $image --output none
}
$url = & $az containerapp show -n $AppName -g $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
Write-Host ""
Write-Host "Deployed: https://$url" -ForegroundColor Green
Write-Host "The first visit after a quiet period wakes the app (a few minutes the first time, while the image is pulled)."
