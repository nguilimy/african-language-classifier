"""Download and clean the ManyThings.org (Tatoeba) sentence pairs that match the project's languages.

    python scripts/prepare_manythings.py

ManyThings (https://www.manythings.org/anki/) publishes Tatoeba sentence pairs with English. Of its ~90 files,
only these are project languages: Afrikaans, Arabic (Modern Standard), Kabyle, Nuer, and French (a source language).
Not used: "ber" (Berber in Latin script, while the project's Central Atlas Tamazight is in Tifinagh), "rif" (Tarifit)
and "arq" (Algerian Arabic), which are not project languages. ManyThings has no Swahili, Hausa, Yoruba, etc.

Writes data/manythings/ (separate from every existing dataset; never used for training automatically):
    raw/<lang>-eng.zip                      the downloaded files, unchanged
    <code>-eng.tsv                          cleaned pairs: english <TAB> other <TAB> attribution
    stats.json                              counts before/after cleaning and coverage against SIB-200 / FLORES-200
Licence: Tatoeba sentences are CC-BY 2.0 FR; each line keeps its Tatoeba attribution (third column).
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manythings"
FILES = {"afr": "afr", "arb": "ara", "kab": "kab", "nus": "nus", "fra": "fra"}   # project code -> ManyThings name
URL = "https://www.manythings.org/anki/{}-eng.zip"
AGENT = "Mozilla/5.0 (academic research; african-language-classifier)"
LETTER = re.compile(r"\w", re.UNICODE)


def download(name: str) -> Path:
    path = OUT / "raw" / f"{name}-eng.zip"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(URL.format(name), headers={"User-Agent": AGENT})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
        time.sleep(2)   # be gentle with the site
    return path


def clean(lines: list[str]) -> tuple[list[tuple[str, str, str]], dict]:
    """Drop malformed lines, empty or identical sides, implausible length ratios and duplicate pairs."""
    seen, kept, why = set(), [], {"malformed": 0, "empty": 0, "identical": 0, "length_ratio": 0, "duplicate": 0}
    for line in lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 2:
            why["malformed"] += 1
            continue
        eng, other = " ".join(parts[0].split()), " ".join(parts[1].split())
        credit = parts[2].strip() if len(parts) > 2 else ""
        if not LETTER.search(eng) or not LETTER.search(other):
            why["empty"] += 1
            continue
        if eng.casefold() == other.casefold():
            why["identical"] += 1
            continue
        ratio = max(len(eng), len(other)) / max(1, min(len(eng), len(other)))
        if ratio > 3 and max(len(eng), len(other)) > 15:
            why["length_ratio"] += 1
            continue
        key = (eng.casefold(), other.casefold())
        if key in seen:
            why["duplicate"] += 1
            continue
        seen.add(key)
        kept.append((eng, other, credit))
    return kept, why


def flores_english() -> set[str]:
    """English side of SIB-200 (= FLORES-200 sentences), the project's existing parallel text."""
    try:
        from datasets import load_dataset
        rows = []
        for split in ("train", "validation", "test"):
            rows += load_dataset("Davlan/sib200", "eng_Latn", split=split)["text"]
        return {" ".join(t.split()).casefold() for t in rows}
    except Exception:  # noqa: BLE001 - coverage is a bonus; cleaning still works offline
        return set()


def main() -> None:
    flores = flores_english()
    stats = {"source": "https://www.manythings.org/anki/ (Tatoeba Project, https://tatoeba.org)",
             "licence": "CC-BY 2.0 FR (Tatoeba); attribution kept per sentence pair",
             "flores_english_sentences": len(flores), "languages": {}}
    for code, name in FILES.items():
        with zipfile.ZipFile(download(name)) as z:
            member = next(n for n in z.namelist() if n.endswith(".txt") and not n.startswith("_"))
            lines = z.read(member).decode("utf-8").splitlines()
        kept, why = clean(lines)
        with (OUT / f"{code}-eng.tsv").open("w", encoding="utf-8", newline="\n") as f:
            f.write("english\tother\tattribution\n")
            for row in kept:
                f.write("\t".join(row) + "\n")
        eng_words = sum(len(e.split()) for e, _, _ in kept)
        stats["languages"][code] = {
            "manythings_file": f"{name}-eng.zip", "raw_pairs": len(lines), "clean_pairs": len(kept), "removed": why,
            "mean_english_words": round(eng_words / max(1, len(kept)), 1),
            "english_sentences_also_in_flores": sum(1 for e, _, _ in kept if e.casefold() in flores),
            "flores_pairs_already_in_project": 1004,   # SIB-200: 701 train + 99 dev + 204 test, all aligned with English
        }
        print(f"{code}: {len(lines)} raw -> {len(kept)} clean  {why}")
    (OUT / "stats.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
