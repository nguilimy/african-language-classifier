"""Re-check, against the Hugging Face hub, which of the project's languages each voice model covers.

    .venv\\Scripts\\python scripts\\voice_compat.py            # compare the hub with src/lrlc/voice_langs.py
    .venv\\Scripts\\python scripts\\voice_compat.py --table    # also print the compatibility table (docs/VOICE.md)

src/lrlc/voice_langs.py keeps these facts as plain sets so the server needs no network to know them; this script
says whether they are still right (models gain languages over time) and prints the sets to paste if not.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lrlc.catalog import coverage  # noqa: E402
from lrlc import voice_langs as V  # noqa: E402


def wanted() -> set[str]:
    return {V.mms(r["base"]) for r in coverage()}


def hub_asr() -> set[str]:
    from huggingface_hub import list_repo_files
    files = list_repo_files("facebook/mms-1b-all")
    return {f.split(".")[1] for f in files if f.startswith("adapter.") and f.endswith(".safetensors")}


def hub_lid() -> set[str]:
    from huggingface_hub import hf_hub_download
    config = json.loads(Path(hf_hub_download("facebook/mms-lid-1024", "config.json")).read_text(encoding="utf-8"))
    return set(config["id2label"].values())


def hub_tts(codes: set[str]) -> tuple[set[str], set[str]]:
    from huggingface_hub import hf_hub_download, repo_exists
    found, uroman = set(), set()
    for code in sorted(codes):
        if repo_exists(f"facebook/mms-tts-{code}"):
            found.add(code)
            config = json.loads(Path(hf_hub_download(f"facebook/mms-tts-{code}", "tokenizer_config.json")).read_text(encoding="utf-8"))
            if config.get("is_uroman"):
                uroman.add(code)
    return found, uroman


def compare(name: str, hard_coded: set[str], hub: set[str]) -> bool:
    added, gone = sorted(hub - hard_coded), sorted(hard_coded - hub)
    if not added and not gone:
        print(f"{name:10s} up to date ({len(hard_coded)} languages)")
        return True
    print(f"{name:10s} CHANGED: on the hub now {added or '-'}; no longer on the hub {gone or '-'}")
    print(f"           {name} = set(\"\"\"{' '.join(sorted(hub))}\"\"\".split())")
    return False


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")   # language names and dashes on the Windows console
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args()
    codes = wanted()
    tts, uroman = hub_tts(codes)
    ok = all([
        compare("MMS_ASR", V.MMS_ASR, hub_asr() & codes),
        compare("MMS_LID", V.MMS_LID, hub_lid() & codes),
        compare("MMS_TTS", V.MMS_TTS, tts),
        compare("TTS_UROMAN", V.TTS_UROMAN, uroman),
    ])
    if a.table:
        rows = V.table()
        print("\n| Language | Code | MMS code | Detect from voice | Speech to text | NLLB-200 | Speech output | Note |")
        print("|---|---|---|---|---|---|---|---|")
        for r in rows:
            out = "MMS-TTS" if r["tts"] else (f"browser ({r['browser_voice']})" if r["browser_voice"] else "–")
            print(f"| {r['name']} | {r['code']} | {V.mms(r['code'])} | {'yes' if r['lid'] else '–'} | "
                  f"{({'mms': 'MMS', 'whisper': 'Whisper'}).get(r['asr'], '–')} | {r['nllb'] or '– (read as English)'} | "
                  f"{out} | {r['note']} |")
        n = len(rows)
        print(f"\nOf {n}: detect {sum(r['lid'] for r in rows)}, speech to text {sum(bool(r['asr']) for r in rows)}, "
              f"translation {sum(bool(r['nllb']) for r in rows)}, MMS voice {sum(bool(r['tts']) for r in rows)}.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
