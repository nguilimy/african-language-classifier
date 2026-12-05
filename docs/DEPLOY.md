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

### Same, with a fixed address on Vercel

```powershell
npx vercel login              # once
.\start_public.ps1 -Vercel    # also prints VERCEL LINK: https://african-language-classifier.vercel.app
```

Vercel serves the pages, and `/api/*`, `/docs` and `/openapi.json` are forwarded to the tunnel. The models can't run on
Vercel itself: its free functions are limited to about 250 MB, and PyTorch plus the models need about 5 GB. Because the
tunnel address changes on every start, `scripts/deploy_vercel.ps1` rebuilds `dist/vercel` (not committed) with the new
address and redeploys, which takes about 20 seconds. The Vercel address stays the same, but it only answers while this PC
runs the script. To redeploy by hand: `.\scripts\deploy_vercel.ps1 -Backend https://<x>.trycloudflare.com`.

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

## 3b. AWS App Runner

App Runner is not offered in `af-south-1` (Cape Town), so this example uses `eu-west-1`.
For Cape Town, use ECS Fargate with the same image.

```bash
aws ecr create-repository --repository-name lrl-classifier --region eu-west-1
aws ecr get-login-password --region eu-west-1 | docker login --username AWS --password-stdin <account>.dkr.ecr.eu-west-1.amazonaws.com
docker tag lrl-classifier:v1 <account>.dkr.ecr.eu-west-1.amazonaws.com/lrl-classifier:v1
docker push <account>.dkr.ecr.eu-west-1.amazonaws.com/lrl-classifier:v1
```

Then go to **App Runner → Create service → Container registry → Amazon ECR** and set:
- image: the one you pushed
- port: `7860`
- CPU/memory: 2 vCPU / 6 GB
- health check: HTTP `/api/health`

## Cost and security notes

- Both platforms bill while replicas run. Delete the resource group (`az group delete -n lrlc-rg`)
  or the App Runner service when the demo is over.
- The endpoint is public. For anything beyond a demo, put an API key or Azure/AWS
  authentication in front of it. If you classify real SMS, don't log message text: SMS is
  personal data under POPIA (South Africa) and Rwanda's data-protection law.
