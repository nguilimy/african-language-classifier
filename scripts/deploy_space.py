"""Publish the web app as a Hugging Face Space (free CPU hardware, 16 GB memory - enough for every model).

    hf auth login                                   # once: paste a token with "write" access
    python scripts/deploy_space.py                  # -> https://huggingface.co/spaces/<you>/african-language-classifier
    python scripts/deploy_space.py --private        # only you (and people you invite) can open it

The Space builds the Dockerfile in this folder: it installs the requirements, bakes the models into the image
and serves the site on port 7860. The first build takes about 15-20 minutes; later uploads only rebuild what changed.
Training is switched off on the Space (ALLOW_TRAINING=0); everything else works as on your computer.
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]
FILES = ["Dockerfile", "requirements.txt", "src/**", "webapp/**", "adapters/**", "models/**", "results/results.jsonl"]
SPACE_CARD = """---
title: African Language Classifier
emoji: 🌍
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: Classify news and messages in African languages and Arabic
---

Zero-shot and few-shot classification of news and messages in African languages and Arabic, with LoRA adapters
on AfriBERTa and XLM-R, NLLB-200 translation to English, zero-shot labels by meaning, and a map of where each
language is spoken.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="african-language-classifier", help="Space name (default: %(default)s)")
    ap.add_argument("--private", action="store_true", help="make the Space private")
    args = ap.parse_args()

    api = HfApi()
    user = api.whoami()["name"]                       # fails with a clear message if you are not logged in
    repo = f"{user}/{args.name}"
    api.create_repo(repo, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
    api.add_space_variable(repo, "ALLOW_TRAINING", "0")

    with tempfile.TemporaryDirectory() as tmp:
        card = Path(tmp) / "README.md"
        card.write_text(SPACE_CARD, encoding="utf-8")
        api.upload_file(path_or_fileobj=str(card), path_in_repo="README.md", repo_id=repo, repo_type="space")
    api.upload_folder(folder_path=str(ROOT), repo_id=repo, repo_type="space", allow_patterns=FILES,
                      ignore_patterns=["**/__pycache__/**", "**/*.pyc"], commit_message="Deploy the web app")

    print("\nUploaded. The Space is building (about 15-20 minutes the first time):")
    print(f"  page:     https://huggingface.co/spaces/{repo}")
    print(f"  website:  https://{repo.replace('/', '-').replace('_', '-').lower()}.hf.space")


if __name__ == "__main__":
    main()
