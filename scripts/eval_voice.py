"""Evaluate the voice translator on public test data. Results go to results/voice/ (nothing else is touched).

    .venv\\Scripts\\python scripts\\eval_voice.py asr  --n 10   # FLEURS: spoken-language ID accuracy, WER/CER (MMS, and Whisper
                                                         #   where it also covers the language), time per clip
    .venv\\Scripts\\python scripts\\eval_voice.py mt   --n 20   # FLORES-200 sentences (via SIB-200): chrF/BLEU into and out of
                                                         #   English for every language; ManyThings/Tatoeba pairs too
    .venv\\Scripts\\python scripts\\eval_voice.py tts  --n 2    # which voices exist, how long they take, and a round trip:
                                                         #   text -> MMS-TTS -> MMS speech recognition -> CER
    .venv\\Scripts\\python scripts\\eval_voice.py report        # the tables for docs/VOICE.md

Data (all public, read-only, streamed; nothing is added to the project's training data):
  FLEURS (google/fleurs, CC-BY 4.0): read speech of FLORES sentences, 23 of the project's languages.
  SIB-200 / FLORES-200 (Davlan/sib200, CC-BY-SA 4.0): the same sentences in every language.
  ManyThings / Tatoeba (data/manythings, CC-BY 2.0 FR): short everyday sentence pairs, made by prepare_manythings.py.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "results" / "voice"

# FLEURS config -> project language code
FLEURS = {
    "am_et": "amh", "ar_eg": "arb", "ff_sn": "fuv", "ha_ng": "hau", "ig_ng": "ibo", "kam_ke": "kam", "kea_cv": "kea",
    "lg_ug": "lug", "ln_cd": "lin", "luo_ke": "luo", "nso_za": "nso", "ny_mw": "nya", "om_et": "orm", "sn_zw": "sna",
    "so_so": "som", "sw_ke": "swa", "umb_ao": "umb", "wo_sn": "wol", "xh_za": "xho", "yo_ng": "yor", "zu_za": "zul",
    "en_us": "eng", "fr_fr": "fra",
}
FLEURS_NOTE = {"ar_eg": "Modern Standard Arabic read by Egyptian speakers", "ff_sn": "Pulaar (Senegal), a different Fula variety"}


# --------------------------------------------------------------------------- metrics
def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = "".join(" " if unicodedata.category(c).startswith(("P", "S")) else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def edit_distance(a, b) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def error_rate(refs: list[str], hyps: list[str], unit: str) -> float:
    split = (lambda s: s.split()) if unit == "word" else (lambda s: list(s.replace(" ", "")))
    errors = sum(edit_distance(split(normalise(r)), split(normalise(h))) for r, h in zip(refs, hyps))
    total = sum(len(split(normalise(r))) for r in refs)
    return round(errors / max(total, 1), 4)


def save(name: str, data) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT / name}.json")


# --------------------------------------------------------------------------- speech recognition and language ID
def fleurs_samples(config: str, n: int) -> list[dict]:
    """The first n test recordings of a FLEURS language (only the needed part of the Parquet file is downloaded)."""
    import pyarrow.parquet as pq
    from huggingface_hub import HfFileSystem

    fs = HfFileSystem()
    files = sorted(fs.glob(f"datasets/google/fleurs@refs%2Fconvert%2Fparquet/{config}/test/*.parquet"))
    rows = []
    with fs.open(files[0]) as f:
        for batch in pq.ParquetFile(f).iter_batches(batch_size=n, columns=["transcription", "audio"]):
            rows = batch.to_pylist()[:n]
            break
    return [{"text": r["transcription"], "wav": r["audio"]["bytes"]} for r in rows]


def eval_asr(n: int, configs: list[str]) -> None:
    from lrlc.asr import Recognizer
    from lrlc.speech import Transcriber, read_wav
    from lrlc.voice_langs import WHISPER, mms

    recognizer = Recognizer()
    whisper = Transcriber()
    out = {}
    for config in configs:
        code = FLEURS[config]
        t0 = time.time()
        try:
            samples = fleurs_samples(config, n)
        except Exception as e:  # noqa: BLE001
            print(f"{config}: no data ({e})"); continue
        refs, mms_hyps, whisper_hyps, lid_hits, lid_top3, times, seconds = [], [], [], 0, 0, [], 0.0
        for s in samples:
            audio = read_wav(s["wav"])
            seconds += len(audio) / 16_000
            start = time.perf_counter()
            detected = recognizer.detect(audio)
            text = recognizer.transcribe(audio, mms(code))      # the true language: WER measures recognition alone
            times.append(time.perf_counter() - start)
            lid_hits += detected[0]["mms"] == mms(code)
            lid_top3 += any(d["mms"] == mms(code) for d in detected)
            refs.append(s["text"]); mms_hyps.append(text)
            if code in WHISPER:
                whisper_hyps.append(whisper.transcribe(audio, WHISPER[code])["text"])
        k = len(refs)
        row = {"language": code, "fleurs": config, "clips": k, "audio_seconds": round(seconds, 1),
               "lid_top1": round(lid_hits / k, 3), "lid_top3": round(lid_top3 / k, 3),
               "mms_wer": error_rate(refs, mms_hyps, "word"), "mms_cer": error_rate(refs, mms_hyps, "char"),
               "seconds_per_clip": round(sum(times) / k, 2), "real_time_factor": round(sum(times) / seconds, 3),
               "example": {"reference": refs[0], "mms": mms_hyps[0]}, "note": FLEURS_NOTE.get(config, "")}
        if whisper_hyps:
            row |= {"whisper_wer": error_rate(refs, whisper_hyps, "word"), "whisper_cer": error_rate(refs, whisper_hyps, "char")}
            row["example"]["whisper"] = whisper_hyps[0]
        out[code] = row
        print(f"{config:7s} LID {row['lid_top1']:.2f}  MMS WER {row['mms_wer']:.2f} CER {row['mms_cer']:.2f}"
              + (f"  Whisper WER {row['whisper_wer']:.2f}" if whisper_hyps else "") + f"  ({time.time() - t0:.0f}s)", flush=True)
        save("asr", out)


# --------------------------------------------------------------------------- translation
def eval_mt(n: int, langs: list[str] | None) -> None:
    import sacrebleu
    from datasets import load_dataset

    from lrlc.translate import Translator
    from lrlc.voice_langs import table

    translator = Translator()
    eng = load_dataset("Davlan/sib200", "eng_Latn", split="test")
    english = dict(zip(eng["index_id"], eng["text"]))
    out = {"flores": {}, "manythings": {}}
    rows = [r for r in table() if r["nllb"] and r["code"] != "eng" and (not langs or r["code"] in langs)]
    for r in rows:
        try:
            ds = load_dataset("Davlan/sib200", r["nllb"], split="test")
        except Exception as e:  # noqa: BLE001 - not every NLLB language is in SIB-200
            print(f"{r['code']}: no FLORES text ({str(e)[:80]})"); continue
        pairs = [(t, english[i]) for t, i in zip(ds["text"], ds["index_id"]) if i in english][:n]
        src, ref_en = [p[0] for p in pairs], [p[1] for p in pairs]
        t0 = time.perf_counter()
        to_en = [translator.translate(s, r["code"], "eng")["text"] for s in src]
        t1 = time.perf_counter()
        from_en = [translator.translate(s, "eng", r["code"])["text"] for s in ref_en]
        t2 = time.perf_counter()
        out["flores"][r["code"]] = {
            "language": r["code"], "nllb": r["nllb"], "sentences": len(pairs),
            "to_eng_chrf": round(sacrebleu.corpus_chrf(to_en, [ref_en]).score, 1),
            "to_eng_bleu": round(sacrebleu.corpus_bleu(to_en, [ref_en]).score, 1),
            "from_eng_chrf": round(sacrebleu.corpus_chrf(from_en, [src]).score, 1),
            "from_eng_bleu": round(sacrebleu.corpus_bleu(from_en, [src], tokenize="flores101").score, 1),
            "seconds_per_sentence": round((t2 - t0) / (2 * len(pairs)), 2),
        }
        f = out["flores"][r["code"]]
        print(f"{r['code']}  ->eng chrF {f['to_eng_chrf']:5.1f}  eng-> chrF {f['from_eng_chrf']:5.1f}  "
              f"({f['seconds_per_sentence']}s/sentence)", flush=True)
        save("mt", out)

    # ManyThings / Tatoeba: everyday short sentences (a different domain from FLORES news/wiki text).
    for path in sorted((ROOT / "data" / "manythings").glob("*-eng.tsv")):
        code = path.name.split("-")[0]
        if langs and code not in langs:
            continue
        lines = [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines()[1:]]
        random.Random(0).shuffle(lines)
        sample = lines[:n]
        en, other = [l[0] for l in sample], [l[1] for l in sample]
        to_en = [translator.translate(s, code, "eng")["text"] for s in other]
        from_en = [translator.translate(s, "eng", code)["text"] for s in en]
        out["manythings"][code] = {
            "language": code, "pairs": len(sample),
            "to_eng_chrf": round(sacrebleu.corpus_chrf(to_en, [en]).score, 1),
            "to_eng_bleu": round(sacrebleu.corpus_bleu(to_en, [en]).score, 1),
            "from_eng_chrf": round(sacrebleu.corpus_chrf(from_en, [other]).score, 1),
            "from_eng_bleu": round(sacrebleu.corpus_bleu(from_en, [other], tokenize="flores101").score, 1),
            "example": {"english": en[0], "reference": other[0], "nllb": from_en[0]},
        }
        print(f"manythings {code}: {out['manythings'][code]}", flush=True)
        save("mt", out)


# --------------------------------------------------------------------------- speech output
def eval_tts(n: int, langs: list[str] | None) -> None:
    import numpy as np
    from datasets import load_dataset

    from lrlc.asr import Recognizer
    from lrlc.speech import read_wav
    from lrlc.tts import Speaker
    from lrlc.voice_langs import MMS_ASR, mms, table

    speaker, recognizer = Speaker(), Recognizer()
    out = {}
    for r in table():
        if langs and r["code"] not in langs:
            continue
        row = {"language": r["code"], "voice": "MMS-TTS" if r["tts"] else None, "browser_voice": r["browser_voice"]}
        if r["tts"] and r["nllb"]:
            try:
                texts = load_dataset("Davlan/sib200", r["nllb"], split="test")["text"][:n]
            except Exception:  # noqa: BLE001
                texts = []
            refs, hyps, times, seconds = [], [], [], 0.0
            for text in texts:
                start = time.perf_counter()
                wav = speaker.speak(text, r["code"])
                times.append(time.perf_counter() - start)
                audio = read_wav(wav)
                seconds += len(audio) / 16_000
                if mms(r["code"]) in MMS_ASR:
                    refs.append(text); hyps.append(recognizer.transcribe(audio, mms(r["code"])))
            if times:
                row |= {"sentences": len(times), "seconds_per_sentence": round(float(np.mean(times[1:] or times)), 2),
                        "audio_seconds": round(seconds, 1)}
            if refs:
                # Romanised voices (Amharic, Tigrinya) are compared in the language's own script all the same.
                row |= {"round_trip_cer": error_rate(refs, hyps, "char"), "example": {"text": refs[0], "heard": hyps[0]}}
        out[r["code"]] = row
        print(r["code"], {k: v for k, v in row.items() if k != "example"}, flush=True)
        save("tts", out)


# --------------------------------------------------------------------------- report
def report() -> None:
    from lrlc.catalog import lang_name

    def load(name):
        p = OUT / f"{name}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    lines = []
    if asr := load("asr"):
        lines += ["### Speech recognition and language identification (FLEURS test, first clips)", "",
                  "| Language | Clips | LID top-1 | LID top-3 | MMS WER | MMS CER | Whisper WER | Whisper CER | s / clip |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for r in asr.values():
            lines.append(f"| {lang_name(r['language'])} | {r['clips']} | {r['lid_top1']:.0%} | {r['lid_top3']:.0%} | "
                         f"{r['mms_wer']:.0%} | {r['mms_cer']:.0%} | "
                         f"{format(r['whisper_wer'], '.0%') if 'whisper_wer' in r else '–'} | "
                         f"{format(r['whisper_cer'], '.0%') if 'whisper_cer' in r else '–'} | {r['seconds_per_clip']} |")
        k = len(asr)
        lines += ["", f"Average over {k} languages: LID top-1 {sum(r['lid_top1'] for r in asr.values()) / k:.0%}, "
                  f"MMS WER {sum(r['mms_wer'] for r in asr.values()) / k:.0%}, "
                  f"CER {sum(r['mms_cer'] for r in asr.values()) / k:.0%}.", ""]
    if mt := load("mt"):
        lines += ["### Translation (NLLB-200 distilled 600M)", "",
                  "| Language | Sentences | → English chrF | → English BLEU | English → chrF | English → BLEU |", "|---|---|---|---|---|---|"]
        for r in mt["flores"].values():
            lines.append(f"| {lang_name(r['language'])} | {r['sentences']} | {r['to_eng_chrf']} | {r['to_eng_bleu']} | "
                         f"{r['from_eng_chrf']} | {r['from_eng_bleu']} |")
        if mt["manythings"]:
            lines += ["", "ManyThings / Tatoeba sample (short everyday sentences):", "",
                      "| Language | Pairs | → English chrF | → English BLEU | English → chrF | English → BLEU |", "|---|---|---|---|---|---|"]
            for r in mt["manythings"].values():
                lines.append(f"| {lang_name(r['language'])} | {r['pairs']} | {r['to_eng_chrf']} | {r['to_eng_bleu']} | "
                             f"{r['from_eng_chrf']} | {r['from_eng_bleu']} |")
        lines.append("")
    if tts := load("tts"):
        lines += ["### Speech output", "", "| Language | Voice | s / sentence | Round-trip CER |", "|---|---|---|---|"]
        for r in tts.values():
            voice = r["voice"] or (f"browser ({r['browser_voice']}) if installed" if r["browser_voice"] else "none")
            lines.append(f"| {lang_name(r['language'])} | {voice} | {r.get('seconds_per_sentence', '–')} | "
                         f"{format(r['round_trip_cer'], '.0%') if 'round_trip_cer' in r else '–'} |")
    text = "\n".join(lines)
    (OUT / "report.md").write_text(text + "\n", encoding="utf-8")
    print(text)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")   # language names and dashes on the Windows console
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=["asr", "mt", "tts", "report"])
    ap.add_argument("--n", type=int, default=10, help="examples per language")
    ap.add_argument("--langs", nargs="*", help="only these (project codes; FLEURS configs for asr)")
    a = ap.parse_args()
    if a.task == "asr":
        eval_asr(a.n, a.langs or list(FLEURS))
    elif a.task == "mt":
        eval_mt(a.n, a.langs)
    elif a.task == "tts":
        eval_tts(a.n, a.langs)
    else:
        report()


if __name__ == "__main__":
    main()
