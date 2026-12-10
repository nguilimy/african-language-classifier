"""Which voice component supports which of the project's languages, and under which code.

The project's languages (catalog.coverage(): 52 African, 9 Arabic varieties, English, French) use ISO 639-3 base codes.
Every speech / translation model names languages its own way, so this module is the one place that maps them:

    project code  ->  NLLB-200 (FLORES-200)  |  MMS speech recognition  |  MMS spoken-language ID  |  MMS text-to-speech
                      Whisper (ISO 639-1)

A mapping is only listed when the model really covers that language (checked against the model files on the
Hugging Face hub; see scripts/voice_compat.py). Close substitutes are marked with a note, e.g. Twi is read with
MMS's Akan model and the Arabic dialects with its single Arabic model.
"""
from __future__ import annotations

from .catalog import base_code, coverage, lang_name, nllb_code

# MMS uses a different code for these languages (macrolanguage or the standard variety); everything else is the same.
MMS_CODE = {"swa": "swh", "plt": "mlg", "twi": "aka", "fuv": "ful",
            **{a: "ara" for a in ("arb", "arz", "ary", "aeb", "apc", "ajp", "acm", "ars", "acq")}}
MMS_NOTE = {"twi": "read as Akan (Twi is an Akan language)",
            "fuv": "read as Fula (the macrolanguage)",
            **{a: "one model for all Arabic; the dialect is chosen from the text"
               for a in ("arz", "ary", "aeb", "apc", "ajp", "acm", "ars", "acq")}}

# Facts checked on the Hugging Face hub on 2026-12-09 (scripts/voice_compat.py regenerates them):
# facebook/mms-1b-all adapters, facebook/mms-lid-1024 labels and facebook/mms-tts-<code> models.
MMS_ASR = set("""afr aka amh ara bam bem dik dyu eng ewe fon fra ful hau ibo kab kam kbp kea kik kin lin lug luo mlg mos
              nso nus nya orm pcm run sag sna som swh taq tir tso umb wol xho yor zul""".split())
MMS_LID = set("""afr aka amh ara bam bem cjk dik dyu eng ewe fon fra ful hau ibo kab kam kbp kea kik kin kmb knc lin lua
              lug luo mlg mos nso nus nya orm pcm run sag sna som sot ssw swh taq tir tsn tso tum tzm umb wol xho yor
              zul""".split())
MMS_TTS = set("""aka amh ara bam bem dik dyu eng ewe fon fra ful hau kab kbp kik kin lug mlg mos nus nya orm pcm run sag
              sna som swh taq tir tso yor""".split())
# Whisper's 99 languages (ISO 639-1), only those that are project languages.
WHISPER = {"afr": "af", "amh": "am", "arb": "ar", "eng": "en", "fra": "fr", "hau": "ha", "lin": "ln", "plt": "mg",
           "sna": "sn", "som": "so", "swa": "sw", "yor": "yo"}
# Languages whose MMS-TTS model reads romanised text (uroman); the others read their own script directly.
TTS_UROMAN = {"amh", "tir"}
# BCP-47 tags for the browser's own voices (fallback when no MMS voice exists).
BCP47 = {"afr": "af", "amh": "am", "ara": "ar", "eng": "en", "fra": "fr", "hau": "ha", "ibo": "ig", "kin": "rw",
         "lin": "ln", "sna": "sn", "som": "so", "swh": "sw", "xho": "xh", "yor": "yo", "zul": "zu", "nso": "nso",
         "sot": "st", "tsn": "tn", "wol": "wo", "mlg": "mg", "orm": "om", "tir": "ti", "lug": "lg", "nya": "ny"}


def mms(code: str) -> str:
    """Project code -> the code MMS uses for it."""
    b = base_code(code)
    return MMS_CODE.get(b, b)


def project_code(mms_code: str) -> str:
    """MMS code -> project code (the standard variety for 'ara')."""
    back = {"swh": "swa", "mlg": "plt", "aka": "twi", "ful": "fuv", "ara": "arb"}
    return back.get(mms_code, mms_code)


def capabilities(code: str) -> dict:
    b = base_code(code)
    m = mms(b)
    return {
        "code": b, "name": lang_name(b),
        "nllb": nllb_code(b) if b != "pcm" else None,   # NLLB has no Nigerian Pidgin (it is read as English)
        "asr": "mms" if m in MMS_ASR else ("whisper" if b in WHISPER else None),
        "whisper": WHISPER.get(b),
        "lid": m in MMS_LID,
        "tts": "mms" if m in MMS_TTS else None,
        "browser_voice": BCP47.get(m),
        "note": MMS_NOTE.get(b, ""),
    }


def table() -> list[dict]:
    """Every project language with what each voice component can do for it."""
    out = []
    for r in coverage():
        c = capabilities(r["base"])
        c["group"] = r["group"]
        out.append(c)
    return out
