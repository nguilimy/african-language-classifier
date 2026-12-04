"""Open-label classification: score a text against ANY labels, including ones no adapter was trained on.

The LoRA adapters can only choose among the labels of the dataset they were trained on
(e.g. MasakhaNEWS has no "crime" label). For anything else - crime, a threat, a joke,
hate speech, or the user's own labels - this module uses zero-shot classification:

    1. the text is translated to English (translate.py, NLLB-200);
    2. a natural-language-inference (NLI) model reads the English text (the "premise") and
       a sentence for each label (the "hypothesis"), e.g. "This text is a threat to hurt someone.",
       and says how likely the hypothesis is to be true.

Each label is scored on its own (0-100 %), so one text can be both "Threat" and "Crime".
Model: MoritzLaurer/deberta-v3-base-zeroshot-v2.0 (184M parameters, trained for exactly this task).
"""
from __future__ import annotations

import threading

ZERO_SHOT_MODEL = "MoritzLaurer/deberta-v3-base-zeroshot-v2.0"

# Default labels: name -> (hypothesis sentence, sensitive?). Sensitive labels get a warning in the interface.
DEFAULT_LABELS: dict[str, tuple[str, bool]] = {
    "Crime / violence": ("This text is about a crime or violence.", True),
    "Threat": ("This text threatens to hurt or kill someone.", True),
    "Hate speech / insult": ("This text insults or attacks people.", True),
    "Sensitive / harmful": ("This text contains harmful or dangerous content.", True),
    "Scam / fraud": ("This message is a scam, fraud or phishing attempt asking for money, a PIN or personal details.", True),
    "Joke / funny": ("This text is a joke or meant to be funny.", False),
    "Politics": ("This text is about politics or government.", False),
    "Business / economy": ("This text is about business, companies, trade or the economy.", False),
    "Sport": ("This text is about sport.", False),
    "Health": ("This text is about health or medicine.", False),
    "Religion": ("This text is about religion.", False),
    "Technology / science": ("This text is about technology or science.", False),
    "Entertainment": ("This text is about music, film or celebrities.", False),
    "Education": ("This text is about school or education.", False),
    "Love / relationships": ("This text is about love, family or relationships.", False),
    "Accident / disaster": ("This text is about an accident or a disaster.", False),
    "Advertisement / promotion": ("This text advertises or promotes a product or offer.", False),
    "Request / question": ("This text asks for something or asks a question.", False),
    "Greeting / small talk": ("This text is a greeting or casual small talk.", False),
}


# The tone of a text is scored separately: exactly one of these applies.
TONE_LABELS = {
    "Positive": "The writer is happy or pleased.",
    "Negative": "The writer is angry, violent, sad or upset.",
    "Neutral": "The writer is only reporting facts.",
}


def hypothesis_for(label: str) -> str:
    """The sentence the model checks for a label. Labels the user types get a generic sentence."""
    if label in DEFAULT_LABELS:
        return DEFAULT_LABELS[label][0]
    return f"This text is about {label}."


def is_sensitive(label: str) -> bool:
    return DEFAULT_LABELS.get(label, ("", False))[1]


class OpenLabelClassifier:
    def __init__(self, model_name: str = ZERO_SHOT_MODEL):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        # The checkpoint is stored in float16; on a CPU float32 is about 7x faster, so convert.
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name, dtype=torch.float32).eval()
        # The model has two outputs: "entailment" (the hypothesis is true) and "not_entailment".
        self.entail = self.model.config.label2id.get("entailment", 0)
        self.lock = threading.Lock()

    def scores(self, english_text: str, labels: list[str]) -> dict[str, float]:
        """Probability (0-1) that each label applies to the text, each label on its own."""
        probs = self._entailment(english_text, [hypothesis_for(l) for l in labels])
        return {label: round(float(p), 4) for label, p in zip(labels, probs)}

    def tone(self, english_text: str) -> dict:
        """Positive, negative or neutral: the three scores are normalised so they add up to 1."""
        raw = self._entailment(english_text, list(TONE_LABELS.values()))
        total = sum(raw) or 1.0
        scores = {name: round(r / total, 4) for name, r in zip(TONE_LABELS, raw)}
        best = max(scores, key=scores.get)
        return {"label": best, "score": scores[best], "scores": scores}

    def _entailment(self, english_text: str, hypotheses: list[str]) -> list[float]:
        import torch

        with self.lock, torch.no_grad():
            batch = self.tokenizer([english_text] * len(hypotheses), hypotheses, return_tensors="pt",
                                   padding=True, truncation="only_first", max_length=320)
            return self.model(**batch).logits.softmax(dim=-1)[:, self.entail].tolist()
