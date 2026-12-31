from __future__ import annotations

import asyncio
import threading
import unicodedata
from typing import Any, Sequence

from .models import RecognitionSpan

SAMPLE_RATE = 16000
# Whisper makes words up when it hears noise. Such text repeats itself, or the model is unsure of it.
MAX_COMPRESSION_RATIO = 2.4
MIN_AVG_LOGPROB = -1.0
# The first language is the expected one. Another one has to be clearly more likely, because short or noisy speech
# is easily taken for something else.
OTHER_LANGUAGE_SHARE = 0.7
# Closing lines of online videos, which Whisper learned and writes over silence or noise, often with high confidence.
# Keep each one specific enough that nobody would say it in a meeting.
VIDEO_OUTRO_PHRASES = (
    "ghiền mì gõ",
    "không bỏ lỡ những video hấp dẫn",
    "subscribe cho kênh",
    "la la school",
    "thanks for watching",
    "thank you for watching",
)
MIN_DETECT_SECONDS = 3    # below this a guess says little, so the expected language is used


class FasterWhisperEngine:
    def __init__(
        self,
        model: str = "small",
        device: str = "auto",
        compute_type: str = "int8",
        beam_size: int = 5,
        condition_on_previous_text: bool = True,
        languages: Sequence[str] = (),
        temperatures: Sequence[float] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
    ):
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
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(self._model_name, device=self._device, compute_type=self._compute_type)

    async def transcribe_file(self, path: str, lang: str | None = None) -> list[RecognitionSpan]:
        spans = await asyncio.to_thread(self._transcribe, path, lang)
        return spans

    async def transcribe_pcm(self, pcm: bytes, lang: str | None = None) -> list[RecognitionSpan]:
        import numpy as np

        samples = np.frombuffer(pcm, dtype='<i2')
        audio = samples.astype(np.float32) / 32768.0
        spans = await asyncio.to_thread(self._transcribe, audio, lang)
        return spans

    def _transcribe(self, audio: Any, lang: str | None) -> list[RecognitionSpan]:
        self.load()
        with self._lock:
            return self._transcribe_locked(audio, lang)

    def _transcribe_locked(self, audio: Any, lang: str | None) -> list[RecognitionSpan]:
        if lang is None:
            audio, lang = self._detect_language(audio)

        segments, info = self._model.transcribe(
            audio,
            language=lang,
            vad_filter=True,
            beam_size=self._beam_size,
            condition_on_previous_text=self._condition_on_previous_text,
            temperature=self._temperatures,
        )

        spans = []
        for segment in segments:
            text = segment.text.strip()
            if not text:
                continue
            if is_made_up(segment):
                continue
            span = RecognitionSpan(
                start_ms=int(segment.start * 1000),
                end_ms=int(segment.end * 1000),
                text=text,
                lang=info.language,
            )
            spans.append(span)
        return spans

    def _detect_language(self, audio: Any) -> tuple[Any, str | None]:
        if not self._languages:
            return audio, None
        if len(self._languages) == 1:
            return audio, self._languages[0]

        # A file path has to be decoded first, because the language is guessed from the samples.
        if isinstance(audio, str):
            from faster_whisper import decode_audio

            audio = decode_audio(audio, sampling_rate=SAMPLE_RATE)
        if len(audio) < MIN_DETECT_SECONDS * SAMPLE_RATE:
            return audio, self._languages[0]

        _, _, probabilities = self._model.detect_language(audio)
        language = choose_language(self._languages, dict(probabilities))
        return audio, language


def choose_language(languages: Sequence[str], probabilities: dict[str, float]) -> str:
    expected = languages[0]
    total = sum(probabilities.get(language, 0.0) for language in languages)
    if total <= 0:
        return expected

    likeliest = max(languages, key=lambda language: probabilities.get(language, 0.0))
    share = probabilities.get(likeliest, 0.0) / total
    if share >= OTHER_LANGUAGE_SHARE:
        return likeliest
    return expected


def is_made_up(segment: Any) -> bool:
    text = unicodedata.normalize("NFC", segment.text).lower()
    for phrase in VIDEO_OUTRO_PHRASES:
        if phrase in text:
            return True
    if segment.compression_ratio > MAX_COMPRESSION_RATIO:
        return True
    return segment.avg_logprob < MIN_AVG_LOGPROB
