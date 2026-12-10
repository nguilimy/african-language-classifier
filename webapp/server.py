"""Web app backend: a small FastAPI server behind the JavaScript interface in webapp/static/.

    .venv\\Scripts\\python -m uvicorn webapp.server:app --port 8000      (or: .\\start_app.ps1)

The browser loads static/index.html once. After that every screen asks these JSON endpoints:

    GET  /api/overview     languages, datasets, adapters and headline numbers (home page)
    POST /api/classify     topic/intent of texts, their language and their English meaning
    POST /api/translate    English meaning of one text
    POST /api/transcribe   speech (16 kHz WAV body) to text with Whisper; the text is then classified like typed text
    POST /api/evaluate     accuracy of an adapter on real test data in one language
    GET  /api/results      experiment results for one dataset (charts)
    GET  /api/examples     labelled examples from a dataset (data browser)
    GET  /api/train        status of the current training run;  POST starts one, POST /api/train/stop stops it
    GET  /api/health       liveness probe (used by the AWS deploy script)

Voice translator (its own models and endpoints; classification does not depend on them):

    GET  /api/voice/languages   what speech recognition, translation and speech output can do for each language
    POST /api/voice/recognize   speech (16 kHz WAV body) -> spoken language (MMS-LID) + transcript in its own script
    POST /api/voice/translate   text from any project language to any other (NLLB-200)
    POST /api/voice/speak       text -> spoken WAV (MMS-TTS); 404 when no voice exists, so the browser can try its own
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from lrlc.geography import FAMILIES, TO3, country_languages, family_of, language_geo  # noqa: E402
from lrlc.catalog import (  # noqa: E402
    ISLAND_COUNTRIES, DATASET_INFO, SHORT_NAMES, base_code, coverage, dataset_langs, dataset_splits, label_info, lang_name,
    model_name,
)
from lrlc.data import load_hub, restrict_to_labels, subsample  # noqa: E402
from lrlc.inference import Classifier, list_adapters  # noqa: E402

ADAPTERS = ROOT / "adapters"
RESULTS = ROOT / "results" / "results.jsonl"
RUNS = ROOT / "results" / "gui_runs"
STATIC = Path(__file__).resolve().parent / "static"

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the language detector and the translator in the background while the server starts,
    # so the first "Classify" click doesn't wait ~30 s for them.
    def warm_up():
        try:
            get_detector()
            get_translator()
            get_open_labels()
            get_transcriber()   # speech last: typed text is ready first
            get_recognizer()    # voice translator (MMS); its voices load on first use
        except Exception as e:  # noqa: BLE001 - the app still classifies without them
            print(f"warm-up skipped: {e}", flush=True)
    if os.environ.get("WARM_UP", "1") == "1":
        threading.Thread(target=warm_up, daemon=True).start()
    yield


app = FastAPI(title="African language classifier", version="2.0", lifespan=lifespan)


# =========================================================================== loading models (once, then reused)
_classifiers: OrderedDict[str, Classifier] = OrderedDict()
_model_lock = threading.Lock()


def get_classifier(adapter: str) -> Classifier:
    """Load an adapter the first time it is used; keep the two most recent in memory."""
    path = ADAPTERS / adapter
    if not (path / "lrlc.json").exists():
        raise HTTPException(404, f"unknown adapter {adapter}")
    with _model_lock:
        if adapter not in _classifiers:
            _classifiers[adapter] = Classifier(path)
            while len(_classifiers) > 2:
                _classifiers.popitem(last=False)
        _classifiers.move_to_end(adapter)
        return _classifiers[adapter]


_shared: dict = {}
_locks = {name: threading.Lock() for name in ("detector", "translator", "open_labels", "transcriber",
                                              "recognizer", "speaker")}


def _load_once(name: str, factory):
    """Create a big object (model) the first time it is needed; later calls, even simultaneous ones, reuse it."""
    with _locks[name]:  # one lock per model, so classifying never waits for the translator to load
        if name not in _shared:
            _shared[name] = factory()
        return _shared[name]


def get_detector():
    from lrlc.translate import LanguageDetector
    return _load_once("detector", LanguageDetector)


def get_translator():
    from lrlc.translate import Translator
    return _load_once("translator", Translator)


def get_open_labels():
    from lrlc.open_labels import OpenLabelClassifier
    return _load_once("open_labels", OpenLabelClassifier)


def get_transcriber():
    from lrlc.speech import Transcriber
    return _load_once("transcriber", Transcriber)


def get_recognizer():
    from lrlc.asr import Recognizer
    return _load_once("recognizer", Recognizer)


def get_speaker():
    from lrlc.tts import Speaker
    return _load_once("speaker", Speaker)


def english_or_none(text: str, lang: str) -> dict | None:
    """The English meaning, or None if the translation model isn't available (classification still works)."""
    try:
        return get_translator().to_english(text, lang)
    except Exception as e:  # noqa: BLE001 - e.g. no internet the first time and the model isn't downloaded
        print(f"translation unavailable: {e}", flush=True)
        return None


# =========================================================================== results log
def read_results() -> list[dict]:
    if not RESULTS.exists():
        return []
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:
        r["dataset"] = r.get("dataset") or "masakhanews"  # the first runs were all MasakhaNEWS
        r["shots"] = str(r.get("shots"))
    return rows


def best_zero_shot(rows: list[dict]) -> dict[str, dict]:
    """Best zero-shot result per language (any dataset/model)."""
    best: dict[str, dict] = {}
    for r in rows:
        if r.get("method") == "zero-shot":
            b = base_code(r["target"])
            if b not in best or r["macro_f1"] > best[b]["macro_f1"]:
                best[b] = r
    return best


def describe_adapter(a, rows: list[dict]) -> dict:
    scores = {}
    for r in rows:  # zero-shot scores measured with this adapter, newest wins
        if r.get("method") == "zero-shot" and str(r.get("adapter", "")).replace("\\", "/").endswith("/" + a.name):
            scores[r["target"]] = {"lang": r["target"], "name": lang_name(r["target"]), "macro_f1": r["macro_f1"],
                                   "accuracy": r["accuracy"], "n_test": r["n_test"]}
    return {
        "name": a.name, "model": a.model, "model_name": model_name(a.model),
        "dataset": a.dataset, "dataset_name": SHORT_NAMES.get(a.dataset, a.dataset),
        "source": a.source, "source_name": lang_name(a.source),
        "labels": [label_info(l) for l in a.active_labels],
        "languages": [{"code": c, "name": lang_name(c)} for c in dataset_langs(a.dataset)] if a.dataset else [],
        "scores": sorted(scores.values(), key=lambda s: -s["macro_f1"]),
    }


# =========================================================================== endpoints
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "training": ALLOW_TRAINING}


def research_by_language(rows: list[dict]) -> dict[str, dict]:
    """For each language: its best zero-shot result in each dataset, and how many runs tested it."""
    out: dict[str, dict] = {}
    for r in rows:
        b = base_code(r["target"])
        entry = out.setdefault(b, {"runs": 0, "by_dataset": {}})
        entry["runs"] += 1
        if r.get("method") != "zero-shot":
            continue
        best = entry["by_dataset"].get(r["dataset"])
        if best is None or r["macro_f1"] > best["macro_f1"]:
            entry["by_dataset"][r["dataset"]] = {
                "dataset": SHORT_NAMES.get(r["dataset"], r["dataset"]), "macro_f1": round(r["macro_f1"], 1),
                "accuracy": round(r["accuracy"], 1), "model": model_name(r["model"]), "source": lang_name(r.get("source"))}
    return out


def countries(langs: list[dict], rows: list[dict]) -> list[dict]:
    """Every country with its official, national and widely spoken languages (geography.py),
    and the research results for each language."""
    by_base = {l["base"]: l for l in langs}
    research = research_by_language(rows)
    result = []
    for country, spoken in country_languages().items():
        items = []
        for b, entry in spoken.items():
            info = by_base.get(b)
            res = research.get(b, {"runs": 0, "by_dataset": {}})
            scores = sorted(res["by_dataset"].values(), key=lambda x: -x["macro_f1"])
            items.append({"code": b, "family": FAMILIES.get(family_of(b), (None,))[0], "name": lang_name(b), "role": entry["role"], "share": entry["share"],
                          "datasets": [SHORT_NAMES[d] for d in info["codes"]] if info else [],
                          "runs": res["runs"], "results": scores, "best": scores[0]["macro_f1"] if scores else None})
        best = [i["best"] for i in items if i["best"] is not None]
        result.append({"name": country, "languages": items, "island": ISLAND_COUNTRIES.get(country),
                       "n_with_data": sum(1 for i in items if i["datasets"]), "best": max(best) if best else None})
    return result


@app.get("/api/overview")
def overview() -> dict:
    rows = read_results()
    best = best_zero_shot(rows)
    langs = coverage()
    for lang in langs:
        b = best.get(lang["base"])
        lang["best_zero_shot"] = round(b["macro_f1"], 1) if b else None
    adapters = [describe_adapter(a, rows) for a in list_adapters(ADAPTERS)]
    datasets = [{"id": d, "name": SHORT_NAMES[d], "full_name": name, "description": desc,
                 "n_languages": sum(1 for l in langs if d in l["codes"]),
                 "languages": dataset_langs(d), "splits": dataset_splits(d)}
                for d, (name, desc) in DATASET_INFO.items()]
    top = sorted(best.values(), key=lambda r: -r["macro_f1"])[:10]
    return {
        "stats": {"african": sum(l["group"] == "African" for l in langs),
                  "arabic": sum(l["group"] == "Arabic" for l in langs),
                  "datasets": len(DATASET_INFO), "adapters": len(adapters), "runs": len(rows)},
        "languages": langs, "datasets": datasets, "adapters": adapters, "countries": countries(langs, rows),
        "top_zero_shot": [{"language": lang_name(r["target"]), "dataset": SHORT_NAMES.get(r["dataset"], r["dataset"]),
                           "model": model_name(r["model"]), "source": lang_name(r.get("source")),
                           "macro_f1": r["macro_f1"]} for r in top],
    }


class ClassifyRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=200)
    adapter: str
    language: str = "auto"      # "auto" = detect it
    translate: bool = True      # add the English meaning


@app.post("/api/classify")
def classify(req: ClassifyRequest) -> dict:
    texts = [t.strip() for t in req.texts if t.strip()]
    if not texts:
        raise HTTPException(400, "no text")
    clf = get_classifier(req.adapter)
    probs = clf.predict_proba(texts)                       # 1. topic / intent
    labels = [label_info(l) for l in clf.info.active_labels]

    results = []
    for text, row in zip(texts, probs):
        if req.language == "auto":                         # 2. which language?
            guesses = get_detector().detect(text)
            lang = guesses[0]["code"]
        else:
            guesses, lang = [], req.language
        english = None
        if req.translate and len(texts) <= 20:             # 3. English meaning (skip for big batches)
            english = english_or_none(text, lang)
        ranked = sorted(zip(labels, row), key=lambda x: -x[1])
        results.append({
            "text": text,
            "language": {"code": lang, "name": lang_name(lang), "guesses": guesses, "geo": language_geo(lang)},
            "english": english,
            "predictions": [{**info, "score": round(float(p), 4)} for info, p in ranked],
        })
    return {"adapter": req.adapter, "results": results}


class TranslateRequest(BaseModel):
    text: str
    language: str = "auto"


@app.post("/api/translate")
def translate(req: TranslateRequest) -> dict:
    lang = get_detector().detect(req.text)[0]["code"] if req.language == "auto" else req.language
    english = english_or_none(req.text, lang)
    if english is None:
        raise HTTPException(503, "The translation model is not available (see the server window).")
    return {"language": lang, "name": lang_name(lang), **english}


@app.post("/api/extract-text")
async def extract_text(request: Request, filename: str) -> dict:
    """A PDF or Word document (the file itself as the request body) → its text, cut into parts to classify."""
    from lrlc.documents import MAX_BYTES, DocumentError, extract

    data = await request.body()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"The file is too large (the limit is {MAX_BYTES // 1_000_000} MB).")
    import anyio
    try:
        return await anyio.to_thread.run_sync(extract, data, filename)
    except DocumentError as e:
        raise HTTPException(400, str(e)) from e


# --------------------------------------------------------------------------- open labels (any label, zero-shot)
# Speech: the browser records (or decodes an uploaded file) and sends 16 kHz 16-bit WAV as the request body.
# The text that comes back goes into the same text box, so it is classified exactly like typed text.
TO2 = {three: two for two, three in TO3.items()} | {"swa": "sw", "hau": "ha", "yor": "yo", "som": "so", "amh": "am",
                                                   "lin": "ln", "sna": "sn", "afr": "af", "mlg": "mg", "arb": "ar"}
MAX_AUDIO_BYTES = 4_000_000   # about 2 minutes of 16 kHz 16-bit mono


@app.post("/api/transcribe")
async def transcribe(request: Request, language: str = "auto") -> dict:
    from lrlc.speech import AudioError, read_wav

    data = await request.body()
    if not data:
        raise HTTPException(400, "No audio received.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "The recording is too long.")
    try:
        samples = read_wav(data)
    except AudioError as e:
        raise HTTPException(400, str(e)) from e
    hint = None if language == "auto" else TO2.get(base_code(language))
    try:
        transcriber = get_transcriber()
    except Exception as e:  # noqa: BLE001 - e.g. the speech model can't be downloaded
        raise HTTPException(503, f"Speech recognition is not available: {e}") from e
    import anyio
    result = await anyio.to_thread.run_sync(transcriber.transcribe, samples, hint)  # keeps the server responsive
    if not result["text"]:
        raise HTTPException(422, "No speech was recognised. Speak closer to the microphone and try again.")
    return result



# =========================================================================== voice translator
# Separate pipeline: speech -> language + transcript (MMS) -> translation (NLLB-200) -> speech (MMS-TTS).
# It reads the classification models' language detector and translator but never changes them.
class VoiceTranslateRequest(BaseModel):
    text: str = Field(..., max_length=5000)
    source: str = "auto"
    target: str = "eng"


class SpeakRequest(BaseModel):
    text: str = Field(..., max_length=2000)
    language: str


def _audio(data: bytes):
    from lrlc.speech import AudioError, read_wav
    if not data:
        raise HTTPException(400, "No audio received.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "The recording is too long (2 minutes at most).")
    try:
        return read_wav(data)
    except AudioError as e:
        raise HTTPException(400, str(e)) from e


def _project_language(code: str) -> str:
    from lrlc.voice_langs import table
    b = base_code(code)
    if b not in {r["code"] for r in table()}:
        raise HTTPException(400, f"{code} is not one of the project's languages.")
    return b


@app.get("/api/voice/languages")
def voice_languages() -> dict:
    from lrlc.asr import UNCERTAIN
    from lrlc.voice_langs import table
    return {"languages": table(), "uncertain_below": UNCERTAIN}


@app.post("/api/voice/recognize")
async def voice_recognize(request: Request, language: str = "auto") -> dict:
    """Which language is spoken (unless given) and what was said, written in that language's own script."""
    import anyio
    from lrlc.asr import UNCERTAIN
    from lrlc.voice_langs import capabilities, mms

    samples = _audio(await request.body())
    started = time.perf_counter()
    try:
        recognizer = await anyio.to_thread.run_sync(get_recognizer)
    except Exception as e:  # noqa: BLE001 - e.g. the models can't be downloaded
        raise HTTPException(503, f"Speech recognition is not available: {e}") from e

    detected, uncertain = [], False
    if language == "auto":
        detected = await anyio.to_thread.run_sync(recognizer.detect, samples)
        for d in detected:
            d["name"] = lang_name(d["code"])
        code = detected[0]["code"]
        uncertain = detected[0]["score"] < UNCERTAIN
    else:
        code = _project_language(language)

    cap = capabilities(code)
    if cap["asr"] == "mms":
        text = await anyio.to_thread.run_sync(recognizer.transcribe, samples, mms(code))
        engine = "MMS-1b-all"
    elif cap["asr"] == "whisper":
        result = await anyio.to_thread.run_sync(get_transcriber().transcribe, samples, cap["whisper"])
        text, engine = result["text"], "Whisper-small"
    else:
        raise HTTPException(422, f"There is no speech recognition model for {lang_name(code)} yet. "
                                 "Type or paste the text instead; it can still be translated.")

    # MMS has one model for every Arabic variety: the text detector picks the dialect from the words.
    if text and mms(code) == "ara" and language == "auto":
        best = get_detector().detect(text)[0]["code"]
        if mms(best) == "ara":
            code = best
    if not text:
        raise HTTPException(422, "No speech was recognised. Speak closer to the microphone and try again.")
    return {"language": code, "name": lang_name(code), "text": text, "engine": engine, "detected": detected,
            "uncertain": uncertain, "seconds": round(len(samples) / 16_000, 1),
            "time": round(time.perf_counter() - started, 2)}


@app.post("/api/voice/translate")
def voice_translate(req: VoiceTranslateRequest) -> dict:
    from lrlc.voice_langs import capabilities

    text = req.text.strip()
    if not text:
        raise HTTPException(400, "There is no text to translate.")
    detected = None
    if req.source == "auto":
        detected = get_detector().detect(text)
        source = detected[0]["code"]
    else:
        source = _project_language(req.source)
    target = _project_language(req.target)
    if capabilities(target)["nllb"] is None:
        raise HTTPException(422, f"The translation model cannot write {lang_name(target)}. Choose another language.")
    started = time.perf_counter()
    try:
        result = get_translator().translate(text, source, target)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001 - e.g. the model can't be downloaded
        raise HTTPException(503, f"The translation model is not available: {e}") from e
    return {"source": source, "source_name": lang_name(source), "target": target, "target_name": lang_name(target),
            "text": text, "translation": result["text"], "partial": result["partial"],
            "detected": [{**d, "name": lang_name(d["code"])} for d in detected] if detected else None,
            "time": round(time.perf_counter() - started, 2)}


@app.post("/api/voice/speak")
def voice_speak(req: SpeakRequest):
    from fastapi.responses import Response

    from lrlc.tts import Speaker
    code = _project_language(req.language)
    if not Speaker.supports(code):
        raise HTTPException(404, f"There is no speech voice for {lang_name(code)}.")
    if not req.text.strip():
        raise HTTPException(400, "There is no text to read.")
    try:
        audio = get_speaker().speak(req.text, code)
    except ValueError as e:
        raise HTTPException(422, f"The {lang_name(code)} voice cannot read this text ({e}).") from e
    except Exception as e:  # noqa: BLE001 - e.g. the voice can't be downloaded
        raise HTTPException(503, f"The voice for {lang_name(code)} is not available: {e}") from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.get("/api/open-labels")
def open_label_defaults() -> dict:
    from lrlc.open_labels import DEFAULT_LABELS
    return {"labels": [{"name": n, "hypothesis": h, "sensitive": s} for n, (h, s) in DEFAULT_LABELS.items()]}


class OpenClassifyRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=50)
    labels: list[str] | None = Field(None, max_length=40)   # any labels, e.g. ["Crime / violence", "Joke / funny"]; None = defaults
    language: str = "auto"


@app.post("/api/open-classify")
def open_classify(req: OpenClassifyRequest) -> dict:
    """Score each text against labels no adapter was trained on: translate to English, then ask the NLI model."""
    from lrlc.open_labels import DEFAULT_LABELS, hypothesis_for, is_sensitive

    labels = list(dict.fromkeys(l.strip() for l in (req.labels or DEFAULT_LABELS) if l.strip()))
    results = []
    for text in (t.strip() for t in req.texts if t.strip()):
        guesses = get_detector().detect(text) if req.language == "auto" else []
        lang = guesses[0]["code"] if guesses else req.language
        english = english_or_none(text, lang)
        premise = english["english"] if english and english.get("english") else text
        scores = get_open_labels().scores(premise, labels)
        tone = get_open_labels().tone(premise)
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        results.append({
            "text": text,
            "language": {"code": lang, "name": lang_name(lang), "guesses": guesses, "geo": language_geo(lang)},
            "english": english,
            "predictions": [{"label": l, "en": l, "meaning": hypothesis_for(l), "score": p, "sensitive": is_sensitive(l)}
                            for l, p in ranked],
            "flags": [l for l, p in ranked if is_sensitive(l) and p >= 0.5],
            "tone": tone,
        })
    return {"results": results}


class EvaluateRequest(BaseModel):
    adapter: str
    language: str
    n: int = Field(100, ge=0, le=5000)   # 0 = the whole test set


@app.post("/api/evaluate")
def evaluate(req: EvaluateRequest) -> dict:
    """Run the adapter on real, labelled test data and compare with the true labels."""
    from sklearn.metrics import accuracy_score, f1_score

    from lrlc.train import masked_argmax, predict_logits

    clf = get_classifier(req.adapter)
    test = load_hub(clf.info.dataset, req.language, "test")
    # Only classes both the adapter knows and this language has can be scored.
    allowed = set(clf.info.train_labels) & set(test.labels)
    test, dropped = restrict_to_labels(test, allowed)
    test = subsample(test, req.n or None, seed=0)
    preds = masked_argmax(predict_logits(clf.model, clf.tokenizer, test.texts, clf.info.max_length), allowed)

    names = test.label_names
    per_label = []
    for y in sorted(allowed):
        idx = [i for i, g in enumerate(test.labels) if g == y]
        if idx:
            per_label.append({**label_info(names[y]), "n": len(idx),
                              "correct": sum(1 for i in idx if preds[i] == y)})
    samples = [{"text": test.texts[i][:300], "gold": label_info(names[test.labels[i]])["en"],
                "pred": label_info(names[preds[i]])["en"], "ok": bool(preds[i] == test.labels[i])}
               for i in range(min(12, len(test)))]
    return {"language": req.language, "name": lang_name(req.language), "n": len(test), "dropped": dropped,
            "accuracy": round(100 * accuracy_score(test.labels, preds), 1),
            "macro_f1": round(100 * f1_score(test.labels, preds, labels=sorted(allowed), average="macro",
                                             zero_division=0), 1),
            "per_label": per_label, "samples": samples}


@app.get("/api/results")
def results(dataset: str) -> dict:
    rows = [r for r in read_results() if r["dataset"] == dataset]
    zero = {}
    for r in sorted(rows, key=lambda r: (r["n_test"], r.get("time", ""))):
        if r["method"] == "zero-shot":  # one bar per model/source/language: the largest (most reliable) test set
            zero[(r["model"], r.get("source"), r["target"])] = r
    few = {}
    for r in rows:
        if r["method"] in ("few-shot", "zero+few", "tfidf-lr") and r["shots"] != "all":
            key = (r["target"], r["n_test"], r["model"], r["method"], int(r["shots"]))
            few.setdefault(key, []).append(r["macro_f1"])
    return {
        "dataset": dataset, "runs": len(rows),
        "zero_shot": [{"language": lang_name(r["target"]), "code": r["target"], "model": model_name(r["model"]),
                       "source": lang_name(r.get("source")), "macro_f1": r["macro_f1"], "accuracy": r["accuracy"],
                       "n_test": r["n_test"]} for r in zero.values()],
        "few_shot": [{"language": lang_name(t), "code": t, "n_test": n, "model": model_name(m), "method": meth,
                      "k": k, "mean": round(sum(v) / len(v), 2),
                      "std": round((sum((x - sum(v) / len(v)) ** 2 for x in v) / max(len(v) - 1, 1)) ** 0.5, 2),
                      "runs": len(v)} for (t, n, m, meth, k), v in sorted(few.items())],
    }


@lru_cache(maxsize=40)
def _examples(dataset: str, lang: str, split: str) -> list[dict]:
    s = load_hub(dataset, lang, split)
    english = _sib200_english(lang, split) if dataset == "sib200" else None
    return [{"text": t, "label": label_info(s.label_names[y]),
             "english": english[i] if english else None} for i, (t, y) in enumerate(zip(s.texts, s.labels))]


def _sib200_english(lang: str, split: str) -> list[str]:
    """SIB-200 has the same sentences in every language, so the English one is the exact meaning."""
    from datasets import load_dataset

    eng = load_dataset("Davlan/sib200", "eng_Latn", split=split)
    by_id = dict(zip(eng["index_id"], eng["text"]))
    return [by_id.get(i) for i in load_dataset("Davlan/sib200", lang, split=split)["index_id"]]


@app.get("/api/examples")
def examples(dataset: str, language: str, split: str = "test", label: str = "", q: str = "",
             offset: int = 0, limit: int = 12, random: bool = False) -> dict:
    try:
        items = _examples(dataset, language, split)
    except Exception as e:  # noqa: BLE001 - e.g. a split this language doesn't have
        raise HTTPException(404, f"{lang_name(language)} / {split} is not available: {e}") from e
    counts: dict[str, dict] = {}
    for it in items:
        c = counts.setdefault(it["label"]["label"], {**it["label"], "count": 0})
        c["count"] += 1
    view = [it for it in items if (not label or it["label"]["label"] == label)
            and (not q or q.lower() in it["text"].lower() or q.lower() in (it["english"] or "").lower())]
    if random:  # a few random examples, e.g. for "try a real example" on the Classify page
        import random as rnd
        view = rnd.sample(view, min(limit, len(view)))
        offset = 0
    return {"total": len(items), "matching": len(view), "counts": sorted(counts.values(), key=lambda c: -c["count"]),
            "items": view[offset:offset + limit]}


# =========================================================================== training runs
_job: dict = {}


class TrainRequest(BaseModel):
    task: str = "few-shot"                   # zero-shot | few-shot | baseline
    dataset: str = "kinnews"
    model: str = "afriberta"
    source: str | None = None                # zero-shot: language to train on
    targets: list[str] = Field(..., min_length=1)
    shots: list[str] = ["5", "20"]
    seeds: list[int] = [1]
    max_steps: int = 150
    max_test: int = 500
    save: bool = True


def build_command(req: TrainRequest) -> list[str]:
    """The same command you would type: python scripts/run.py <task> --dataset ... ."""
    args = [req.task, "--dataset", req.dataset]
    if req.task != "baseline":
        args += ["--model", req.model, "--lr", "5e-4" if req.task == "zero-shot" else "1e-3"]
    if req.task == "zero-shot":
        if not req.source:
            raise HTTPException(400, "zero-shot needs a source language")
        args += ["--source", req.source, "--targets", *[t for t in req.targets if t != req.source]]
    else:
        args += ["--targets", *req.targets, "--shots", *req.shots, "--seeds", *map(str, req.seeds)]
        if req.task == "few-shot" and req.save:
            args += ["--save-dir", "adapters"]
    if req.task != "baseline" and req.max_steps:
        args += ["--max-steps", str(req.max_steps)]
    if req.max_test:
        args += ["--max-test", str(req.max_test)]
    return args


# On a public deployment training is switched off (ALLOW_TRAINING=0): a run takes the whole CPU for a long time.
ALLOW_TRAINING = os.environ.get("ALLOW_TRAINING", "1") != "0"


@app.post("/api/train")
def start_training(req: TrainRequest) -> dict:
    if not ALLOW_TRAINING:
        raise HTTPException(403, "Training is switched off on the public demo. Run the app on your own computer to train adapters.")
    if _job.get("proc") and _job["proc"].poll() is None:
        raise HTTPException(409, "a run is already going; stop it first")
    args = build_command(req)
    RUNS.mkdir(parents=True, exist_ok=True)
    log_path = RUNS / f"{time.strftime('%Y%m%d-%H%M%S')}_{req.task}.log"
    proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "run.py"), *args], cwd=ROOT,
                            stdout=open(log_path, "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    _job.update(proc=proc, args=args, log=log_path, started=time.time())
    return training_status()


@app.get("/api/train")
def training_status() -> dict:
    if not _job:
        return {"state": "idle"}
    code = _job["proc"].poll()
    log = _job["log"].read_text(encoding="utf-8", errors="replace") if _job["log"].exists() else ""
    noise = ("Warning", "warn(", "Loading weights", "LOAD REPORT", "UNEXPECTED", "MISSING", "Notes:", "- ")
    lines = [line for line in log.splitlines() if line.strip() and not line.lstrip().startswith(noise)]
    return {
        "state": "running" if code is None else ("finished" if code == 0 else "failed"),
        "command": "python scripts/run.py " + " ".join(_job["args"]),
        "elapsed": round(time.time() - _job["started"]),
        "results": [json.loads(line[len("RESULT "):]) for line in log.splitlines() if line.startswith("RESULT ")],
        "log": lines[-30:],
    }


@app.post("/api/train/stop")
def stop_training() -> dict:
    if _job.get("proc") and _job["proc"].poll() is None:
        _job["proc"].terminate()
    return training_status()


@app.post("/api/train/preview")
def preview_command(req: TrainRequest) -> dict:
    return {"command": "python scripts/run.py " + " ".join(build_command(req))}


# =========================================================================== the JavaScript front end
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


# Installable app (PWA). The service worker must be served from the top level to cover the whole site.
@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    return FileResponse(STATIC / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> FileResponse:
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")
