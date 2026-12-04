"""Non-neural baseline: character n-gram TF-IDF + logistic regression.

Character n-grams need no tokenizer for the language, which makes this a strong,
cheap reference point for low-resource text classification.
"""
from __future__ import annotations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .data import Split
from .train import masked_argmax, score


def run_tfidf(train: Split, test: Split, allowed: set[int], seed: int = 42) -> dict:
    clf = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=1, max_features=200_000),
        LogisticRegression(max_iter=2000, C=10.0, random_state=seed),
    )
    clf.fit(train.texts, train.labels)
    proba = clf.predict_proba(test.texts)
    # Spread the per-class columns into the full label space before masking.
    full = np.full((len(test), len(test.label_names)), -np.inf)
    full[:, clf.classes_] = np.log(proba + 1e-12)
    preds = masked_argmax(full, allowed & set(clf.classes_.tolist()))
    return score(test.labels, preds, allowed)
