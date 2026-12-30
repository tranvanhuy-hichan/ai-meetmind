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
MAX_CHUNK_BYTES = BYTES_PER_SECOND * 2
MIN_DECODE_BYTES = BYTES_PER_SECOND * .5
PREROLL_BYTES = 6400
SPEECH_LEVEL = .008    # loudness (RMS, 0 to 1) from which a chunk counts as speech
MAX_SPEAKERS = 32
MAX_PENDING_FINALS = 64
MAX_EVENTS = 4096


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
        self.decode = decode
        self.language = language
        if final_decode is None:
            final_decode = decode
        self.final_decode = final_decode
        self.interval = interval
        self.silence = silence
        self.max_seconds = max_seconds
        self.token = uuid.uuid4().hex
        self.active: dict[str, Utterance] = {}
        self.preroll: dict[str, bytes] = {}
        self.finals: deque[Utterance] = deque()
        self.events: deque[dict] = deque(maxlen=MAX_EVENTS)
        self.seq = 0
        self.base_ts: int | None = None
        self.finishing = False
        self.finished = False
        self.error = ''
        self.last_access = time.monotonic()
        self.audio_bytes = 0
        self.connections = 0
        self.wake = asyncio.Event()
        self.task = asyncio.create_task(self._work())

    def feed(self, speaker_id: str, speaker_name: str, pcm: bytes, timestamp_ms: int) -> None:
        self._check_audio(pcm)
        self.audio_bytes += len(pcm)
        if speaker_id not in self.preroll and len(self.preroll) >= MAX_SPEAKERS:
            raise ValueError('Too many speakers in one audio session')

        speech = _is_speech(pcm)
        now = time.monotonic()
        chunk_duration_ms = int(len(pcm) / BYTES_PER_SECOND * 1000)
        chunk_start = timestamp_ms - chunk_duration_ms
        if self.base_ts is None:
            self.base_ts = chunk_start

        current = self.active.get(speaker_id)
        if current is None and speech:
            current = self._start_utterance(speaker_id, speaker_name, chunk_start)

        if current is not None:
            current.speaker = speaker_name
            current.pcm.extend(pcm)
            if speech:
                current.last_speech = now
            too_long = len(current.pcm) >= self.max_seconds * BYTES_PER_SECOND
            went_silent = now - current.last_speech >= self.silence
            if too_long or went_silent:
                self._finalize(speaker_id)

        # Pre-roll is silence preceding a new utterance, never the tail of a previous phrase.
        if current is None and not speech:
            previous_audio = self.preroll.get(speaker_id, b'')
            self.preroll[speaker_id] = (previous_audio + pcm)[-PREROLL_BYTES:]
        else:
            self.preroll[speaker_id] = b''
        self.wake.set()

    def flush(self, finish: bool = False) -> None:
        for speaker_id in list(self.active):
            self._finalize(speaker_id)
        if finish:
            self.finishing = True
        self.wake.set()

    def read(self, after: int) -> dict:
        self.last_access = time.monotonic()
        if self.events and after < self.events[0]['seq'] - 1:
            raise ValueError('Transcript cursor expired')

        new_events = [event for event in self.events if event['seq'] > after]
        audio_received_ms = self.audio_bytes * 1000 // BYTES_PER_SECOND
        return {
            'events': new_events,
            'cursor': self.seq,
            'finished': self.finished,
            'error': self.error,
            'audio_received_ms': audio_received_ms,
            'connected': self.connections > 0,
        }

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
                self._finalize_silent_speakers(now)
                utterance, final = self._next_utterance(now)

                if utterance is None:
                    if self.finishing:
                        self.finished = True
                        return
                    await self._wait_for_audio()
                    continue

                await self._decode_utterance(utterance, final)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.error = str(exc)
            self.finished = True

    def _check_audio(self, pcm: bytes) -> None:
        if self.finishing or self.error:
            raise ValueError('Audio session has ended')
        if not pcm or len(pcm) % 2 or len(pcm) > MAX_CHUNK_BYTES:
            raise ValueError('Expected at most two seconds of mono PCM16 at 16 kHz')

    def _start_utterance(self, speaker_id: str, speaker_name: str, chunk_start: int) -> Utterance:
        prefix = self.preroll.get(speaker_id, b'')
        prefix_duration_ms = len(prefix) * 1000 // BYTES_PER_SECOND
        start_ms = max(0, chunk_start - self.base_ts - prefix_duration_ms)

        utterance = Utterance(speaker_name, start_ms)
        utterance.pcm.extend(prefix)
        self.active[speaker_id] = utterance
        return utterance

    def _finalize(self, speaker_id: str) -> None:
        utterance = self.active.pop(speaker_id, None)
        if utterance is None:
            return

        if len(self.finals) >= MAX_PENDING_FINALS:
            self.error = 'Whisper cannot keep up with incoming audio'
            self.wake.set()
            raise RuntimeError('Whisper cannot keep up with incoming audio')
        utterance.final = True
        self.finals.append(utterance)
        self.preroll[speaker_id] = b''

    def _finalize_silent_speakers(self, now: float) -> None:
        for speaker_id, utterance in list(self.active.items()):
            if now - utterance.last_speech >= self.silence:
                self._finalize(speaker_id)

    def _next_utterance(self, now: float) -> tuple[Utterance | None, bool]:
        # Finished sentences go first, then the draft that has waited longest.
        if self.finals:
            return self.finals.popleft(), True

        ready = []
        for utterance in self.active.values():
            long_enough = len(utterance.pcm) >= MIN_DECODE_BYTES
            has_new_audio = len(utterance.pcm) > utterance.decoded_bytes
            waited_enough = now - utterance.last_decode >= self.interval
            if long_enough and has_new_audio and waited_enough:
                ready.append(utterance)

        if not ready:
            return None, False
        oldest = min(ready, key=lambda utterance: utterance.last_decode)
        return oldest, False

    async def _wait_for_audio(self) -> None:
        self.wake.clear()
        try:
            await asyncio.wait_for(self.wake.wait(), timeout=self.interval)
        except TimeoutError:
            pass

    async def _decode_utterance(self, utterance: Utterance, final: bool) -> None:
        pcm = bytes(utterance.pcm)
        if final:
            segments = await self.final_decode(pcm, self.language)
        else:
            segments = await self.decode(pcm, self.language)

        texts = [segment.text for segment in segments]
        text = ' '.join(texts).strip()
        if segments:
            language = segments[0].lang
        else:
            language = utterance.language or self.language or ''

        utterance.decoded_bytes = len(pcm)
        utterance.last_decode = time.monotonic()

        if not text and not final:
            return    # an uncertain interim decode must not erase the words already shown

        changed = text != utterance.text
        # A final result is sent even with unchanged words, so that the sentence is marked as final.
        confirmed = final and (text or utterance.text)
        if changed or confirmed:
            utterance.text = text
            utterance.language = language
            self._add_event(utterance, len(pcm), final)

    def _add_event(self, utterance: Utterance, pcm_bytes: int, final: bool) -> None:
        self.seq += 1
        duration_ms = pcm_bytes * 1000 // BYTES_PER_SECOND
        segment = {
            'id': utterance.id,
            'meeting_id': '',
            'speaker': utterance.speaker,
            'start_ms': utterance.start_ms,
            'spoken_at_ms': self.base_ts + utterance.start_ms,
            'end_ms': utterance.start_ms + duration_ms,
            'text': utterance.text,
            'lang': utterance.language,
            'is_final': final,
            'source': 'whisper',
        }
        self.events.append({'seq': self.seq, 'segment': segment})


def _is_speech(pcm: bytes) -> bool:
    import numpy as np

    samples = np.frombuffer(pcm, dtype='<i2').astype(np.float32)
    mean_square = np.mean(samples * samples)
    loudness = float(np.sqrt(mean_square)) / 32768
    return loudness >= SPEECH_LEVEL
