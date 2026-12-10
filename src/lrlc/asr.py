"""Multilingual speech recognition for the voice translator, with Meta's MMS models.

    audio -> which language is spoken?  facebook/mms-lid-1024, restricted to the project's languages
          -> what was said?             facebook/mms-1b-all + that language's adapter (writes the language's own script)

Both are 1-billion-parameter wav2vec 2.0 models (about 3.9 GB each in float32). To fit next to the classification
models on an 8 GB server, the large linear layers keep their weights in 8 bits (one scale per output row, see
`Int8Linear`) and are expanded to float32 one layer at a time while computing: about 1 GB each, same transcripts in
our tests (docs/VOICE.md). (PyTorch's own dynamic int8 quantisation keeps two copies of every weight, so it saved
nothing, and it is deprecated.) `prepare()` builds these files once (the Docker image does it at build time) in
models/voice/, separate from the classification models.

MMS switches language by swapping a small adapter (about 2 MB) and its output layer. transformers' own
load_adapter() expects plain layers everywhere, so `_use_language()` copies the adapter weights itself; the adapter
layers and the output layer are left in float32 for that reason.

Licence: the MMS models are CC-BY-NC 4.0 (non-commercial use).
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
import torch

from .voice_langs import MMS_ASR, MMS_LID, project_code

ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = ROOT / "models" / "voice"
ASR_MODEL = "facebook/mms-1b-all"
LID_MODEL = "facebook/mms-lid-1024"
RATE = 16_000
UNCERTAIN = 0.5            # below this the detected language is reported as uncertain


class Int8Linear(torch.nn.Module):
    """A Linear layer whose weight is stored in int8 with one float scale per output row."""

    def __init__(self, linear: torch.nn.Linear):
        super().__init__()
        w = linear.weight.detach().float()
        scale = w.abs().amax(dim=1).clamp(min=1e-8) / 127
        self.register_buffer("weight", torch.round(w / scale[:, None]).to(torch.int8))
        self.register_buffer("scale", scale)
        self.bias = None if linear.bias is None else torch.nn.Parameter(linear.bias.detach().float(), requires_grad=False)
        self.in_features, self.out_features = linear.in_features, linear.out_features

    def forward(self, x):
        # x @ (q * s)ᵀ = (x @ qᵀ) * s: converting q is one cheap pass, and the scale goes on the smaller output.
        y = torch.nn.functional.linear(x, self.weight.float())
        return torch.addcmul(self.bias, y, self.scale) if self.bias is not None else y * self.scale


def _quantize(model, skip=lambda name: False):
    """Replace every large Linear (except those `skip` names) by an Int8Linear; also make the model picklable."""
    from torch.nn.utils import parametrize

    # The positional convolution uses weight normalisation (a parametrisation), which torch.save cannot pickle:
    # fold it into a plain weight first. The layer computes exactly the same thing afterwards.
    for module in model.modules():
        if parametrize.is_parametrized(module):
            for name in list(module.parametrizations):
                parametrize.remove_parametrizations(module, name, leave_parametrized=True)
            module._load_state_dict_pre_hooks.clear()   # weight_norm's hook for old checkpoint names; not picklable
    for name, module in list(model.named_modules()):
        for child_name, child in list(module.named_children()):
            full = f"{name}.{child_name}" if name else child_name
            if isinstance(child, torch.nn.Linear) and child.weight.numel() >= 1_000_000 and not skip(full):
                setattr(module, child_name, Int8Linear(child))
    return model


def prepare(out: Path = VOICE_DIR) -> None:
    """Download both models, quantise them and save them to models/voice/ (run once; the Docker build does it)."""
    import gc

    import torch
    from transformers import AutoFeatureExtractor, AutoProcessor, Wav2Vec2ForCTC, Wav2Vec2ForSequenceClassification

    out.mkdir(parents=True, exist_ok=True)
    if not (out / "lid.pt").exists():
        AutoFeatureExtractor.from_pretrained(LID_MODEL).save_pretrained(out / "lid")
        lid = Wav2Vec2ForSequenceClassification.from_pretrained(LID_MODEL).eval()
        torch.save(_quantize(lid), out / "lid.pt")
        del lid; gc.collect()
    if not (out / "asr.pt").exists():
        AutoProcessor.from_pretrained(ASR_MODEL).save_pretrained(out / "asr")
        asr = Wav2Vec2ForCTC.from_pretrained(ASR_MODEL).eval()
        torch.save(_quantize(asr, skip=lambda n: "adapter_layer" in n or n == "lm_head"), out / "asr.pt")
        del asr; gc.collect()
    # Each language's adapter (a few MB): kept next to the model so the server needs no download to switch language.
    from huggingface_hub import hf_hub_download
    for code in sorted(MMS_ASR):
        if not (out / "adapters" / f"adapter.{code}.safetensors").exists():
            hf_hub_download(ASR_MODEL, f"adapter.{code}.safetensors", local_dir=out / "adapters")


class Recognizer:
    def __init__(self, folder: Path = VOICE_DIR):
        import torch
        from transformers import AutoFeatureExtractor, AutoProcessor

        if not (folder / "asr.pt").exists():
            prepare(folder)
        self.folder = folder
        self.lid_features = AutoFeatureExtractor.from_pretrained(folder / "lid")
        # mmap: the int8 weights are read straight from the file instead of being copied first
        self.lid = torch.load(folder / "lid.pt", weights_only=False, mmap=True).eval()
        self.processor = AutoProcessor.from_pretrained(folder / "asr")
        self.asr = torch.load(folder / "asr.pt", weights_only=False, mmap=True).eval()
        labels = self.lid.config.id2label
        # Only the project's languages compete, so the detector can't answer with an unrelated language.
        self.lid_index = [i for i, code in labels.items() if code in MMS_LID]
        self.lid_codes = [labels[i] for i in self.lid_index]
        self.adapters: dict[str, dict] = {}
        self.current = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ which language?
    def detect(self, samples: np.ndarray, top: int = 3) -> list[dict]:
        """[{"mms": "swh", "code": "swa", "score": 0.93}, ...] among the project's languages."""
        import torch
        x = self.lid_features(samples[: 30 * RATE], sampling_rate=RATE, return_tensors="pt")
        with self.lock, torch.no_grad():
            logits = self.lid(**x).logits[0, self.lid_index]
        probs = torch.softmax(logits, -1)
        best = probs.topk(min(top, len(self.lid_codes)))
        return [{"mms": self.lid_codes[i], "code": project_code(self.lid_codes[i]), "score": round(float(p), 4)}
                for p, i in zip(best.values, best.indices)]

    # ------------------------------------------------------------------ what was said?
    def _use_language(self, mms_code: str) -> None:
        """Swap in a language's adapter and output layer (cached after the first use)."""
        import torch
        from huggingface_hub import hf_hub_download
        from safetensors.torch import load_file

        if self.current == mms_code:
            return
        if mms_code not in self.adapters:
            local = self.folder / "adapters" / f"adapter.{mms_code}.safetensors"
            self.adapters[mms_code] = load_file(local if local.exists()
                                                else hf_hub_download(ASR_MODEL, f"adapter.{mms_code}.safetensors"))
        weights = self.adapters[mms_code]
        head = weights["lm_head.weight"]
        if self.asr.lm_head.out_features != head.shape[0]:
            self.asr.lm_head = torch.nn.Linear(head.shape[1], head.shape[0])
        params = dict(self.asr.named_parameters())
        with torch.no_grad():
            for name, value in weights.items():
                params[name].copy_(value)
        self.processor.tokenizer.set_target_lang(mms_code)
        self.current = mms_code

    def transcribe(self, samples: np.ndarray, mms_code: str) -> str:
        import torch
        if mms_code not in MMS_ASR:
            raise ValueError(f"no MMS speech model for {mms_code}")
        with self.lock:
            self._use_language(mms_code)
            pieces = []
            for start in range(0, len(samples), 30 * RATE):   # 30 s windows keep memory flat on long recordings
                x = self.processor(samples[start: start + 30 * RATE], sampling_rate=RATE, return_tensors="pt")
                with torch.no_grad():
                    ids = self.asr(**x).logits.argmax(-1)[0]
                pieces.append(self.processor.decode(ids))
        return " ".join(p.strip() for p in pieces if p.strip())
