# Publish the web app on AWS: one EC2 server with a fixed public address. It runs all the models.
#
#   aws configure                      # once: an access key from AWS console -> your name -> Security credentials
#   .\scripts\deploy_aws.ps1           # first deploy: prints the link; the site answers after about 25-35 minutes
#   .\scripts\deploy_aws.ps1 -Update   # after pushing changes to GitHub: replaces the server, same address
#   .\scripts\deploy_aws.ps1 -Update -Domain myname.duckdns.org
#                                      # serve the site at https://myname.duckdns.org (a free name from duckdns.org,
#                                      # pointed at the server's IP first). HTTPS certificates are automatic (Caddy),
#                                      # and later -Update runs keep the name.
#   .\scripts\deploy_aws.ps1 -Stop     # pause the server (stops compute charges; the address is kept)
#   .\scripts\deploy_aws.ps1 -Start    # resume it (the site answers again after about 2 minutes)
#   .\scripts\deploy_aws.ps1 -Delete   # remove everything this script created (stops all charges)
#
# HTTPS certificates are kept on a small separate disk (1 GB, about $0.08 a month) that moves from the old server to
# the new one at every -Update. Without it each new server asked Let's Encrypt for a new certificate, and Let's Encrypt
# gives only 5 per name per week: after a few deploys in a row the site was left without HTTPS.
# With an email address (-Email, or the ACME_EMAIL environment variable / GitHub secret) ZeroSSL is a second,
# separate certificate provider, used when Let's Encrypt refuses. The address is only sent to the server and ZeroSSL.
#
# How it works: the server (Amazon Linux 2023) installs Docker, clones this project from GitHub and builds the
# Dockerfile itself (the models are downloaded into the image there), so nothing large is uploaded from this PC and
# Docker is not needed here. Push your changes to GitHub before deploying. Training is switched off (ALLOW_TRAINING=0).
# The default m7i-flex.large (2 vCPU, 8 GB memory) fits the models and is covered by the free-tier credits of new
# AWS accounts; check your credits and prices in the AWS Billing console. Use -Stop when nobody needs the site.
param(
    [string]$Region = "",
    [string]$InstanceType = "m7i-flex.large",
    [string]$Name = "african-language-classifier",
    [string]$Repo = "",
    [string]$Domain = "",
    [string]$Email = $env:ACME_EMAIL,
    [switch]$Update,
    [switch]$Stop,
    [switch]$Start,
    [switch]$Delete
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $aws) { $aws = "C:\Program Files\Amazon\AWSCLIV2\aws.exe" }
if (-not $Region) { $Region = $env:AWS_REGION }
if (-not $Region) { $Region = (& $aws configure get region); if (-not $Region) { $Region = "us-east-1" } }
function Invoke-Aws {
    $ErrorActionPreference = "Continue"           # the CLI writes warnings to stderr; judge by the exit code instead
    $out = & $aws @args --region $Region --output text 2>&1
    if ($LASTEXITCODE -ne 0) { throw "aws $($args[0..1] -join ' ') failed:`n$out" }
    return $out
}

# ------------------------------------------------------------------------------------------------ checks
$ErrorActionPreference = "Continue"
$who = & $aws sts get-caller-identity --query Account --output text 2>&1
$ErrorActionPreference = "Stop"
if ($LASTEXITCODE -ne 0) { throw "AWS credentials are not working. Run 'aws configure' with a new access key.`n$who" }
Write-Host "AWS account $who, region $Region" -ForegroundColor Cyan

$filter = "Name=tag:App,Values=$Name"
$instance = Invoke-Aws ec2 describe-instances --filters $filter "Name=instance-state-name,Values=pending,running,stopping,stopped" `
    --query "Reservations[].Instances[].InstanceId"
$instance = "$instance".Trim()
$eip = "$(Invoke-Aws ec2 describe-addresses --filters $filter --query 'Addresses[0].AllocationId')".Trim()
if ($eip -eq "None") { $eip = "" }

# A name set by an earlier -Domain deploy is kept on the server's tags.
$savedDomain = ""
if ($instance) {
    $savedDomain = "$(Invoke-Aws ec2 describe-tags --filters "Name=resource-id,Values=$instance" "Name=key,Values=Domain" --query 'Tags[0].Value')".Trim()
    if ($savedDomain -eq "None") { $savedDomain = "" }
}
if (-not $Domain) { $Domain = $savedDomain }
$Domain = $Domain.Trim().ToLower() -replace "^https?://", "" -replace "/.*$", ""
if ($instance -and $Domain -ne $savedDomain -and -not ($Stop -or $Start -or $Delete)) { $Update = $true }   # new name: rebuild

function Show-Link {
    if ($Domain) { return "https://$Domain" }
    $ip = "$(Invoke-Aws ec2 describe-addresses --allocation-ids $eip --query 'Addresses[0].PublicIp')".Trim()
    return "http://$ip"
}

# ------------------------------------------------------------------------------------------------ stop / start / delete
if ($Stop -or $Start) {
    if (-not $instance) { throw "No server found: run the script without -Stop/-Start first." }
    if ($Stop) { Invoke-Aws ec2 stop-instances --instance-ids $instance | Out-Null; Write-Host "Stopping the server. The address is kept." -ForegroundColor Green }
    else { Invoke-Aws ec2 start-instances --instance-ids $instance | Out-Null; Write-Host "Starting: $(Show-Link) answers in about 2 minutes." -ForegroundColor Green }
    exit
}
if ($Delete) {
    if ($instance) {
        Invoke-Aws ec2 terminate-instances --instance-ids $instance | Out-Null
        Write-Host "Waiting for the server to be removed..."
        Invoke-Aws ec2 wait instance-terminated --instance-ids $instance | Out-Null
    }
    if ($eip) { Invoke-Aws ec2 release-address --allocation-id $eip | Out-Null }
    $certVol = "$(Invoke-Aws ec2 describe-volumes --filters $filter "Name=tag:Role,Values=certs" --query 'Volumes[0].VolumeId')".Trim()
    if ($certVol -and $certVol -ne "None") { Invoke-Aws ec2 delete-volume --volume-id $certVol | Out-Null }
    $sg = "$(Invoke-Aws ec2 describe-security-groups --filters $filter --query 'SecurityGroups[0].GroupId')".Trim()
    if ($sg -and $sg -ne "None") { Invoke-Aws ec2 delete-security-group --group-id $sg | Out-Null }
    Write-Host "Removed the server, its address, its certificate disk and its firewall rule." -ForegroundColor Green
    exit
}
if ($instance -and -not $Update) {
    Write-Host "Already deployed: $(Show-Link)   (use -Update to rebuild from GitHub, -Stop to pause)" -ForegroundColor Green
    exit
}

# ------------------------------------------------------------------------------------------------ deploy
if (-not $Repo) { $Repo = (git remote get-url origin).Trim() }
Write-Host "== 1/4 Firewall: allow web traffic only (ports 80 and 443)" -ForegroundColor Cyan
$sg = "$(Invoke-Aws ec2 describe-security-groups --filters $filter --query 'SecurityGroups[0].GroupId')".Trim()
if (-not $sg -or $sg -eq "None") {
    $sg = "$(Invoke-Aws ec2 create-security-group --group-name "$Name-web" --description "Web access for $Name" `
        --tag-specifications "ResourceType=security-group,Tags=[{Key=App,Value=$Name}]" --query GroupId)".Trim()
    Invoke-Aws ec2 authorize-security-group-ingress --group-id $sg --protocol tcp --port 80 --cidr 0.0.0.0/0 | Out-Null
}
if ($Domain) {   # HTTPS as well; an "already exists" answer is fine
    $ErrorActionPreference = "Continue"
    & $aws ec2 authorize-security-group-ingress --region $Region --group-id $sg --protocol tcp --port 443 --cidr 0.0.0.0/0 2>&1 | Out-Null
    $ErrorActionPreference = "Stop"
}

# The certificate disk (only with a domain): found by its tags, or made in the zone of the current server.
$certVol = ""; $zone = ""
if ($Domain) {
    try {
        $found = "$(Invoke-Aws ec2 describe-volumes --filters $filter "Name=tag:Role,Values=certs" --query 'Volumes[0].[VolumeId,AvailabilityZone]')".Trim()
        if ($found -and $found -ne "None") {
            $certVol, $zone = $found -split "\s+"
        } else {
            if ($instance) { $zone = "$(Invoke-Aws ec2 describe-instances --instance-ids $instance --query 'Reservations[0].Instances[0].Placement.AvailabilityZone')".Trim() }
            else {
                $zone = "$(Invoke-Aws ec2 describe-instance-type-offerings --location-type availability-zone `
                    --filters "Name=instance-type,Values=$InstanceType" --query 'InstanceTypeOfferings[0].Location')".Trim()
            }
            $certVol = "$(Invoke-Aws ec2 create-volume --availability-zone $zone --size 1 --volume-type gp3 `
                --tag-specifications "ResourceType=volume,Tags=[{Key=Name,Value=$Name-certs},{Key=App,Value=$Name},{Key=Role,Value=certs}]" `
                --query VolumeId)".Trim()
            Invoke-Aws ec2 wait volume-available --volume-ids $certVol | Out-Null
            Write-Host "   made the certificate disk $certVol ($zone)"
        }
    } catch {
        Write-Warning "No certificate disk (the new server will ask for a new certificate): $_"
        $certVol = ""; $zone = ""
    }
}

Write-Host "== 2/4 Server: $InstanceType with Amazon Linux 2023" -ForegroundColor Cyan
$ami = "$(Invoke-Aws ssm get-parameters --names /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query 'Parameters[0].Value')".Trim()
if ($Domain) {
    # Caddy answers on ports 80/443 for the name, gets a free Let's Encrypt certificate and forwards to the app.
    # Its data (the certificate) goes on the certificate disk, attached by this script once the old server is gone.
    $issuers = if ($Email) { @"
		issuer acme {
			email $Email
		}
		issuer acme {
			dir https://acme.zerossl.com/v2/DV90
			email $Email
		}
"@ } else { "		issuer acme" }
    $caddyfile = @"
$Domain {
	tls {
$issuers
	}
	reverse_proxy lrl:7860
}
"@
    $disk = if ($certVol) { "/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_$($certVol -replace '-', '')" } else { "" }
    $runLines = @"
docker network create web
docker run -d --name lrl --restart always --network web -e ALLOW_TRAINING=0 lrl-classifier
CADDY_DATA=caddy_data
DISK="$disk"
if [ -n "`$DISK" ]; then
  for i in `$(seq 1 90); do [ -e "`$DISK" ] && break; sleep 10; done
  # (inside "if", a failure doesn't stop this script: Caddy then keeps its data on the server itself)
  if [ -e "`$DISK" ] && { blkid "`$DISK" || mkfs.ext4 -q "`$DISK"; } && mkdir -p /srv/caddy && mount "`$DISK" /srv/caddy; then
    echo "`$DISK /srv/caddy ext4 defaults,nofail 0 2" >> /etc/fstab
    CADDY_DATA=/srv/caddy
  fi
fi
# Caddy's settings: Let's Encrypt first, then ZeroSSL (needs the email) if Let's Encrypt refuses.
mkdir -p /srv/caddy-config
cat > /srv/caddy-config/Caddyfile <<'CADDYFILE'
$caddyfile
CADDYFILE
if docker run --rm -v /srv/caddy-config:/etc/caddy:ro caddy:2 caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile; then
  docker run -d --name caddy --restart always --network web -p 80:80 -p 443:443 -v `$CADDY_DATA:/data -v /srv/caddy-config:/etc/caddy:ro caddy:2
else   # settings refused: the plain proxy, Let's Encrypt only
  docker run -d --name caddy --restart always --network web -p 80:80 -p 443:443 -v `$CADDY_DATA:/data caddy:2 caddy reverse-proxy --from $Domain --to lrl:7860
fi
"@
} else {
    $runLines = "docker run -d --name lrl --restart always -p 80:7860 -e ALLOW_TRAINING=0 lrl-classifier"
}
$userData = @"
#!/bin/bash
# Runs once on the new server. Progress: /var/log/lrlc-setup.log
exec > /var/log/lrlc-setup.log 2>&1
set -eux
fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap defaults 0 0' >> /etc/fstab
dnf install -y docker git
systemctl enable --now docker
git clone --depth 1 $Repo /opt/app
cd /opt/app && mkdir -p models
docker build -t lrl-classifier .
$runLines
"@
$tmp = New-Item -ItemType Directory -Force (Join-Path ([IO.Path]::GetTempPath()) "lrlc-aws")   # works on Windows and on Linux (GitHub Actions)
$udFile = Join-Path $tmp "user-data.sh"; $bdFile = Join-Path $tmp "disk.json"
[IO.File]::WriteAllText($udFile, ($userData -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
[IO.File]::WriteAllText($bdFile, '[{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":40,"VolumeType":"gp3","DeleteOnTermination":true}}]',
    (New-Object Text.UTF8Encoding $false))
$domainTag = if ($Domain) { ",{Key=Domain,Value=$Domain}" } else { "" }
$placement = if ($zone) { @("--placement", "AvailabilityZone=$zone") } else { @() }
$old = $instance
$instance = "$(Invoke-Aws ec2 run-instances --image-id $ami --instance-type $InstanceType --security-group-ids $sg `
    --user-data "file://$udFile" --block-device-mappings "file://$bdFile" --metadata-options HttpTokens=required @placement `
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$Name},{Key=App,Value=$Name}$domainTag]" `
    --query 'Instances[0].InstanceId')".Trim()
Write-Host "   server $instance starting..."
Invoke-Aws ec2 wait instance-running --instance-ids $instance | Out-Null

Write-Host "== 3/4 Fixed public address" -ForegroundColor Cyan
if (-not $eip) {
    $eip = "$(Invoke-Aws ec2 allocate-address --domain vpc `
        --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=App,Value=$Name}]" --query AllocationId)".Trim()
}
Invoke-Aws ec2 associate-address --allocation-id $eip --instance-id $instance --allow-reassociation | Out-Null
if ($old) {
    Write-Host "   removing the previous server $old"
    Invoke-Aws ec2 terminate-instances --instance-ids $old | Out-Null
}
if ($certVol) {   # move the certificate disk to the new server (it comes free when the old one is gone)
    try {
        $state = "$(Invoke-Aws ec2 describe-volumes --volume-ids $certVol --query 'Volumes[0].State')".Trim()
        if ($state -ne "available") {
            if ($old) { Invoke-Aws ec2 wait instance-terminated --instance-ids $old | Out-Null }
            Invoke-Aws ec2 wait volume-available --volume-ids $certVol | Out-Null
        }
        Invoke-Aws ec2 attach-volume --volume-id $certVol --instance-id $instance --device /dev/sdf | Out-Null
        Write-Host "   certificate disk $certVol attached"
    } catch {
        Write-Warning "The certificate disk could not be attached (the new server will ask for a new certificate): $_"
    }
}
$url = Show-Link
Write-Host ""
Write-Host "  AWS LINK:  $url" -ForegroundColor Green
Write-Host ""

Write-Host "== 4/4 Building on the server (downloads the models: about 25-35 minutes). You can close this window;" -ForegroundColor Cyan
Write-Host "   the build carries on, and the link starts working by itself when it is done."
$t0 = Get-Date
while (((Get-Date) - $t0).TotalMinutes -lt 60) {
    try {
        $h = Invoke-RestMethod "$url/api/health" -TimeoutSec 5
        if ($h.status -eq "ok") { Write-Host "`n  READY:  $url" -ForegroundColor Green; exit }
    } catch { }
    Write-Host ("   {0:N0} min..." -f ((Get-Date) - $t0).TotalMinutes)
    Start-Sleep 60
}
Write-Host "Still building after 60 minutes. Check the log in the AWS console: EC2 -> $instance -> Actions -> Monitor -> Get system log."
exit 1   # so an automatic deploy (GitHub Actions) shows as failed
