"""Run the whole experiment grid, then build the report.

    python scripts/experiments.py --profile quick   # ~3-4 h on a 12-core CPU
    python scripts/experiments.py --profile full    # the complete grid; use a GPU
    python scripts/experiments.py --profile kinyarwanda   # KINNEWS: Kirundi -> Kinyarwanda
    python scripts/experiments.py --profile setswana      # DSFSI Dikgang: few-shot Setswana
    python scripts/experiments.py --profile sib200        # zero-shot to ~56 African langs + 10 Arabic varieties
    python scripts/experiments.py --profile injongo       # SMS-like intents, 16 African languages

Each step calls scripts/run.py, so any step can also be rerun by hand.
Results accumulate in results/results.jsonl.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = [sys.executable, str(ROOT / "scripts" / "run.py")]

PROFILES = {
    "quick": dict(
        dataset="masakhanews",
        # AfriBERTa was not pre-trained on English, so its source is Swahili;
        # XLM-R uses English, the usual cross-lingual transfer setting.
        sources={"afriberta": "swa", "xlmr": "eng"},
        zs_targets=["hau", "yor", "ibo", "pcm", "amh"],
        zs_steps=250,
        fs_targets=["hau", "yor"],
        shots=["5", "20", "50"],
        seeds=["1", "2"],
        fs_max_steps=100,
        max_test=300,
    ),
    "full": dict(
        dataset="masakhanews",
        sources={"afriberta": "swa", "xlmr": "eng"},
        zs_targets=["amh", "hau", "ibo", "lin", "lug", "orm", "pcm", "run", "sna", "som", "tir", "xho", "yor"],
        zs_steps=None,
        fs_targets=["amh", "hau", "ibo", "pcm", "som", "yor"],
        shots=["5", "10", "20", "50", "all"],
        seeds=["1", "2", "3"],
        fs_max_steps=None,
        max_test=None,
    ),
    # KINNEWS/KIRNEWS share one 14-class scheme, so Kirundi -> Kinyarwanda is a
    # true zero-shot transfer between two closely related Bantu languages that
    # AfriBERTa saw in pre-training (as "Gahuza").
    "kinyarwanda": dict(
        dataset="kinnews",
        sources={"afriberta": "kir", "xlmr": "kir"},
        zs_targets=["kin"],
        zs_steps=300,
        fs_targets=["kin"],
        shots=["5", "20", "50"],
        seeds=["1", "2"],
        fs_max_steps=150,
        max_test=1000,
    ),
    # Setswana has no source language with the same labels: few-shot only.
    "setswana": dict(
        dataset="dikgang",
        sources={},
        models=["puoberta", "afriberta", "xlmr"],  # monolingual vs. African vs. massively multilingual
        zs_targets=[],
        zs_steps=None,
        fs_targets=["tsn"],
        shots=["5", "20", "50"],
        seeds=["1", "2"],
        fs_max_steps=150,
        max_test=None,
    ),
    # SIB-200: one topic task in 205 languages. Train on English and on Swahili,
    # evaluate on every African language and every Arabic variety.
    "sib200": dict(
        dataset="sib200",
        sources={"afriberta": ["eng_Latn", "swh_Latn"], "xlmr": ["eng_Latn", "swh_Latn"]},
        zs_targets=["@africa+arabic"],
        zs_steps=None,
        zs_epochs=5,
        fs_targets=["kin_Latn", "zul_Latn", "wol_Latn", "ary_Arab", "arb_Arab"],
        shots=["5", "10", "20"],
        seeds=["1", "2", "3"],
        fs_max_steps=150,
        max_test=None,
    ),
    # InjongoIntent: short user messages (banking, travel, food, ...), 40 intents.
    "injongo": dict(
        dataset="injongo",
        sources={"afriberta": ["eng", "swa"], "xlmr": ["eng", "swa"]},
        zs_targets=["@africa"],
        zs_steps=None,
        zs_epochs=3,
        fs_targets=["kin", "wol", "zul"],
        shots=["5", "10", "20"],
        seeds=["1", "2"],
        fs_max_steps=200,
        max_test=None,
    ),
}


def call(args: list[str]) -> None:
    print("\n$ run.py " + " ".join(args), flush=True)
    subprocess.run(RUN + args, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=PROFILES, default="quick")
    ap.add_argument("--models", nargs="+", help="default: the profile's models, else afriberta xlmr")
    ap.add_argument("--skip", nargs="*", default=[], choices=["baseline", "zero-shot", "few-shot", "zero+few"])
    a = ap.parse_args()
    p = PROFILES[a.profile]
    cap_test = ["--max-test", str(p["max_test"])] if p["max_test"] else []
    data = ["--dataset", p["dataset"]]

    if "baseline" not in a.skip:
        shots = p["shots"] + ([] if "all" in p["shots"] else ["all"])
        call(["baseline", "--targets", *p["fs_targets"], "--shots", *shots, "--seeds", *p["seeds"], *cap_test, *data])

    for model in a.models or p.get("models", ["afriberta", "xlmr"]):
        srcs = p["sources"].get(model) or []
        srcs = [srcs] if isinstance(srcs, str) else srcs
        src = srcs[0] if srcs else None          # zero+few starts from the first source's adapter
        adapter = ROOT / "adapters" / f"{model}_{src}_s42"
        if "zero-shot" not in a.skip:
            for zs_src in srcs:
                steps = ["--max-steps", str(p["zs_steps"])] if p["zs_steps"] else []
                steps += ["--epochs", str(p["zs_epochs"])] if p.get("zs_epochs") else []
                call(["zero-shot", "--model", model, "--source", zs_src, "--targets", *p["zs_targets"],
                      "--save-dir", str(ROOT / "adapters" / f"{model}_{zs_src}_s42"), *steps, *cap_test, *data])
        fs_steps = ["--max-steps", str(p["fs_max_steps"])] if p["fs_max_steps"] else []
        common = ["--model", model, "--targets", *p["fs_targets"], "--shots", *p["shots"],
                  "--seeds", *p["seeds"], *fs_steps, *cap_test, *data]
        if "few-shot" not in a.skip:
            call(["few-shot", *common])
        if src and "zero+few" not in a.skip:
            call(["few-shot", *common, "--init-adapter", str(adapter)])

    call(["report"])


if __name__ == "__main__":
    main()
