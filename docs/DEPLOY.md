# Deploying the classifier (Hugging Face Spaces, Azure or AWS)

The web app (`webapp/server.py`) serves the interface and a JSON API from one process:

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | the web interface |
| GET | `/api/health` | liveness / health probe |
| POST | `/api/classify` | `{"texts": ["..."], "adapter": "afriberta_kir_s42"}` → labels in English with probabilities, language, English meaning |
| GET | `/docs` | interactive API documentation (Swagger UI) |

## 1. Run locally

```bash
.venv/Scripts/python -m uvicorn webapp.server:app --port 8000      # or .\start_app.ps1
curl -X POST localhost:8000/api/classify -H "Content-Type: application/json" \
     -d '{"texts": ["Amavubi yatsinze umukino wa gicuti"], "adapter": "afriberta_kir_s42"}'
```

## 1b. Public link from this PC (free, no account)

```powershell
winget install Cloudflare.cloudflared     # once
.\start_public.ps1                        # prints PUBLIC LINK: https://<random>.trycloudflare.com
```

The script starts the app with training switched off (`ALLOW_TRAINING=0`) and opens a Cloudflare quick tunnel to it.
Anyone with the link can use the website; nothing else on the PC is reachable. The link works only while the window is
open and the PC is awake, it changes on every start, and Cloudflare gives no uptime guarantee. Press Ctrl+C to stop
both the tunnel and the app. This is good for demos and presentations; use one of the options below for permanent hosting.

## 2. Public website on Hugging Face Spaces

Docker Spaces now need a Hugging Face PRO account (creating one on a free account fails with "402 Payment Required").
CPU Spaces have 16 GB of memory, enough for every model. Training is switched off there (`ALLOW_TRAINING=0`).

```bash
.venv/Scripts/hf auth login                      # once: a token with "write" access from huggingface.co/settings/tokens
.venv/Scripts/python scripts/deploy_space.py     # add --private to restrict access
```

The script creates the Space `<you>/african-language-classifier`, uploads the Dockerfile, code, adapters and language
detector, and prints the address (`https://<you>-african-language-classifier.hf.space`). The first build takes
15-20 minutes; run the script again after changes to redeploy. Free Spaces sleep after 48 hours without visitors and wake
on the next visit (about a minute).

## 2b. Build the container yourself

```bash
docker build -t lrl-classifier:v1 .
docker run -p 7860:7860 lrl-classifier:v1
```

The base models and the translation model are downloaded at build time, so containers start
without network access to Hugging Face. Size the container with **2 vCPU and 6 GB of memory**:
an adapter's base model needs 1–2 GB and the NLLB translation model about 2.5 GB.

## 3a. Azure Container Apps

**One command:** `az login`, then `.\scripts\deploy_azure.ps1`. It creates the resource group, registry and app,
builds the image in Azure and prints the public `https://...azurecontainerapps.io` link. Use `-AlwaysOn` on
presentation day (no wake-up wait) and `-Sleep` afterwards; `az group delete -n lrlc-rg --yes` removes everything.
The manual steps below do the same thing.


`southafricanorth` keeps latency low for African users.

```bash
az login
az group create -n lrlc-rg -l southafricanorth
az acr create -g lrlc-rg -n <yourregistry> --sku Basic
# Build in Azure, so Docker isn't needed locally:
az acr build -r <yourregistry> -t lrl-classifier:v1 .

az containerapp env create -n lrlc-env -g lrlc-rg -l southafricanorth
az containerapp create -n lrl-classifier -g lrlc-rg --environment lrlc-env \
  --image <yourregistry>.azurecr.io/lrl-classifier:v1 \
  --registry-server <yourregistry>.azurecr.io --registry-identity system \
  --target-port 7860 --ingress external --cpu 2 --memory 6Gi \
  --min-replicas 0 --max-replicas 2
az containerapp show -n lrl-classifier -g lrlc-rg --query properties.configuration.ingress.fqdn -o tsv
```

`--min-replicas 0` scales to zero when idle, which keeps cost low, but the first request after
an idle period waits for the model to load. Set it to 1 for a live demo.

## 3b. AWS (one EC2 server, one command)

```powershell
aws configure                      # once: access key from AWS console -> your name -> Security credentials
.\scripts\deploy_aws.ps1           # prints AWS LINK: http://<fixed IP>; it answers after about 25-35 minutes
```

The script creates a firewall rule that only allows port 80, then an `m7i-flex.large` server (2 vCPU, 8 GB, Amazon
Linux 2023) and an Elastic IP, so the address never changes. On first boot the server clones this repository from GitHub
and builds the Dockerfile itself, so push your changes first. No Docker is needed on your PC. The build log is at
`/var/log/lrlc-setup.log` on the server.

| Command | What it does |
|---|---|
| `.\scripts\deploy_aws.ps1 -Update` | rebuilds from GitHub on a new server, same address |
| `.\scripts\deploy_aws.ps1 -Domain name.duckdns.org` | serves the site at `https://name.duckdns.org` (free name from duckdns.org pointed at the server's IP; Caddy gets the HTTPS certificate) |
| `.\scripts\deploy_aws.ps1 -Stop` / `-Start` | pause or resume the server (no compute charges while stopped) |
| `.\scripts\deploy_aws.ps1 -Delete` | removes the server, the address and the firewall rule |
| `-Region eu-west-1`, `-InstanceType t3.large` | other region or machine (needs at least 8 GB of memory) |

**Automatic deploys:** `.github/workflows/deploy-aws.yml` runs `deploy_aws.ps1 -Update` on GitHub after every push to
`main` that changes the app (docs, tests and the deploy scripts themselves don't trigger it). It needs the repository
secrets `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (GitHub: Settings → Secrets and variables → Actions). You can
also start it by hand from the Actions tab (**Run workflow**). The site is offline for about 10 minutes during each deploy.

Without `-Domain` the link is plain `http://`, so browsers show "Not secure".

## Cost and security notes

- Both platforms bill while the app runs. When the demo is over, delete the Azure resource group
  (`az group delete -n lrlc-rg`) or run `.\scripts\deploy_aws.ps1 -Delete`.
- The endpoint is public. For anything beyond a demo, put an API key or Azure/AWS
  authentication in front of it. If you classify real SMS, don't log message text: SMS is
  personal data under POPIA (South Africa) and Rwanda's data-protection law.
