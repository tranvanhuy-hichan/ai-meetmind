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
        level = _level(pcm)
        history = self._levels.setdefault(microphone, deque())
        history.append((now_s, level))
        self._forget_old_levels(now_s)

        loudest_by_microphone = {}
        for name, heard in self._levels.items():
            values = [value for _, value in heard]
            loudest_by_microphone[name] = max(values, default=0.0)

        loudest_of_all = max(loudest_by_microphone.values())
        return loudest_by_microphone[microphone] >= loudest_of_all * _RATIO

    def _forget_old_levels(self, now_s: float) -> None:
        for heard in self._levels.values():
            while heard and now_s - heard[0][0] > _WINDOW_S:
                heard.popleft()


def _level(pcm: bytes) -> float:
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return 0.0
    return float(np.sqrt(np.mean(samples * samples)))
