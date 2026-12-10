"""Speech to text, so a spoken message goes through the same classification as a typed one.

    audio (16 kHz mono WAV from the browser)  ->  Whisper  ->  text  ->  the usual pipeline
                                                                          (language detection, English meaning,
                                                                           adapter or open-label classification)

The browser records the microphone (or decodes an uploaded file) and sends plain 16-bit PCM WAV, so the server only
needs Python's own `wave` module to read it: no ffmpeg. Whisper (small, about 1 GB in memory) understands about
99 languages, among them Swahili, Hausa, Yoruba, Somali, Amharic, Lingala, Shona, Afrikaans, Malagasy, Arabic,
French and English. It has no Kinyarwanda or Kirundi, so speech in those comes out poorly.
"""
from __future__ import annotations

import io
import re
import threading
import wave

import numpy as np

WHISPER_MODEL = "openai/whisper-small"
RATE = 16_000            # Whisper works on 16 kHz audio
MAX_SECONDS = 90         # longer recordings are refused (CPU time)
_LANG_TOKEN = re.compile(r"<\|([a-z]{2,3})\|>")


class AudioError(ValueError):
    """The upload is not audio we can read; the message is shown to the user."""


def _float_wav(data: bytes):
    """32-bit float WAV (format 3), which Python's wave module refuses: (channels, rate, samples) or None."""
    import struct
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    at, fmt = 12, None
    while at + 8 <= len(data):
        kind, size = data[at:at + 4], struct.unpack("<I", data[at + 4:at + 8])[0]
        body = data[at + 8:at + 8 + size]
        if kind == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif kind == b"data" and fmt and fmt[0] == 3 and fmt[5] == 32:
            return fmt[1], fmt[2], np.frombuffer(body[: len(body) // 4 * 4], dtype="<f4").astype(np.float32)
        at += 8 + size + (size & 1)
    return None


def read_wav(data: bytes) -> np.ndarray:
    """16-bit PCM (or 32-bit float) WAV bytes -> mono float32 samples at 16 kHz."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(frames)
        if width != 2:
            raise AudioError("Only 16-bit WAV audio is supported.")
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    except (wave.Error, EOFError) as e:
        parsed = _float_wav(data)
        if parsed is None:
            raise AudioError("The recording could not be read (expected a WAV file).") from e
        channels, rate, samples = parsed
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != RATE:   # the browser already sends 16 kHz; this is for WAV files from elsewhere
        n = int(round(len(samples) * RATE / rate))
        samples = np.interp(np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples).astype(np.float32)
    seconds = len(samples) / RATE
    if seconds < 0.3:
        raise AudioError("The recording is too short: speak for at least a second.")
    if seconds > MAX_SECONDS:
        raise AudioError(f"The recording is too long ({seconds:.0f} s): keep it under {MAX_SECONDS} seconds.")
    return samples


class Transcriber:
    def __init__(self, model_name: str = WHISPER_MODEL):
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        from transformers.models.whisper.tokenization_whisper import LANGUAGES

        self.processor = WhisperProcessor.from_pretrained(model_name)
        self.model = WhisperForConditionalGeneration.from_pretrained(model_name).eval()
        self.languages = LANGUAGES            # {"sw": "swahili", ...}
        self.lock = threading.Lock()          # one transcription at a time (the model is not thread-safe)

    def supports(self, code2: str | None) -> bool:
        return bool(code2) and code2 in self.languages

    def transcribe(self, samples: np.ndarray, language: str | None = None) -> dict:
        """{"text", "language": {"code": "sw", "name": "Swahili"} or None, "seconds"}.

        language: a Whisper code ("sw", "ha", ...) to skip Whisper's own guess; None lets Whisper detect it.
        """
        import torch

        long = len(samples) > 30 * RATE  # Whisper reads 30 s windows; longer audio is transcribed window by window
        first = self.processor(samples[: 30 * RATE], sampling_rate=RATE, return_tensors="pt")
        with self.lock, torch.no_grad():
            # The encoder is the slow half: run it once and reuse it to detect the language and to transcribe.
            encoded = self.model.get_encoder()(first.input_features)
            if not self.supports(language):
                token = self.model.detect_language(encoder_outputs=encoded)
                language = _LANG_TOKEN.fullmatch(self.processor.tokenizer.convert_ids_to_tokens(int(token[0])))
                language = language.group(1) if language else None
            kwargs = {"task": "transcribe", "max_new_tokens": 440}
            if self.supports(language):
                kwargs["language"] = language
            if long:
                full = self.processor(samples, sampling_rate=RATE, return_tensors="pt", truncation=False,
                                      padding="longest", return_attention_mask=True)
                ids = self.model.generate(full.input_features, attention_mask=full.attention_mask,
                                          return_timestamps=True, **kwargs)
            else:
                ids = self.model.generate(encoder_outputs=encoded, **kwargs)
        ids = ids.sequences if hasattr(ids, "sequences") else ids
        text = self.processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
        lang = {"code": language, "name": self.languages[language].title()} if self.supports(language) else None
        return {"text": text, "language": lang, "seconds": round(len(samples) / RATE, 1)}
