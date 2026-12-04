"""Classify texts with a saved adapter.

    python scripts/predict.py --adapter adapters/afriberta_kir_s42 "Amavubi yatsinze umukino"
    python scripts/predict.py --adapter adapters/afriberta_kir_s42 --file messages.txt --top-k 3
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lrlc.inference import Classifier  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True, help="folder written by run.py (contains lrlc.json)")
    ap.add_argument("--file", help="one text per line")
    ap.add_argument("--top-k", type=int, default=1)
    ap.add_argument("texts", nargs="*")
    args = ap.parse_args()

    texts = list(args.texts)
    if args.file:
        texts += [l.strip() for l in Path(args.file).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not texts:
        ap.error("give texts as arguments or with --file")

    clf = Classifier(args.adapter)
    for text, preds in zip(texts, clf.predict(texts, args.top_k)):
        shown = "  ".join(f"{label} {p:.2f}" for label, p in preds)
        print(f"{shown:<40} {text[:90]}")


if __name__ == "__main__":
    main()
