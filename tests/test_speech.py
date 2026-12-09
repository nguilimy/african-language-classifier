"""Speech input: reading the browser's WAV upload and the /api/transcribe endpoint (Whisper itself is stubbed out)."""
import io
import os
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

os.environ["WARM_UP"] = "0"

import webapp.server as server  # noqa: E402
from lrlc.speech import AudioError, read_wav  # noqa: E402

client = TestClient(server.app)


def wav_bytes(seconds=1.0, rate=16_000, channels=1, width=2) -> bytes:
    t = np.arange(int(seconds * rate)) / rate
    tone = (0.3 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    frames = np.repeat(tone, channels) if channels > 1 else tone
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames.tobytes() if width == 2 else (frames // 256 + 128).astype("u1").tobytes())
    return buf.getvalue()


def test_read_wav_converts_to_16k_mono():
    samples = read_wav(wav_bytes(seconds=2, rate=44_100, channels=2))
    assert samples.dtype == np.float32 and abs(len(samples) - 32_000) <= 1
    assert 0.25 < np.abs(samples).max() <= 0.31


@pytest.mark.parametrize("data", [b"not audio", wav_bytes(seconds=0.1), wav_bytes(width=1)])
def test_read_wav_refuses_bad_input(data):
    with pytest.raises(AudioError):
        read_wav(data)


class FakeTranscriber:
    def __init__(self):
        self.hint = "unset"

    def transcribe(self, samples, language=None):
        self.hint = language
        return {"text": "Habari za asubuhi", "language": {"code": "sw", "name": "Swahili"}, "seconds": len(samples) / 16_000}


def test_transcribe_endpoint(monkeypatch):
    fake = FakeTranscriber()
    monkeypatch.setattr(server, "get_transcriber", lambda: fake)
    r = client.post("/api/transcribe?language=swa", content=wav_bytes(), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200 and r.json()["text"] == "Habari za asubuhi"
    assert fake.hint == "sw"                          # the page's language choice becomes Whisper's language
    client.post("/api/transcribe", content=wav_bytes())
    assert fake.hint is None                          # "auto": Whisper detects it


def test_transcribe_endpoint_errors(monkeypatch):
    monkeypatch.setattr(server, "get_transcriber", lambda: FakeTranscriber())
    assert client.post("/api/transcribe", content=b"").status_code == 400
    assert client.post("/api/transcribe", content=b"garbage").status_code == 400
