"""One place that turns a saved adapter into predictions.

The CLI (scripts/predict.py) and the web app (webapp/server.py) both use
:class:`Classifier`, so they give identical answers.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .data import dataset_labels
from .modeling import load_for_inference
from .train import predict_logits


@dataclass
class AdapterInfo:
    path: Path
    model: str
    labels: list[str]
    train_labels: list[int]
    max_length: int = 128
    dataset: str | None = None
    source: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def active_labels(self) -> list[str]:
        """Labels the adapter can actually predict (the ones it was trained on)."""
        return [self.labels[i] for i in self.train_labels]


def read_adapter(path: str | Path) -> AdapterInfo:
    path = Path(path)
    meta = json.loads((path / "lrlc.json").read_text(encoding="utf-8"))
    dataset = meta.get("dataset")
    if dataset is None:  # adapters saved before the dataset was recorded: infer from the label set
        for name in ("masakhanews", "kinnews", "dikgang", "sib200", "injongo"):
            if dataset_labels(name) == meta["labels"]:
                dataset = name
                break
    source = meta.get("source")
    if source is None:  # older adapters: folder is named <model>_<source>_s<seed>
        stem = path.name
        if stem.startswith(meta["model"] + "_") and "_s" in stem:
            source = stem[len(meta["model"]) + 1:].rsplit("_s", 1)[0] or None
    known = {"model", "labels", "train_labels", "max_length", "dataset", "source"}
    return AdapterInfo(path=path, model=meta["model"], labels=meta["labels"], train_labels=meta["train_labels"],
                       max_length=meta.get("max_length", 128), dataset=dataset, source=source,
                       extra={k: v for k, v in meta.items() if k not in known})


def list_adapters(root: str | Path) -> list[AdapterInfo]:
    root = Path(root)
    if not root.exists():
        return []
    found = [read_adapter(p.parent) for p in sorted(root.glob("*/lrlc.json"))]
    return sorted(found, key=lambda a: a.name)


class Classifier:
    def __init__(self, adapter_dir: str | Path):
        self.info = read_adapter(adapter_dir)
        self.model, self.tokenizer = load_for_inference(str(self.info.path), self.info.model, len(self.info.labels))

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        """Probabilities over ``info.active_labels`` (softmax over the classes the adapter was trained on)."""
        logits = predict_logits(self.model, self.tokenizer, texts, self.info.max_length)
        logits = logits[:, self.info.train_labels]
        logits = logits - logits.max(axis=1, keepdims=True)
        p = np.exp(logits)
        return p / p.sum(axis=1, keepdims=True)

    def predict(self, texts: list[str], top_k: int = 1) -> list[list[tuple[str, float]]]:
        probs = self.predict_proba(texts)
        labels = self.info.active_labels
        out = []
        for row in probs:
            order = np.argsort(-row)[:top_k]
            out.append([(labels[i], float(row[i])) for i in order])
        return out
