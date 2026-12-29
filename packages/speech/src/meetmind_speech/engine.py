from __future__ import annotations

import asyncio
import threading
from typing import Any, Sequence

from .models import RecognitionSpan

SAMPLE_RATE = 16000
# Whisper makes words up when it hears noise. Such text repeats itself, or the model is unsure of it.
MAX_COMPRESSION_RATIO = 2.4
MIN_AVG_LOGPROB = -1.0
# The first language is the expected one. Another one has to be clearly more likely, because short or noisy speech
# is easily taken for something else.
OTHER_LANGUAGE_SHARE = 0.7
MIN_DETECT_SECONDS = 3  # below this a guess says little, so the expected language is used


def choose_language(languages: Sequence[str], probabilities: dict[str, float]) -> str:
    """Picks among the languages of the meeting only, whatever else the model thinks it heard."""
    expected = languages[0]
    total = sum(probabilities.get(language, 0.0) for language in languages)
    if total <= 0:
        return expected
    likeliest = max(languages, key=lambda language: probabilities.get(language, 0.0))
    if probabilities.get(likeliest, 0.0) / total >= OTHER_LANGUAGE_SHARE:
        return likeliest
    return expected


def is_made_up(segment: Any) -> bool:
    return segment.compression_ratio > MAX_COMPRESSION_RATIO or segment.avg_logprob < MIN_AVG_LOGPROB


class FasterWhisperEngine:
    """Lazy, serialized faster-whisper decoding for files and PCM16 frames.

    Speaker metadata and meeting identities belong to the caller."""

    def __init__(self, model: str = "small", device: str = "auto", compute_type: str = "int8", beam_size: int = 5,
                 condition_on_previous_text: bool = True, languages: Sequence[str] = (),
                 temperatures: Sequence[float] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)):
        """`languages`: what people may speak, the expected one first; empty = any language Whisper knows.
        `temperatures`: retries for an uncertain result; a single value keeps the time per call short."""
        self._model_name = model
        self._device = device
        self._compute_type = compute_type
        self._model = None
        self._beam_size = beam_size
        self._condition_on_previous_text = condition_on_previous_text
        self._languages = tuple(languages)
        self._temperatures = list(temperatures)
        self._lock = threading.Lock()

    def load(self) -> None:
        """Load once; also used to warm up the local transcription service."""
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(self._model_name, device=self._device, compute_type=self._compute_type)

    async def transcribe_file(self, path: str, lang: str | None = None) -> list[RecognitionSpan]:
        return await asyncio.to_thread(self._transcribe, path, lang)

    async def transcribe_pcm(self, pcm: bytes, lang: str | None = None) -> list[RecognitionSpan]:
        import numpy as np

        audio = np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768.0
        return await asyncio.to_thread(self._transcribe, audio, lang)

    def _transcribe(self, audio: Any, lang: str | None) -> list[RecognitionSpan]:
        self.load()
        with self._lock:
            return self._transcribe_locked(audio, lang)

    def _detect_language(self, audio: Any) -> tuple[Any, str | None]:
        """Returns the audio too: a file is decoded only once."""
        if not self._languages:
            return audio, None
        if len(self._languages) == 1:
            return audio, self._languages[0]
        if isinstance(audio, str):
            from faster_whisper import decode_audio

            audio = decode_audio(audio, sampling_rate=SAMPLE_RATE)
        if len(audio) < MIN_DETECT_SECONDS * SAMPLE_RATE:
            return audio, self._languages[0]
        _, _, probabilities = self._model.detect_language(audio)
        return audio, choose_language(self._languages, dict(probabilities))

    def _transcribe_locked(self, audio: Any, lang: str | None) -> list[RecognitionSpan]:
        if lang is None:
            audio, lang = self._detect_language(audio)
        segments, info = self._model.transcribe(
            audio, language=lang, vad_filter=True, beam_size=self._beam_size,
            condition_on_previous_text=self._condition_on_previous_text, temperature=self._temperatures,
        )
        return [
            RecognitionSpan(
                start_ms=int(s.start * 1000),
                end_ms=int(s.end * 1000),
                text=s.text.strip(),
                lang=info.language,
            )
            for s in segments
            if s.text.strip() and not is_made_up(s)
        ]
