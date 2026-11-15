from __future__ import annotations

import asyncio
import threading

from .models import RecognitionSpan


class FasterWhisperEngine:
    """Lazy, serialized faster-whisper decoding for files and PCM16 frames.

    Speaker metadata and meeting identities belong to the caller."""

    def __init__(self, model: str = "small", device: str = "auto", compute_type: str = "int8", beam_size: int = 5,
                 condition_on_previous_text: bool = True):
        self._model_name = model
        self._device = device
        self._compute_type = compute_type
        self._model = None
        self._beam_size = beam_size
        self._condition_on_previous_text = condition_on_previous_text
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

    def _transcribe(self, path: str, lang: str | None) -> list[RecognitionSpan]:
        self.load()
        with self._lock:
            return self._transcribe_locked(path, lang)

    def _transcribe_locked(self, path: str, lang: str | None) -> list[RecognitionSpan]:
        segments, info = self._model.transcribe(
            path, language=lang, vad_filter=True, beam_size=self._beam_size,
            condition_on_previous_text=self._condition_on_previous_text,
        )
        return [
            RecognitionSpan(
                start_ms=int(s.start * 1000),
                end_ms=int(s.end * 1000),
                text=s.text.strip(),
                lang=info.language,
            )
            for s in segments
            if s.text.strip()
        ]
