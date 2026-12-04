"""Experiment runner.

Sub-commands
------------
zero-shot   Train a LoRA adapter on a source language, evaluate it on target
            languages it never saw labelled data for (cross-lingual transfer).
few-shot    Train on k examples per class from the target language, for several
            k and seeds. With --init-adapter, start from a source-language
            adapter instead of from scratch ("zero+few").
baseline    Char n-gram TF-IDF + logistic regression on the same few-shot samples.
report      Aggregate results/results.jsonl into tables and a learning-curve plot.

Every run appends one JSON line per (target, k, seed) to results/results.jsonl.
Run ``python scripts/run.py <command> -h`` for the options.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lrlc.data import (  # noqa: E402
    DATASETS, Split, dataset_labels, expand_langs, load_csv, load_hub, restrict_to_labels, sample_few_shot, subsample,
)

RESULTS = ROOT / "results" / "results.jsonl"
ADAPTERS = ROOT / "adapters"


# --------------------------------------------------------------------------- data
class Corpus:
    """Uniform access to MasakhaNEWS languages or to CSV files named <lang>_<split>.csv."""

    def __init__(self, args):
        self.kind = args.dataset
        self.csv_dir = Path(args.csv_dir) if args.csv_dir else None
        self.text_col, self.label_col = args.text_col, args.label_col
        if dataset_labels(self.kind):
            self.labels = list(dataset_labels(self.kind))
        elif args.labels:
            self.labels = args.labels
        else:
            first = (args.source if getattr(args, "source", None) else args.targets[0])
            self.labels = load_csv(self._path(first, "train"), self.text_col, self.label_col).label_names
            print(f"Label set inferred from {first}_train.csv: {self.labels}")

    def _path(self, lang: str, split: str) -> str:
        if self.csv_dir is None:
            raise SystemExit("--csv-dir is required with --dataset csv")
        return str(self.csv_dir / f"{lang}_{split}.csv")

    def get(self, lang: str, split: str) -> Split:
        if self.kind != "csv":
            return load_hub(self.kind, lang, split)
        return load_csv(self._path(lang, split), self.text_col, self.label_col, self.labels)


DATASET = "masakhanews"


def log_result(row: dict) -> None:
    row = {"dataset": DATASET, **row}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    row = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **row}
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    shown = {k: row[k] for k in ("dataset", "method", "model", "source", "target", "shots", "seed", "macro_f1", "accuracy", "n_test") if k in row}
    print("RESULT", json.dumps(shown, ensure_ascii=False), flush=True)


def parse_shots(values: list[str]) -> list[int | str]:
    return [v if v == "all" else int(v) for v in values]


# --------------------------------------------------------------------------- commands
def cmd_zero_shot(args) -> None:
    from lrlc.modeling import build_model, count_parameters
    from lrlc.train import TrainSettings, evaluate, train

    corpus = Corpus(args)
    src = subsample(corpus.get(args.source, "train"), args.max_train, args.seed)
    print(f"Source {args.source}: {len(src)} training examples")
    model, tok = build_model(args.model, len(corpus.labels), lora_from(args))
    tr, tot = count_parameters(model)
    print(f"Trainable parameters: {tr:,} / {tot:,} ({100 * tr / tot:.2f}%)")

    cfg = TrainSettings(epochs=args.epochs, batch_size=args.batch_size, lr=args.lr,
                        max_length=args.max_length, max_steps=args.max_steps, seed=args.seed)
    info = train(model, tok, src, cfg)

    out_dir = Path(args.save_dir) if args.save_dir else ADAPTERS / f"{args.model}_{args.source}_s{args.seed}"
    model.save_pretrained(out_dir)
    (out_dir / "lrlc.json").write_text(json.dumps({"model": args.model, "dataset": args.dataset,
                                                    "source": args.source, "labels": corpus.labels,
                                                    "train_labels": sorted(src.present_labels),
                                                    "max_length": args.max_length, "n_train": len(src)}, indent=2))
    print(f"Adapter saved to {out_dir}")

    for tgt in args.targets:
        if tgt == args.source:
            print(f"Skipping {tgt}: it is the source language, so not zero-shot")
            continue
        test = corpus.get(tgt, "test")
        allowed = src.present_labels & test.present_labels
        test, dropped = restrict_to_labels(test, allowed)
        test = subsample(test, args.max_test, args.seed)
        res = evaluate(model, tok, test, allowed, args.max_length)
        log_result({"method": "zero-shot", "model": args.model, "source": args.source, "target": tgt,
                    "shots": 0, "seed": args.seed, **res, "dropped_unseen_label": dropped,
                    "n_classes": len(allowed), "trainable_params": tr, **info, "adapter": str(out_dir)})


def cmd_few_shot(args) -> None:
    from lrlc.modeling import build_model, count_parameters
    from lrlc.train import TrainSettings, evaluate, train

    corpus = Corpus(args)
    init = args.init_adapter
    init_labels = None
    if init:
        meta = json.loads((Path(init) / "lrlc.json").read_text())
        if meta["model"] != args.model:
            raise SystemExit(f"--init-adapter was trained with {meta['model']}, not {args.model}")
        init_labels = set(meta["train_labels"])
    method = "zero+few" if init else "few-shot"
    source = Path(init).name if init else None

    for tgt in args.targets:
        full_train = corpus.get(tgt, "train")
        test_full = corpus.get(tgt, "test")
        for k in parse_shots(args.shots):
            for seed in args.seeds:
                train_split = full_train if k == "all" else sample_few_shot(full_train, k, seed)
                train_split = subsample(train_split, args.max_train, seed)
                allowed = train_split.present_labels | (init_labels or set())
                allowed &= test_full.present_labels
                test, dropped = restrict_to_labels(test_full, allowed)
                test = subsample(test, args.max_test, 0)  # same test subset for every seed
                print(f"\n== {method} | {args.model} | {tgt} | k={k} | seed={seed} | {len(train_split)} train ex.")

                model, tok = build_model(args.model, len(corpus.labels), lora_from(args), init_adapter=init)
                tr, _ = count_parameters(model)
                cfg = TrainSettings(epochs=args.epochs, batch_size=args.batch_size, lr=args.lr,
                                    max_length=args.max_length, min_steps=args.min_steps,
                                    max_steps=args.max_steps, seed=seed)
                info = train(model, tok, train_split, cfg)
                res = evaluate(model, tok, test, allowed, args.max_length)
                log_result({"method": method, "model": args.model, "source": source, "target": tgt,
                            "shots": k, "seed": seed, **res, "n_train": len(train_split),
                            "dropped_unseen_label": dropped, "n_classes": len(allowed),
                            "trainable_params": tr, **info})
                if args.save_dir:
                    d = Path(args.save_dir) / f"{args.model}_{tgt}_k{k}_s{seed}"
                    model.save_pretrained(d)
                    (d / "lrlc.json").write_text(json.dumps({"model": args.model, "dataset": args.dataset,
                                                             "source": tgt, "labels": corpus.labels,
                                                             "train_labels": sorted(allowed), "shots": k,
                                                             "max_length": args.max_length}, indent=2))


def cmd_baseline(args) -> None:
    from lrlc.baseline import run_tfidf

    corpus = Corpus(args)
    for tgt in args.targets:
        full_train = corpus.get(tgt, "train")
        test_full = corpus.get(tgt, "test")
        for k in parse_shots(args.shots):
            for seed in args.seeds:
                train_split = full_train if k == "all" else sample_few_shot(full_train, k, seed)
                allowed = train_split.present_labels & test_full.present_labels
                test, dropped = restrict_to_labels(test_full, allowed)
                test = subsample(test, args.max_test, 0)
                res = run_tfidf(train_split, test, allowed, seed)
                log_result({"method": "tfidf-lr", "model": "tfidf-char", "source": None, "target": tgt,
                            "shots": k, "seed": seed, **res, "n_train": len(train_split),
                            "dropped_unseen_label": dropped, "n_classes": len(allowed)})


def cmd_report(args) -> None:
    from lrlc.report import make_report

    make_report(Path(args.results), Path(args.out))


# --------------------------------------------------------------------------- CLI
def lora_from(args):
    from lrlc.modeling import LoraSettings

    return LoraSettings(r=args.lora_r, alpha=args.lora_alpha, dropout=args.lora_dropout,
                        target_modules=tuple(args.lora_targets))


def add_common(p: argparse.ArgumentParser, train_defaults: dict) -> None:
    g = p.add_argument_group("data")
    g.add_argument("--dataset", choices=DATASETS, default="masakhanews",
                   help="masakhanews (16 African langs) | kinnews (kin, kir) | dikgang (tsn, DSFSI) | "
                        "sib200 (205 langs, FLORES codes e.g. kin_Latn; groups @africa @arabic) | "
                        "injongo (16 African langs, short-message intents; group @africa) | csv")
    g.add_argument("--csv-dir", help="folder with <lang>_train.csv / <lang>_test.csv (for --dataset csv)")
    g.add_argument("--text-col", default="text")
    g.add_argument("--label-col", default="label")
    g.add_argument("--labels", nargs="+", help="label set for CSV data (default: inferred)")
    g.add_argument("--max-train", type=int, help="cap the number of training examples (CPU budget)")
    g.add_argument("--max-test", type=int, help="cap the number of test examples (CPU budget)")


def add_model(p: argparse.ArgumentParser, train_defaults: dict) -> None:
    g = p.add_argument_group("model / LoRA")
    g.add_argument("--model", default="afriberta",
                   help="xlmr | xlmr-large | afriberta-small | afriberta | afriberta-large | any HF model id")
    g.add_argument("--lora-r", type=int, default=8)
    g.add_argument("--lora-alpha", type=int, default=16)
    g.add_argument("--lora-dropout", type=float, default=0.1)
    g.add_argument("--lora-targets", nargs="+", default=["query", "value"])
    t = p.add_argument_group("training")
    t.add_argument("--epochs", type=int, default=train_defaults["epochs"])
    t.add_argument("--batch-size", type=int, default=train_defaults["batch_size"])
    t.add_argument("--lr", type=float, default=train_defaults["lr"])
    t.add_argument("--max-length", type=int, default=128)
    t.add_argument("--min-steps", type=int, default=train_defaults.get("min_steps", 0))
    t.add_argument("--max-steps", type=int)
    p.add_argument("--save-dir", help="where to save adapter(s)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    z = sub.add_parser("zero-shot", help="train on a source language, test on unseen target languages")
    z.add_argument("--source", required=True)
    z.add_argument("--targets", nargs="+", required=True)
    z.add_argument("--seed", type=int, default=42)
    add_common(z, {})
    add_model(z, {"epochs": 3, "batch_size": 16, "lr": 5e-4})
    z.set_defaults(func=cmd_zero_shot)

    f = sub.add_parser("few-shot", help="train on k examples per class of the target language")
    f.add_argument("--targets", nargs="+", required=True)
    f.add_argument("--shots", nargs="+", default=["5", "10", "20", "50"], help="k per class; 'all' = full train set")
    f.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    f.add_argument("--init-adapter", help="adapter from a zero-shot run to continue from (zero+few)")
    add_common(f, {})
    add_model(f, {"epochs": 10, "batch_size": 8, "lr": 1e-3, "min_steps": 60})
    f.set_defaults(func=cmd_few_shot)

    b = sub.add_parser("baseline", help="TF-IDF + logistic regression on the same few-shot samples")
    b.add_argument("--targets", nargs="+", required=True)
    b.add_argument("--shots", nargs="+", default=["5", "10", "20", "50", "all"])
    b.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    add_common(b, {})
    b.set_defaults(func=cmd_baseline)

    r = sub.add_parser("report", help="summarise results.jsonl into tables and plots")
    r.add_argument("--results", default=str(RESULTS))
    r.add_argument("--out", default=str(ROOT / "results"))
    r.set_defaults(func=cmd_report)

    args = ap.parse_args()
    global DATASET
    if hasattr(args, "dataset"):
        DATASET = args.dataset
        if getattr(args, "targets", None):
            args.targets = expand_langs(args.dataset, args.targets)
    args.func(args)


if __name__ == "__main__":
    main()
