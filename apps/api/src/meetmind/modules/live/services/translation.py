from __future__ import annotations

import asyncio
import logging
from collections import deque

from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.live.ports.live import Translator
from meetmind.modules.live.models.transcript import Segment

log = logging.getLogger(__name__)

BACKFILL_CONTEXT_SIZE = 3
FINISHED_MEMORY_SIZE = 1000


class TranslationService:
    def __init__(
        self,
        translator: Translator,
        transcript_repository: TranscriptRepository,
        bus: EventBus,
        max_concurrency: int = 4,
        partials: bool = True,
        min_partial_chars: int = 4,
    ):
        self._translator = translator
        self._transcript_repository = transcript_repository
        self._bus = bus
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._partials = partials
        self._min_partial_chars = min_partial_chars
        self._waiting: dict[tuple[str, str], Segment] = {}    # (segment, language) -> newest text not yet translated
        self._finished: set[str] = set()                      # segments whose final translation has started
        self._finished_order: deque[str] = deque(maxlen=FINISHED_MEMORY_SIZE)

    async def translate_partial(self, segment: Segment, lang: str, context: list[Segment] | None = None) -> None:
        if not self._partials:
            return
        if segment.lang == lang:
            return
        if len(segment.text.strip()) < self._min_partial_chars:
            return

        key = (segment.id, lang)
        is_already_running = key in self._waiting
        self._waiting[key] = segment
        if is_already_running:
            return    # the running call comes back for this newer text

        try:
            await self._translate_latest(key, lang, context)
        except Exception:
            log.exception("live translation failed for %s -> %s", segment.id, lang)
        finally:
            self._waiting.pop(key, None)

    async def translate_and_publish(self, segment: Segment, lang: str, context: list[Segment] | None = None) -> None:
        self._mark_finished(segment.id)
        if not segment.text.strip():
            return
        if segment.lang == lang:
            return

        try:
            result = await self._translate_one(segment, lang, context)
            await self._transcript_repository.save_translation(result)
            await self._publish(segment, lang, result.text, partial=False)
        except Exception:
            log.exception("translation failed for %s -> %s", segment.id, lang)

    async def backfill(self, meeting_id: str, lang: str, limit: int = 50) -> None:
        segments = await self._transcript_repository.list_segments(meeting_id)
        translated = await self._transcript_repository.list_translations(meeting_id, lang)

        missing_segments = []
        for segment in segments:
            if segment.lang != lang and segment.id not in translated:
                missing_segments.append(segment)
        latest_missing = missing_segments[-limit:]

        for position, segment in enumerate(latest_missing):
            context_start = max(0, position - BACKFILL_CONTEXT_SIZE)
            context = latest_missing[context_start:position]
            await self.translate_and_publish(segment, lang, context)

    async def _translate_latest(self, key: tuple[str, str], lang: str, context: list[Segment] | None) -> None:
        segment_id = key[0]
        while True:
            current = self._waiting[key]
            result = await self._translate_one(current, lang, context)
            if segment_id in self._finished:
                return    # the sentence is complete: its final translation owns the display now
            await self._publish(current, lang, result.text, partial=True)
            if self._waiting[key] is current:
                return    # no newer text arrived while translating

    async def _translate_one(self, segment: Segment, lang: str, context: list[Segment] | None):
        async with self._semaphore:
            results = await self._translator.translate([segment], lang, context)
        return results[0]

    async def _publish(self, segment: Segment, lang: str, text: str, partial: bool) -> None:
        event = {
            "type": "segment.translation",
            "segment_id": segment.id,
            "lang": lang,
            "text": text,
            "partial": partial,
            "source_text": segment.text,
        }
        topic = meeting_topic(segment.meeting_id)
        await self._bus.publish(topic, event)

    def _mark_finished(self, segment_id: str) -> None:
        if segment_id in self._finished:
            return
        if len(self._finished_order) == self._finished_order.maxlen:
            oldest_id = self._finished_order[0]
            self._finished.discard(oldest_id)
        self._finished_order.append(segment_id)
        self._finished.add(segment_id)
