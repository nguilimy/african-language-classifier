"""Voice translator: the language table, and /api/voice/* with the speech, translation and voice models stubbed out."""
import os

import numpy as np
from fastapi.testclient import TestClient

os.environ["WARM_UP"] = "0"

import webapp.server as server  # noqa: E402
from lrlc.voice_langs import capabilities, mms, project_code, table  # noqa: E402
from test_speech import wav_bytes  # noqa: E402

client = TestClient(server.app)


# --------------------------------------------------------------------------- language table
def test_table_covers_every_project_language_once():
    rows = table()
    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)) == 63
    assert {"swa", "hau", "amh", "arb", "ary", "eng", "fra"} <= set(codes)


def test_codes_map_between_components():
    assert mms("swa") == "swh" and project_code("swh") == "swa"
    assert mms("ary") == mms("arz") == "ara" and project_code("ara") == "arb"
    assert capabilities("swa")["nllb"] == "swh_Latn"
    assert capabilities("pcm")["nllb"] is None          # NLLB-200 cannot write Nigerian Pidgin
    assert capabilities("tsn")["asr"] is None           # documented gap: no speech model for Setswana


# --------------------------------------------------------------------------- stubs
class FakeRecognizer:
    def __init__(self, best="swa", score=0.93):
        self.best, self.score, self.used = best, score, None

    def detect(self, samples, top=3):
        return [{"mms": mms(self.best), "code": self.best, "score": self.score},
                {"mms": "kin", "code": "kin", "score": 0.04}]

    def transcribe(self, samples, mms_code):
        self.used = mms_code
        return "habari za asubuhi" if mms_code == "swh" else "مرحبا"


class FakeDetector:
    def __init__(self, code):
        self.code = code

    def detect(self, text, top=3):
        return [{"code": self.code, "score": 0.9}]


class FakeTranslator:
    def translate(self, text, src, tgt, max_sentences=12):
        self.args = (text, src, tgt)
        return {"text": f"[{src}->{tgt}] {text}", "partial": False}


def audio_post(url):
    return client.post(url, content=wav_bytes(), headers={"Content-Type": "audio/wav"})


# --------------------------------------------------------------------------- recognize
def test_recognize_detects_then_transcribes(monkeypatch):
    fake = FakeRecognizer()
    monkeypatch.setattr(server, "get_recognizer", lambda: fake)
    r = audio_post("/api/voice/recognize")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["language"] == "swa" and body["text"] == "habari za asubuhi" and fake.used == "swh"
    assert body["detected"][0]["name"] == "Swahili" and body["uncertain"] is False


def test_recognize_flags_uncertain_language(monkeypatch):
    monkeypatch.setattr(server, "get_recognizer", lambda: FakeRecognizer(score=0.3))
    assert audio_post("/api/voice/recognize").json()["uncertain"] is True


def test_recognize_picks_arabic_dialect_from_the_words(monkeypatch):
    monkeypatch.setattr(server, "get_recognizer", lambda: FakeRecognizer(best="arb"))
    monkeypatch.setattr(server, "get_detector", lambda: FakeDetector("ary"))
    assert audio_post("/api/voice/recognize").json()["language"] == "ary"


def test_recognize_with_a_chosen_language_and_unsupported_ones(monkeypatch):
    fake = FakeRecognizer()
    monkeypatch.setattr(server, "get_recognizer", lambda: fake)
    assert audio_post("/api/voice/recognize?language=swa").json()["detected"] == []
    r = audio_post("/api/voice/recognize?language=tsn")
    assert r.status_code == 422 and "Setswana" in r.json()["detail"]
    assert audio_post("/api/voice/recognize?language=xyz").status_code == 400
    assert client.post("/api/voice/recognize", content=b"").status_code == 400


# --------------------------------------------------------------------------- translate
def test_translate_any_direction(monkeypatch):
    fake = FakeTranslator()
    monkeypatch.setattr(server, "get_translator", lambda: fake)
    r = client.post("/api/voice/translate", json={"text": "Habari", "source": "swa", "target": "hau"})
    assert r.status_code == 200 and r.json()["translation"] == "[swa->hau] Habari"
    assert r.json()["target_name"] == "Hausa"


def test_translate_auto_source_and_refusals(monkeypatch):
    monkeypatch.setattr(server, "get_translator", lambda: FakeTranslator())
    monkeypatch.setattr(server, "get_detector", lambda: FakeDetector("yor"))
    r = client.post("/api/voice/translate", json={"text": "Bawo ni", "source": "auto", "target": "eng"})
    assert r.json()["source"] == "yor" and r.json()["detected"][0]["name"]
    assert client.post("/api/voice/translate", json={"text": "hi", "target": "pcm"}).status_code == 422
    assert client.post("/api/voice/translate", json={"text": "  ", "target": "eng"}).status_code == 400


# --------------------------------------------------------------------------- speak
class FakeSpeaker:
    def speak(self, text, code):
        return b"RIFF....WAVE"


def test_speak_returns_audio_or_404(monkeypatch):
    monkeypatch.setattr(server, "get_speaker", lambda: FakeSpeaker())
    r = client.post("/api/voice/speak", json={"text": "Habari", "language": "swa"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    r = client.post("/api/voice/speak", json={"text": "Dumela", "language": "tsn"})
    assert r.status_code == 404                        # the page then tries the browser's own voice


def test_voice_languages_endpoint():
    body = client.get("/api/voice/languages").json()
    assert len(body["languages"]) == 63 and 0 < body["uncertain_below"] < 1


def test_wav_helper_is_16k():
    from lrlc.speech import read_wav
    assert np.isclose(len(read_wav(wav_bytes(seconds=1))), 16_000, atol=1)


def test_float_wav_is_read():                      # FLEURS and some recorders write 32-bit float WAV
    import struct

    from lrlc.speech import read_wav
    x = (0.5 * np.sin(np.arange(32_000) / 10)).astype("<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 1, 32_000, 128_000, 4, 32)
    data = (b"RIFF" + struct.pack("<I", 36 + len(x)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt
            + b"data" + struct.pack("<I", len(x)) + x)
    samples = read_wav(data)
    assert len(samples) == 16_000 and 0.49 < samples.max() <= 0.5
