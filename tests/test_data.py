import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lrlc.data import Split, restrict_to_labels, sample_few_shot  # noqa: E402
from lrlc.train import masked_argmax, score  # noqa: E402


def make_split():
    labels = [0] * 10 + [1] * 10 + [2] * 3
    return Split([f"t{i}" for i in range(len(labels))], labels, ["a", "b", "c"])


def test_few_shot_is_balanced_and_capped():
    s = sample_few_shot(make_split(), k=5, seed=0)
    counts = {y: s.labels.count(y) for y in set(s.labels)}
    assert counts == {0: 5, 1: 5, 2: 3}  # class 2 has only 3 examples


def test_few_shot_is_reproducible_and_seed_dependent():
    a = sample_few_shot(make_split(), 5, seed=1).texts
    assert a == sample_few_shot(make_split(), 5, seed=1).texts
    assert a != sample_few_shot(make_split(), 5, seed=2).texts


def test_restrict_drops_unseen_labels():
    s, dropped = restrict_to_labels(make_split(), {0, 1})
    assert dropped == 3 and set(s.labels) == {0, 1}


def test_masked_argmax_ignores_disallowed_classes():
    logits = np.array([[0.1, 0.2, 5.0], [3.0, 0.0, 9.0]])
    assert masked_argmax(logits, {0, 1}).tolist() == [1, 0]


def test_score_macro_f1():
    r = score([0, 0, 1, 1], np.array([0, 0, 1, 0]), {0, 1})
    assert r["accuracy"] == 75.0 and 70 < r["macro_f1"] < 75
