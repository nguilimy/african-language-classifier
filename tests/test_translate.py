"""Translator: the English meaning must survive a cache folder that cannot be written (as in the deployed container)."""
import threading

import lrlc.translate as translate


def make_translator(monkeypatch, tmp_path):
    """A Translator without the NLLB model: _translate is replaced, the cache points at a path that cannot be created."""
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("")                                   # a file where the cache folder should be: mkdir fails
    monkeypatch.setattr(translate, "CACHE_PATH", blocker / "translations.jsonl")
    t = translate.Translator.__new__(translate.Translator)
    t.max_sentences, t.lock, t.cache = 4, threading.Lock(), {}
    t.calls = 0

    def fake(sentences, src, tgt="eng_Latn"):
        t.calls += 1
        return [f"EN({s})" for s in sentences]

    t._translate = fake
    return t


def test_meaning_returned_even_if_cache_cannot_be_saved(monkeypatch, tmp_path):
    t = make_translator(monkeypatch, tmp_path)
    out = t.to_english("Watoto wanacheza mpira shuleni leo", "swa")
    assert out == {"english": "EN(Watoto wanacheza mpira shuleni leo)", "partial": False}


def test_memory_cache_still_used(monkeypatch, tmp_path):
    t = make_translator(monkeypatch, tmp_path)
    t.to_english("Habari za asubuhi", "swa")
    t.to_english("Habari za asubuhi", "swa")
    assert t.calls == 1
