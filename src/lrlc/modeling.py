"""Model construction: a multilingual encoder with a LoRA adapter and a classification head."""
from __future__ import annotations

from dataclasses import dataclass

import torch
from peft import LoraConfig, PeftModel, TaskType, get_peft_model
from transformers import AutoModelForSequenceClassification, AutoTokenizer

# Short names for the encoders used in the experiments.
MODELS = {
    "xlmr": "FacebookAI/xlm-roberta-base",          # 270M, 100 languages (incl. hau, swa, amh, som, orm, xho)
    "xlmr-large": "FacebookAI/xlm-roberta-large",   # 550M, slow on CPU
    "afriberta-small": "castorini/afriberta_small",  # 97M, 4 layers, 11 African languages
    "afriberta": "castorini/afriberta_base",         # 111M, 8 layers
    "afriberta-large": "castorini/afriberta_large",  # 126M, 10 layers
    "puoberta": "dsfsi/PuoBERTa",                   # 83M, 6 layers, Setswana only (DSFSI)
    "tiny": "hf-internal-testing/tiny-random-XLMRobertaModel",  # for smoke tests only
}


def resolve_model(name: str) -> str:
    return MODELS.get(name, name)


@dataclass
class LoraSettings:
    r: int = 8
    alpha: int = 16
    dropout: float = 0.1
    target_modules: tuple[str, ...] = ("query", "value")


def build_model(model_name: str, num_labels: int, lora: LoraSettings, init_adapter: str | None = None):
    """Load the encoder, freeze it, and attach a LoRA adapter.

    The classification head is trained in full (PEFT's SEQ_CLS task type puts
    it in ``modules_to_save``). With ``init_adapter`` an adapter trained earlier
    (e.g. on a source language) is loaded and kept trainable, so it can be
    adapted further on target-language examples.
    """
    path = resolve_model(model_name)
    tokenizer = AutoTokenizer.from_pretrained(path)
    base = AutoModelForSequenceClassification.from_pretrained(path, num_labels=num_labels)
    if base.config.pad_token_id is None:
        base.config.pad_token_id = tokenizer.pad_token_id

    if init_adapter:
        model = PeftModel.from_pretrained(base, init_adapter, is_trainable=True)
    else:
        cfg = LoraConfig(
            task_type=TaskType.SEQ_CLS,
            r=lora.r,
            lora_alpha=lora.alpha,
            lora_dropout=lora.dropout,
            target_modules=list(lora.target_modules),
        )
        model = get_peft_model(base, cfg)
    return model, tokenizer


def count_parameters(model: torch.nn.Module) -> tuple[int, int]:
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    return trainable, total


def load_for_inference(adapter_dir: str, model_name: str, num_labels: int):
    from huggingface_hub.utils import logging as hub_logging
    from transformers.utils import logging as hf_logging

    # The base checkpoint has no classifier, so transformers reports it as "MISSING / newly initialized".
    # That is expected: the trained classifier comes from the adapter loaded right after, so hide the
    # report (and the anonymous-download notice) instead of alarming users of the web app and API.
    hf_logging.set_verbosity_error()
    hub_logging.set_verbosity_error()
    path = resolve_model(model_name)
    tokenizer = AutoTokenizer.from_pretrained(path)
    base = AutoModelForSequenceClassification.from_pretrained(path, num_labels=num_labels)
    model = PeftModel.from_pretrained(base, adapter_dir)
    missing = [n for n in ("classifier",) if not any(n in k for k, _ in model.named_parameters())]
    if missing:
        raise RuntimeError(f"Adapter {adapter_dir} has no trained {missing[0]} weights")
    model.eval()
    return model, tokenizer
