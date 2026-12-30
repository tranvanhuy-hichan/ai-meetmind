"""Incremental PCM recognition. Audio ingestion never waits for model inference.

Each utterance keeps one id across partial revisions and its final result. When
inference falls behind, intermediate partials are coalesced, not queued as audio copies.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from meetmind_speech.models import RecognitionSpan

Decode = Callable[[bytes, str | None], Awaitable[list[RecognitionSpan]]]
RATE = 16000
BYTES_PER_SECOND = RATE * 2


@dataclass
class Utterance:
    speaker: str
    start_ms: int
    id: str = field(default_factory=lambda: 'seg_' + uuid.uuid4().hex)
    pcm: bytearray = field(default_factory=bytearray)
    decoded_bytes: int = 0
    text: str = ''
    language: str = ''
    final: bool = False
    last_speech: float = field(default_factory=time.monotonic)
    last_decode: float = 0


class RealtimeSession:
    def __init__(self, decode: Decode, language: str | None = None, interval: float = .35,
                 silence: float = .6, max_seconds: float = 12, final_decode: Decode | None = None):
        self.decode, self.language = decode, language
        self.final_decode = final_decode or decode
        self.interval, self.silence, self.max_seconds = interval, silence, max_seconds
        self.token = uuid.uuid4().hex
        self.active: dict[str, Utterance] = {}
        self.preroll: dict[str, bytes] = {}
        self.finals: deque[Utterance] = deque()
        self.events: deque[dict] = deque(maxlen=4096)
        self.seq = 0
        self.base_ts: int | None = None
        self.finishing = self.finished = False
        self.error = ''
        self.last_access = time.monotonic()
        self.audio_bytes = 0
        self.connections = 0
        self.wake = asyncio.Event()
        self.task = asyncio.create_task(self._work())

    def feed(self, speaker_id: str, speaker_name: str, pcm: bytes, timestamp_ms: int) -> None:
        if self.finishing or self.error:
            raise ValueError('Audio session has ended')
        if not pcm or len(pcm) % 2 or len(pcm) > BYTES_PER_SECOND * 2:
            raise ValueError('Expected at most two seconds of mono PCM16 at 16 kHz')
        self.audio_bytes += len(pcm)
        if speaker_id not in self.preroll and len(self.preroll) >= 32:
            raise ValueError('Too many speakers in one audio session')
        import numpy as np
        samples = np.frombuffer(pcm, dtype='<i2').astype(np.float32)
        speech = float(np.sqrt(np.mean(samples * samples))) / 32768 >= .008
        now = time.monotonic()
        chunk_start = timestamp_ms - int(len(pcm) / BYTES_PER_SECOND * 1000)
        if self.base_ts is None:
            self.base_ts = chunk_start
        current = self.active.get(speaker_id)
        if current is None and speech:
            prefix = self.preroll.get(speaker_id, b'')
            current = Utterance(speaker_name, max(0, chunk_start - self.base_ts - len(prefix) * 1000 // BYTES_PER_SECOND))
            current.pcm.extend(prefix)
            self.active[speaker_id] = current
        if current is not None:
            current.speaker = speaker_name
            current.pcm.extend(pcm)
            if speech:
                current.last_speech = now
            if len(current.pcm) >= self.max_seconds * BYTES_PER_SECOND or now - current.last_speech >= self.silence:
                self._finalize(speaker_id)
        # Pre-roll is silence preceding a new utterance, never the tail of a previous phrase.
        self.preroll[speaker_id] = ((self.preroll.get(speaker_id, b'') + pcm)[-6400:]
                                   if current is None and not speech else b'')
        self.wake.set()

    def _finalize(self, speaker_id: str) -> None:
        utterance = self.active.pop(speaker_id, None)
        if utterance is not None:
            if len(self.finals) >= 64:
                self.error = 'Whisper cannot keep up with incoming audio'
                self.wake.set()
                raise RuntimeError('Whisper cannot keep up with incoming audio')
            utterance.final = True
            self.finals.append(utterance)
            self.preroll[speaker_id] = b''

    def flush(self, finish: bool = False) -> None:
        for speaker_id in list(self.active):
            self._finalize(speaker_id)
        self.finishing = self.finishing or finish
        self.wake.set()

    def read(self, after: int) -> dict:
        self.last_access = time.monotonic()
        if self.events and after < self.events[0]['seq'] - 1:
            raise ValueError('Transcript cursor expired')
        return {'events': [e for e in self.events if e['seq'] > after],
                'cursor': self.seq, 'finished': self.finished, 'error': self.error,
                'audio_received_ms': self.audio_bytes * 1000 // BYTES_PER_SECOND,
                'connected': self.connections > 0}

    async def close(self) -> None:
        self.finishing = True
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def _work(self) -> None:
        try:
            while True:
                if self.error:
                    self.finished = True
                    return
                now = time.monotonic()
                for speaker_id, utterance in list(self.active.items()):
                    if now - utterance.last_speech >= self.silence:
                        self._finalize(speaker_id)
                if self.finals:
                    utterance = self.finals.popleft()
                    final = True
                else:
                    ready = [u for u in self.active.values() if len(u.pcm) >= BYTES_PER_SECOND * .5
                             and len(u.pcm) > u.decoded_bytes and now - u.last_decode >= self.interval]
                    utterance = min(ready, key=lambda u: u.last_decode) if ready else None
                    final = False
                if utterance is None:
                    if self.finishing:
                        self.finished = True
                        return
                    self.wake.clear()
                    try:
                        await asyncio.wait_for(self.wake.wait(), timeout=self.interval)
                    except TimeoutError:
                        pass
                    continue
                pcm = bytes(utterance.pcm)
                segments = await (self.final_decode if final else self.decode)(pcm, self.language)
                text = ' '.join(s.text for s in segments).strip()
                lang = segments[0].lang if segments else (utterance.language or self.language or '')
                utterance.decoded_bytes = len(pcm)
                utterance.last_decode = time.monotonic()
                if not text and not final:
                    continue  # an uncertain interim decode must not erase the words already shown
                if text != utterance.text or (final and (text or utterance.text)):
                    utterance.text, utterance.language = text, lang
                    self.seq += 1
                    self.events.append({'seq': self.seq, 'segment': {
                        'id': utterance.id, 'meeting_id': '', 'speaker': utterance.speaker,
                        'start_ms': utterance.start_ms,
                        'spoken_at_ms': self.base_ts + utterance.start_ms,
                        'end_ms': utterance.start_ms + len(pcm) * 1000 // BYTES_PER_SECOND,
                        'text': text, 'lang': lang, 'is_final': final, 'source': 'whisper',
                    }})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.error = str(exc)
            self.finished = True
