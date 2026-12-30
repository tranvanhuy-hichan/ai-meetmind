"""Mixes the microphones of a meeting into one raw sound file as the audio arrives."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from meetmind.integrations.speech.whisper_stream_client import SAMPLE_RATE

_BYTES = 2  # 16-bit mono
_GAP = SAMPLE_RATE // 2  # a microphone quieter than this long starts again at the present moment


class AudioMixer:
    """Chunks of one microphone follow each other without a seam; different microphones are added together.

    `at_s` is seconds since the recording started, at the moment the chunk arrived."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("w+b")
        self._next: dict[str, int] = {}  # microphone -> the sample its next chunk goes to

    def add(self, microphone: str, pcm: bytes, at_s: float) -> None:
        chunk = np.frombuffer(pcm, dtype=np.int16)
        arrived = max(0, int(at_s * SAMPLE_RATE) - len(chunk))
        start = self._next.get(microphone)
        if start is None or arrived - start > _GAP:
            start = arrived
        self._next[microphone] = start + len(chunk)

        self._file.seek(start * _BYTES)
        there = np.frombuffer(self._file.read(len(chunk) * _BYTES), dtype=np.int16)
        mixed = chunk.astype(np.int32)
        mixed[: len(there)] += there
        self._file.seek(start * _BYTES)
        self._file.write(np.clip(mixed, -32768, 32767).astype(np.int16).tobytes())

    def close(self, at_s: float) -> None:
        """Silence at the end is part of the recording."""
        end = max(int(at_s * SAMPLE_RATE), *self._next.values(), 0)
        self._file.truncate(end * _BYTES)
        self._file.close()
