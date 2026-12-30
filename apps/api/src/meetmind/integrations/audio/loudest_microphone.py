"""For people in one room with a device each: only the microphone somebody is talking into is heard."""
from __future__ import annotations

from collections import deque

import numpy as np

# chunks of different devices arrive unevenly, so loudness is compared over a short stretch
_WINDOW_S = 0.5
# a microphone this much quieter than the loudest one is hearing somebody else (half: -6 dB)
_RATIO = 0.5


class LoudestMicrophone:
    def __init__(self) -> None:
        self._levels: dict[str, deque[tuple[float, float]]] = {}

    def keeps(self, microphone: str, pcm: bytes, now_s: float) -> bool:
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        level = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
        self._levels.setdefault(microphone, deque()).append((now_s, level))
        for heard in self._levels.values():
            while heard and now_s - heard[0][0] > _WINDOW_S:
                heard.popleft()
        loudest = {name: max((value for _, value in heard), default=0.0) for name, heard in self._levels.items()}
        return loudest[microphone] >= max(loudest.values()) * _RATIO
