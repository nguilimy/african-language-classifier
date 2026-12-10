"""Text to speech for the voice translator: Meta's MMS-TTS, one small VITS voice per language.

Each voice (facebook/mms-tts-<code>, about 36 M parameters, 145 MB) is downloaded the first time its language is
spoken and the last few stay in memory. MMS-TTS covers about 1,100 languages, 34 voices of the project's languages
(voice_langs.MMS_TTS; the 9 Arabic varieties share one Arabic voice). Languages without an MMS voice fall back to the
browser's own voices where the device has one (voice_langs.BCP47); otherwise the page says so.

Amharic and Tigrinya voices read romanised text: their input goes through uroman first ("This project uses the
universal romanizer software 'uroman' written by Ulf Hermjakob, USC Information Sciences Institute (2015-2020)").
Licence: the MMS-TTS models are CC-BY-NC 4.0 (non-commercial use).
"""
from __future__ import annotations

import io
import threading
import wave
from collections import OrderedDict

import numpy as np

from .voice_langs import MMS_TTS, TTS_UROMAN, mms

KEEP = 3                  # voices kept in memory
MAX_CHARS = 600           # longer texts are cut (CPU time)


class Speaker:
    def __init__(self):
        self.voices: OrderedDict[str, tuple] = OrderedDict()
        self.lock = threading.Lock()
        self._uroman = None

    @staticmethod
    def supports(code: str) -> bool:
        return mms(code) in MMS_TTS

    def _voice(self, m: str):
        from transformers import AutoTokenizer, VitsModel
        if m not in self.voices:
            repo = f"facebook/mms-tts-{m}"
            self.voices[m] = (AutoTokenizer.from_pretrained(repo), VitsModel.from_pretrained(repo).eval())
            while len(self.voices) > KEEP:
                self.voices.popitem(last=False)
        self.voices.move_to_end(m)
        return self.voices[m]

    def _romanize(self, text: str) -> str:
        if self._uroman is None:
            import uroman
            self._uroman = uroman.Uroman()
        return self._uroman.romanize_string(text)

    def speak(self, text: str, code: str) -> bytes:
        """WAV bytes (16-bit mono) of `text` read in language `code`."""
        import torch
        m = mms(code)
        if m not in MMS_TTS:
            raise ValueError(f"no MMS voice for {code}")
        text = " ".join(text.split())[:MAX_CHARS]
        if m in TTS_UROMAN:
            text = self._romanize(text)
        with self.lock:
            tokenizer, model = self._voice(m)
            x = tokenizer(text.lower() if m in TTS_UROMAN else text, return_tensors="pt")
            if x["input_ids"].shape[-1] == 0:
                raise ValueError("nothing this voice can read")
            torch.manual_seed(0)                      # VITS samples its timing: same text, same audio
            with torch.no_grad():
                audio = model(**x).waveform[0].numpy()
            rate = model.config.sampling_rate
        return to_wav(audio, rate)


def to_wav(audio: np.ndarray, rate: int) -> bytes:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()
