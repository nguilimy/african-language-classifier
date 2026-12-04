"""Training and evaluation loop for LoRA-adapted classifiers (plain PyTorch, CPU or GPU)."""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

import numpy as np
import torch
from sklearn.metrics import accuracy_score, f1_score
from torch.utils.data import DataLoader
from transformers import get_linear_schedule_with_warmup

from .data import Split


@dataclass
class TrainSettings:
    epochs: int = 3
    batch_size: int = 16
    lr: float = 5e-4
    weight_decay: float = 0.01
    warmup_ratio: float = 0.1
    max_length: int = 128
    min_steps: int = 0          # few-shot: train for at least this many steps
    max_steps: int | None = None
    seed: int = 42


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _batches(split: Split, tokenizer, max_length: int, batch_size: int, shuffle: bool, seed: int):
    order = list(range(len(split)))

    def collate(idx):
        enc = tokenizer([split.texts[i] for i in idx], truncation=True, max_length=max_length,
                        padding=True, return_tensors="pt")
        enc["labels"] = torch.tensor([split.labels[i] for i in idx])
        return enc

    g = torch.Generator().manual_seed(seed)
    return DataLoader(order, batch_size=batch_size, shuffle=shuffle, collate_fn=collate, generator=g)


def train(model, tokenizer, train_split: Split, cfg: TrainSettings, log_every: int = 20) -> dict:
    set_seed(cfg.seed)
    dev = device()
    model.to(dev)
    loader = _batches(train_split, tokenizer, cfg.max_length, cfg.batch_size, True, cfg.seed)

    steps_per_epoch = len(loader)
    epochs = cfg.epochs
    if cfg.min_steps and steps_per_epoch * epochs < cfg.min_steps:
        epochs = math.ceil(cfg.min_steps / steps_per_epoch)
    total = steps_per_epoch * epochs
    if cfg.max_steps:
        total = min(total, cfg.max_steps)

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = get_linear_schedule_with_warmup(opt, int(cfg.warmup_ratio * total), total)

    model.train()
    step, t0, running = 0, time.time(), 0.0
    for _ in range(epochs):
        for batch in loader:
            batch = {k: v.to(dev) for k, v in batch.items()}
            loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            running += loss.item()
            if step % log_every == 0 or step == total:
                print(f"  step {step}/{total}  loss {running / min(log_every, step % log_every or log_every):.4f}"
                      f"  ({time.time() - t0:.0f}s)", flush=True)
                running = 0.0
            if step >= total:
                break
        if step >= total:
            break
    return {"steps": step, "epochs_run": epochs, "train_seconds": round(time.time() - t0, 1)}


@torch.no_grad()
def predict_logits(model, tokenizer, texts: list[str], max_length: int = 128, batch_size: int = 32) -> np.ndarray:
    dev = device()
    model.to(dev)
    model.eval()
    out = []
    for i in range(0, len(texts), batch_size):
        enc = tokenizer(texts[i:i + batch_size], truncation=True, max_length=max_length,
                        padding=True, return_tensors="pt").to(dev)
        out.append(model(**enc).logits.float().cpu().numpy())
    return np.concatenate(out) if out else np.zeros((0, model.config.num_labels))


def masked_argmax(logits: np.ndarray, allowed: set[int]) -> np.ndarray:
    """Argmax over the allowed classes only (classes the model was trained on and the target has)."""
    mask = np.full(logits.shape[1], -np.inf)
    mask[list(allowed)] = 0.0
    return (logits + mask).argmax(axis=1)


def evaluate(model, tokenizer, test: Split, allowed: set[int], max_length: int = 128) -> dict:
    logits = predict_logits(model, tokenizer, test.texts, max_length)
    preds = masked_argmax(logits, allowed)
    return score(test.labels, preds, allowed)


def score(gold, preds, allowed: set[int]) -> dict:
    labels = sorted(allowed)
    return {
        "macro_f1": round(100 * f1_score(gold, preds, labels=labels, average="macro", zero_division=0), 2),
        "accuracy": round(100 * accuracy_score(gold, preds), 2),
        "n_test": len(gold),
    }
