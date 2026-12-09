# Deploying the classifier (AWS)

Live at **https://african-language-classifier.duckdns.org**: one AWS EC2 server, rebuilt automatically after every
push to `main` (see section 3).

The web app (`webapp/server.py`) serves the interface and a JSON API from one process:

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | the web interface |
| GET | `/api/health` | liveness / health probe |
| POST | `/api/classify` | `{"texts": ["..."], "adapter": "afriberta_kir_s42"}` → labels in English with probabilities, language, English meaning |
| POST | `/api/transcribe` | body: 16 kHz 16-bit WAV (`?language=swa` optional) → `{"text", "language", "seconds"}` (Whisper) |
| GET | `/docs` | interactive API documentation (Swagger UI) |

## 1. Run locally

```bash
.venv/Scripts/python -m uvicorn webapp.server:app --port 8000      # or .\start_app.ps1
curl -X POST localhost:8000/api/classify -H "Content-Type: application/json" \
     -d '{"texts": ["Amavubi yatsinze umukino wa gicuti"], "adapter": "afriberta_kir_s42"}'
```

## 2. Build the container yourself

```bash
docker build -t lrl-classifier:v1 .
docker run -p 7860:7860 lrl-classifier:v1
```

The base models and the translation model are downloaded at build time, so containers start
without network access to Hugging Face. Size the container with **2 vCPU and 6 GB of memory**:
an adapter's base model needs 1–2 GB and the NLLB translation model about 2.5 GB.

## 3. AWS (one EC2 server, one command)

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

- AWS bills while the server runs. Pause it with `.\scripts\deploy_aws.ps1 -Stop` (the site is offline until
  `-Start`), or run `-Delete` when the project is over to stop all charges.
- The endpoint is public. For anything beyond a demo, put an API key or AWS
  authentication in front of it. If you classify real SMS, don't log message text: SMS is
  personal data under POPIA (South Africa) and Rwanda's data-protection law.
