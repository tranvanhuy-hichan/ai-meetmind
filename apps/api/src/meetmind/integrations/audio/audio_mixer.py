from __future__ import annotations

from pathlib import Path

import numpy as np

from meetmind.integrations.speech.whisper_stream_client import SAMPLE_RATE

_BYTES = 2                 # 16-bit mono
_GAP = SAMPLE_RATE // 2    # a microphone quieter than this long starts again at the present moment


class AudioMixer:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("w+b")
        self._next_sample: dict[str, int] = {}    # microphone -> the sample its next chunk goes to

    def add(self, microphone: str, pcm: bytes, at_s: float) -> None:
        chunk = np.frombuffer(pcm, dtype=np.int16)
        start = self._place_chunk(microphone, len(chunk), at_s)
        self._mix_into_file(chunk, start)

    def close(self, at_s: float) -> None:
        end = max(int(at_s * SAMPLE_RATE), 0)
        for next_sample in self._next_sample.values():
            end = max(end, next_sample)
        self._file.truncate(end * _BYTES)
        self._file.close()

    def _place_chunk(self, microphone: str, length: int, at_s: float) -> int:
        arrived = max(0, int(at_s * SAMPLE_RATE) - length)
        start = self._next_sample.get(microphone)
        if start is None or arrived - start > _GAP:
            start = arrived
        self._next_sample[microphone] = start + length
        return start

    def _mix_into_file(self, chunk: np.ndarray, start: int) -> None:
        self._file.seek(start * _BYTES)
        stored_bytes = self._file.read(len(chunk) * _BYTES)
        stored = np.frombuffer(stored_bytes, dtype=np.int16)

        mixed = chunk.astype(np.int32)
        mixed[: len(stored)] += stored
        clipped = np.clip(mixed, -32768, 32767).astype(np.int16)

        self._file.seek(start * _BYTES)
        self._file.write(clipped.tobytes())
