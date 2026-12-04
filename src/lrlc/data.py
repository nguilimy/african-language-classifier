"""Data loading and few-shot sampling.

Two sources are supported:

* ``masakhanews`` – MasakhaNEWS (Adelani et al., 2023): news topic classification
  in 16 African languages, loaded from the Hugging Face Hub.
* ``csv`` – any local CSV (e.g. an SMS spam / topic corpus) with a text column
  and a label column.

All MasakhaNEWS languages are mapped onto one shared label space
(``MASAKHANEWS_LABELS``) so that an adapter trained on one language can be
evaluated on another. Languages do not all have every label (English has no
``religion``, Amharic has only four topics), which is handled at evaluation
time; see :func:`restrict_to_labels`.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Sequence

import pandas as pd

MASAKHANEWS_LABELS = [
    "business",
    "entertainment",
    "health",
    "politics",
    "religion",
    "sports",
    "technology",
]

# ISO 639-3 codes available in MasakhaNEWS.
MASAKHANEWS_LANGS = {
    "amh": "Amharic", "eng": "English", "fra": "French", "hau": "Hausa",
    "ibo": "Igbo", "lin": "Lingala", "lug": "Luganda", "orm": "Afaan Oromoo",
    "pcm": "Nigerian Pidgin", "run": "Kirundi", "sna": "chiShona",
    "som": "Somali", "swa": "Kiswahili", "tir": "Tigrinya", "xho": "isiXhosa",
    "yor": "Yoruba",
}


# KINNEWS / KIRNEWS (Niyongabo et al., 2020): Kinyarwanda and Kirundi news, one
# shared 14-class scheme. Names verified against the `en_label` column of the
# original raw release (index = label id).
KINNEWS_LABELS = [
    "politics", "sport", "economy", "health", "entertainment", "history", "technology",
    "tourism", "culture", "fashion", "religion", "environment", "education", "relationship",
]
KINNEWS_LANGS = {"kin": ("kinnews_raw", "Kinyarwanda"), "kir": ("kirnews_raw", "Kirundi")}
_KINNEWS_PARQUET = "hf://datasets/andreniyongabo/kinnews_kirnews@refs%2Fconvert%2Fparquet/{cfg}/{split}/0000.parquet"

# Daily News - Dikgang (DSFSI, University of Pretoria): Setswana news, 10 IPTC topics.
DIKGANG_LABELS = [
    "arts_culture_entertainment_and_media", "crime_law_and_justice", "disaster_accident_and_emergency_incident",
    "economy_business_and_finance", "education", "environment", "health", "politics", "religion_and_belief",
    "society",
]

# SIB-200 (Adelani et al., 2024): 7-topic classification of FLORES-200 sentences,
# the same 1,004 sentences in 205 languages. Codes are FLORES codes (lang_Script).
SIB200_LABELS = ["entertainment", "geography", "health", "politics", "science/technology", "sports", "travel"]
SIB200_AFRICA = [
    "afr_Latn", "aka_Latn", "amh_Ethi", "bam_Latn", "bem_Latn", "cjk_Latn", "dik_Latn", "dyu_Latn",
    "ewe_Latn", "fon_Latn", "fuv_Latn", "gaz_Latn", "hau_Latn", "ibo_Latn", "kab_Latn", "kam_Latn",
    "kbp_Latn", "kea_Latn", "kik_Latn", "kin_Latn", "kmb_Latn", "knc_Arab", "knc_Latn", "kon_Latn",
    "lin_Latn", "lua_Latn", "lug_Latn", "luo_Latn", "mos_Latn", "nso_Latn", "nus_Latn", "nya_Latn",
    "plt_Latn", "run_Latn", "sag_Latn", "sna_Latn", "som_Latn", "sot_Latn", "ssw_Latn", "swh_Latn",
    "taq_Latn", "taq_Tfng", "tir_Ethi", "tsn_Latn", "tso_Latn", "tum_Latn", "twi_Latn", "tzm_Tfng",
    "umb_Latn", "wol_Latn", "xho_Latn", "yor_Latn", "zul_Latn",
    # Arabic varieties spoken in Africa
    "ary_Arab", "arz_Arab", "aeb_Arab",
]
SIB200_ARABIC = [
    "arb_Arab",  # Modern Standard Arabic
    "arb_Latn",  # MSA, romanised
    "ary_Arab",  # Moroccan
    "arz_Arab",  # Egyptian
    "aeb_Arab",  # Tunisian
    "ars_Arab",  # Najdi
    "apc_Arab",  # North Levantine
    "ajp_Arab",  # South Levantine
    "acm_Arab",  # Mesopotamian (Iraqi)
    "acq_Arab",  # Ta'izzi-Adeni
]

# InjongoIntent (Yu et al., 2025): intent detection on short user messages
# (banking, travel, food, home, utility), 16 African languages + English.
INJONGO_LABELS = [
    "alarm", "balance", "bill_balance", "book_flight", "book_hotel", "calendar_update", "cancel_reservation",
    "car_rental", "confirm_reservation", "cook_time", "exchange_rate", "food_last", "freeze_account",
    "ingredients_list", "interest_rate", "international_visa", "make_call", "meal_suggestion", "min_payment",
    "pay_bill", "pin_change", "play_music", "plug_type", "recipe", "restaurant_reservation",
    "restaurant_reviews", "restaurant_suggestion", "share_location", "shopping_list_update",
    "spending_history", "text", "time", "timezone", "transactions", "transfer", "translate",
    "travel_notification", "travel_suggestion", "update_playlist", "weather",
]
INJONGO_LANGS = ["amh", "eng", "ewe", "hau", "ibo", "kin", "lin", "lug", "orm", "sna", "sot", "swa", "twi",
                 "wol", "xho", "yor", "zul"]

# Named groups usable as targets on the command line, e.g. --targets @africa @arabic
LANG_GROUPS = {
    "sib200": {"africa": SIB200_AFRICA, "arabic": SIB200_ARABIC,
               "africa+arabic": list(dict.fromkeys(SIB200_AFRICA + SIB200_ARABIC))},
    "injongo": {"africa": [l for l in INJONGO_LANGS if l != "eng"]},
    "masakhanews": {"africa": [l for l in MASAKHANEWS_LANGS if l not in ("eng", "fra")]},
}

DATASETS = ("masakhanews", "kinnews", "dikgang", "sib200", "injongo", "csv")


def expand_langs(dataset: str, langs: list[str]) -> list[str]:
    out: list[str] = []
    for l in langs:
        if l.startswith("@"):
            groups = LANG_GROUPS.get(dataset, {})
            if l[1:] not in groups:
                raise ValueError(f"unknown group {l} for {dataset}; available: {sorted(groups)}")
            out.extend(groups[l[1:]])
        else:
            out.append(l)
    return list(dict.fromkeys(out))


@dataclass
class Split:
    texts: list[str]
    labels: list[int]          # indices into the label list
    label_names: list[str]     # the shared label list

    def __len__(self) -> int:
        return len(self.texts)

    @property
    def present_labels(self) -> set[int]:
        return set(self.labels)


def _join(headline: str | None, text: str | None, max_chars: int) -> str:
    headline = (headline or "").strip()
    text = (text or "").strip()
    joined = f"{headline}. {text}" if headline else text
    # Truncating characters before tokenising keeps CPU tokenisation fast;
    # the tokenizer truncates to max_length tokens anyway.
    return joined[:max_chars]


def load_masakhanews(lang: str, split: str, max_chars: int = 2000) -> Split:
    from datasets import load_dataset

    if lang not in MASAKHANEWS_LANGS:
        raise ValueError(f"Unknown MasakhaNEWS language {lang!r}; choose from {sorted(MASAKHANEWS_LANGS)}")
    ds = load_dataset("masakhane/masakhanews", lang, split=split)
    texts = [_join(h, t, max_chars) for h, t in zip(ds["headline"], ds["text"])]
    labels = [MASAKHANEWS_LABELS.index(c) for c in ds["category"]]
    return Split(texts, labels, list(MASAKHANEWS_LABELS))


def load_kinnews(lang: str, split: str, max_chars: int = 2000) -> Split:
    """Kinyarwanda (``kin``) or Kirundi (``kir``) news; splits: train, test."""
    from datasets import load_dataset

    if lang not in KINNEWS_LANGS:
        raise ValueError(f"KINNEWS languages are {sorted(KINNEWS_LANGS)}, not {lang!r}")
    if split not in ("train", "test"):
        raise ValueError("KINNEWS has only train and test splits")
    cfg = KINNEWS_LANGS[lang][0]
    ds = load_dataset("parquet", data_files={split: _KINNEWS_PARQUET.format(cfg=cfg, split=split)}, split=split)
    texts = [_join(h, t, max_chars) for h, t in zip(ds["title"], ds["content"])]
    return Split(texts, [int(y) for y in ds["label"]], list(KINNEWS_LABELS))


def load_dikgang(lang: str, split: str, max_chars: int = 2000) -> Split:
    """Setswana (``tsn``) news from DSFSI; splits: train, validation, test."""
    from datasets import load_dataset

    if lang != "tsn":
        raise ValueError("Dikgang is Setswana only: use --targets tsn")
    ds = load_dataset("dsfsi/daily-news-dikgang", split=split)
    texts = [_join(h, t, max_chars) for h, t in zip(ds["title"], ds["text"])]
    return Split(texts, [DIKGANG_LABELS.index(c) for c in ds["orig_label"]], list(DIKGANG_LABELS))


def load_sib200(lang: str, split: str, max_chars: int = 2000) -> Split:
    """SIB-200 topic classification; ``lang`` is a FLORES code such as kin_Latn or arb_Arab."""
    from datasets import load_dataset

    ds = load_dataset("Davlan/sib200", lang, split=split)
    return Split([t[:max_chars] for t in ds["text"]], [SIB200_LABELS.index(c) for c in ds["category"]],
                 list(SIB200_LABELS))


def load_injongo(lang: str, split: str, max_chars: int = 2000) -> Split:
    """InjongoIntent short-message intent classification (English has no validation split)."""
    from datasets import load_dataset

    if lang not in INJONGO_LANGS:
        raise ValueError(f"InjongoIntent languages are {INJONGO_LANGS}, not {lang!r}")
    ds = load_dataset("masakhane/InjongoIntent", lang, split=split)
    return Split([t.strip()[:max_chars] for t in ds["text"]], [INJONGO_LABELS.index(c) for c in ds["intent"]],
                 list(INJONGO_LABELS))


def dataset_labels(dataset: str) -> list[str] | None:
    return {"masakhanews": MASAKHANEWS_LABELS, "kinnews": KINNEWS_LABELS, "dikgang": DIKGANG_LABELS,
            "sib200": SIB200_LABELS, "injongo": INJONGO_LABELS}.get(dataset)


def load_hub(dataset: str, lang: str, split: str) -> Split:
    loaders = {"masakhanews": load_masakhanews, "kinnews": load_kinnews, "dikgang": load_dikgang,
               "sib200": load_sib200, "injongo": load_injongo}
    return loaders[dataset](lang, split)


def load_csv(path: str, text_col: str, label_col: str, label_names: Sequence[str] | None = None,
             max_chars: int = 2000) -> Split:
    df = pd.read_csv(path)
    df = df.dropna(subset=[text_col, label_col])
    raw = df[label_col].astype(str).str.strip().tolist()
    names = list(label_names) if label_names else sorted(set(raw))
    unknown = set(raw) - set(names)
    if unknown:
        raise ValueError(f"{path}: labels {sorted(unknown)} not in label set {names}")
    texts = [str(t)[:max_chars] for t in df[text_col]]
    return Split(texts, [names.index(r) for r in raw], names)


def load_split(dataset: str, split: str, *, lang: str | None = None, csv_path: str | None = None,
               text_col: str = "text", label_col: str = "label",
               label_names: Sequence[str] | None = None) -> Split:
    if dataset == "masakhanews":
        if lang is None:
            raise ValueError("--lang is required for masakhanews")
        return load_masakhanews(lang, split)
    if dataset == "csv":
        if csv_path is None:
            raise ValueError(f"a CSV path is required for the {split} split")
        return load_csv(csv_path, text_col, label_col, label_names)
    raise ValueError(f"unknown dataset {dataset!r}")


def sample_few_shot(split: Split, k: int, seed: int) -> Split:
    """Draw ``k`` examples per class (all of them if a class has fewer than ``k``)."""
    rng = random.Random(seed)
    by_label: dict[int, list[int]] = {}
    for i, y in enumerate(split.labels):
        by_label.setdefault(y, []).append(i)
    chosen: list[int] = []
    for y in sorted(by_label):
        idx = by_label[y]
        chosen.extend(rng.sample(idx, min(k, len(idx))))
    rng.shuffle(chosen)
    return Split([split.texts[i] for i in chosen], [split.labels[i] for i in chosen], split.label_names)


def subsample(split: Split, n: int | None, seed: int) -> Split:
    """Stratified-ish random subsample, used to cap train/test size for CPU runs."""
    if n is None or n >= len(split):
        return split
    rng = random.Random(seed)
    idx = sorted(rng.sample(range(len(split)), n))
    return Split([split.texts[i] for i in idx], [split.labels[i] for i in idx], split.label_names)


def restrict_to_labels(split: Split, allowed: set[int]) -> tuple[Split, int]:
    """Keep only examples whose gold label is in ``allowed``.

    In cross-lingual transfer the source language may lack a class the target
    has (e.g. English has no ``religion``). A classifier cannot predict a class
    it never saw, so those test examples are dropped and the count is reported.
    """
    keep = [i for i, y in enumerate(split.labels) if y in allowed]
    dropped = len(split) - len(keep)
    return Split([split.texts[i] for i in keep], [split.labels[i] for i in keep], split.label_names), dropped
