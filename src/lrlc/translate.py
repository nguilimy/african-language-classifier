"""English meaning for any text: detect its language, then translate it.

Step 1 - LanguageDetector
    Character n-grams + Naive Bayes, trained on SIB-200 sentences (the same
    sentences in every language). Fast to train (~1 minute) and easy to explain.
Step 2 - Translator
    Meta's NLLB-200 (distilled, 600M parameters) translates from 200 languages,
    including every African language and Arabic variety in this project, into English.

Both run offline once downloaded. Translations are cached on disk, so a text is
only translated once.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from .catalog import base_code, coverage, dataset_langs, lang_name, nllb_code

ROOT = Path(__file__).resolve().parents[2]
LANGID_PATH = ROOT / "models" / "langid.joblib"
CACHE_PATH = ROOT / "cache" / "translations.jsonl"
NLLB_MODEL = "facebook/nllb-200-distilled-600M"


# --------------------------------------------------------------------------- step 1: which language is it?
class LanguageDetector:
    def __init__(self, path: Path = LANGID_PATH):
        import joblib

        if not path.exists():
            build_language_detector(path)
        self.pipeline = joblib.load(path)

    def detect(self, text: str, top: int = 3) -> list[dict]:
        """Most likely languages, e.g. [{"code": "kin", "name": "Kinyarwanda", "score": 0.93}, ...]."""
        probs = self.pipeline.predict_proba([text])[0]
        order = probs.argsort()[::-1][:top]
        classes = self.pipeline.classes_
        return [{"code": str(classes[i]), "name": lang_name(str(classes[i])), "score": round(float(probs[i]), 4)}
                for i in order]


def build_language_detector(path: Path = LANGID_PATH) -> None:
    """Train the detector on SIB-200 (every language in the project) plus Nigerian Pidgin news."""
    import joblib
    from datasets import load_dataset
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.pipeline import make_pipeline

    texts, langs = [], []
    wanted = {r["base"] for r in coverage()}
    for flores in dataset_langs("sib200"):
        if base_code(flores) not in wanted:
            continue
        for split in ("train", "validation", "test"):
            rows = load_dataset("Davlan/sib200", flores, split=split)["text"]
            texts += rows
            langs += [base_code(flores)] * len(rows)
    pcm = load_dataset("masakhane/masakhanews", "pcm", split="train")
    texts += [h for h in pcm["headline"] if h] + [t[:300] for t in pcm["text"] if t]
    langs += ["pcm"] * (len(texts) - len(langs))

    pipeline = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), sublinear_tf=True, min_df=2),
                             MultinomialNB(alpha=0.01))
    pipeline.fit(texts, langs)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, path)


# --------------------------------------------------------------------------- step 2: what does it mean in English?
class Translator:
    def __init__(self, model_name: str = NLLB_MODEL, max_sentences: int = 4):
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name).eval()
        self.model.generation_config.max_length = None  # we set max_new_tokens instead (avoids a warning)
        self.max_sentences = max_sentences  # long news articles: translate the first few sentences only
        self.lock = threading.Lock()        # one translation at a time (the model is not thread-safe)
        self.cache = _load_cache()

    def to_english(self, text: str, lang: str) -> dict:
        """{"english": "...", "partial": True if only the first sentences were translated}."""
        text = text.strip()
        src = nllb_code(lang)
        if not text or src is None:
            return {"english": None, "partial": False}
        if src == "eng_Latn" and base_code(lang) == "eng":
            return {"english": text, "partial": False}

        key = f"{src}|{text}"
        if key not in self.cache:
            sentences = _split_sentences(text)
            english = self._translate(sentences[: self.max_sentences], src)
            self.cache[key] = {"english": " ".join(english), "partial": len(sentences) > self.max_sentences}
            _save_to_cache(key, self.cache[key])
        return self.cache[key]

    def translate(self, text: str, src_lang: str, tgt_lang: str, max_sentences: int = 12) -> dict:
        """Any project language to any other (voice translator). Used only there: to_english() is unchanged.

        {"text": translation, "partial": True if the text was cut to its first `max_sentences` sentences}.
        """
        text = text.strip()
        src, tgt = nllb_code(src_lang), nllb_code(tgt_lang)
        if not text:
            return {"text": "", "partial": False}
        if src is None or tgt is None:
            raise ValueError("NLLB-200 has no code for this language")
        if src == tgt:
            return {"text": text, "partial": False}
        sentences = _split_sentences(text) or [text]
        out = self._translate(sentences[:max_sentences], src, tgt)
        return {"text": " ".join(out), "partial": len(sentences) > max_sentences}

    def _translate(self, sentences: list[str], src: str, tgt: str = "eng_Latn") -> list[str]:
        import torch

        with self.lock, torch.no_grad():
            self.tokenizer.src_lang = src
            batch = self.tokenizer(sentences, return_tensors="pt", padding=True, truncation=True, max_length=200)
            out = self.model.generate(**batch, forced_bos_token_id=self.tokenizer.convert_tokens_to_ids(tgt),
                                      max_new_tokens=160, num_beams=2)
        return self.tokenizer.batch_decode(out, skip_special_tokens=True)


def _split_sentences(text: str) -> list[str]:
    """Split on . ! ? and the Ge'ez full stop (Amharic, Tigrinya)."""
    parts = re.split(r"(?<=[.!?።])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def _load_cache() -> dict:
    if not CACHE_PATH.exists():
        return {}
    cache = {}
    for line in CACHE_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            cache[row["key"]] = row["value"]
    return cache


def _save_to_cache(key: str, value: dict) -> None:
    """Keep a translation on disk for the next start. Best effort: a folder that cannot be written (e.g. a read-only
    container) must never cost the user the translation itself, which is already in memory."""
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with CACHE_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"translation cache not saved: {e}", flush=True)
