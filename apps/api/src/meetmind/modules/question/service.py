"""Questions about one meeting, answered from what was said in it."""
from __future__ import annotations

import logging
import math

from meetmind.common.errors import Invalid
from meetmind.common.ports import LLM
from meetmind.common.text import fold
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.minutes.mappers.minutes import minutes_lines
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.minutes.services.minutes import format_transcript, label_segments
from meetmind.modules.question.model import Answer
from meetmind.modules.question.ports import Embedder
from meetmind.modules.question.repository import VectorRepository

log = logging.getLogger(__name__)

NOT_FOUND = "Không thấy trong cuộc họp này."
_MAX_QUESTION = 500
_CONTEXT_CHARS = 5000  # a small local model reads about this much well
_CLOSEST = 10
_NEIGHBOURS = 1  # the sentence before and after often carries the subject
_EMBED_BATCH = 64
_SCHEMA = {"type": "object", "required": ["answer", "evidence"]}
_CHECK_SCHEMA = {"type": "object", "required": ["answered"]}


class QuestionService:
    def __init__(
        self,
        transcript_repository: TranscriptRepository,
        minutes_repository: MinutesRepository,
        access: AccessService,
        llm: LLM,
        embedder: Embedder,
        vectors: VectorRepository,
    ):
        self._transcript_repository = transcript_repository
        self._minutes_repository = minutes_repository
        self._access = access
        self._llm = llm
        self._embedder = embedder
        self._vectors = vectors

    async def ask(self, meeting_id: str, user_id: str, question: str) -> Answer:
        await self._access.member(meeting_id, user_id)
        question = question.strip()
        if not question:
            raise Invalid("Hãy nhập câu hỏi")
        if len(question) > _MAX_QUESTION:
            raise Invalid(f"Câu hỏi dài quá {_MAX_QUESTION} ký tự")
        segments = [s for s in await self._transcript_repository.list_segments(meeting_id) if s.text.strip()]
        if not segments:
            raise Invalid("Cuộc họp chưa có lời nói nào để hỏi")
        labelled = label_segments(await self._relevant(meeting_id, question, segments))
        record = await self._minutes_repository.get_minutes(meeting_id)
        minutes = "\n".join(line for line in minutes_lines(record.minutes) if line) if record else ""
        raw = await self._llm.complete_json(
            "answer",
            {"question": question, "transcript": format_transcript(labelled), "minutes": minutes[:_CONTEXT_CHARS] or "-"},
            _SCHEMA,
        )
        answer = _checked(raw, dict(labelled))
        if answer.sources and not await self._is_in(question, answer.sources):
            return Answer(NOT_FOUND)
        return answer

    async def _is_in(self, question: str, sources: list[Segment]) -> bool:
        """A small model happily cites any line for something it knows by itself, so it is asked once more."""
        lines = "\n".join(f"{s.speaker}: {s.text}" for s in sources)
        verdict = await self._llm.complete_json("answer_check", {"question": question, "lines": lines}, _CHECK_SCHEMA)
        return verdict.get("answered") is True

    async def _relevant(self, meeting_id: str, question: str, segments: list[Segment]) -> list[Segment]:
        """All of a short meeting; of a long one the sentences closest to the question, in the order they were said."""
        if sum(len(s.text) for s in segments) <= _CONTEXT_CHARS:
            return segments
        try:
            scores = await self._by_meaning(meeting_id, question, segments)
        except Exception:
            log.exception("no embeddings; looking for the words of the question instead")
            scores = _by_words(question, segments)
        ranked = sorted(range(len(segments)), key=lambda i: scores[i], reverse=True)[:_CLOSEST]
        chosen: set[int] = set()
        size = 0
        for best in ranked:
            for i in range(max(0, best - _NEIGHBOURS), min(len(segments), best + _NEIGHBOURS + 1)):
                if i not in chosen and size + len(segments[i].text) <= _CONTEXT_CHARS:
                    chosen.add(i)
                    size += len(segments[i].text)
        return [segments[i] for i in sorted(chosen)]

    async def _by_meaning(self, meeting_id: str, question: str, segments: list[Segment]) -> list[float]:
        known = await self._vectors.load(meeting_id, self._embedder.model)
        missing = [s for s in segments if s.id not in known]
        for start in range(0, len(missing), _EMBED_BATCH):
            batch = missing[start : start + _EMBED_BATCH]
            vectors = await self._embedder.embed([s.text for s in batch])
            fresh = {segment.id: vector for segment, vector in zip(batch, vectors)}
            await self._vectors.save(meeting_id, self._embedder.model, fresh)
            known.update(fresh)
        [asked] = await self._embedder.embed([question])
        return [_cosine(asked, known[s.id]) for s in segments]


def _cosine(a: list[float], b: list[float]) -> float:
    length = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / length if length else 0.0


def _by_words(question: str, segments: list[Segment]) -> list[float]:
    wanted = set(fold(question).split())
    return [float(len(wanted & set(fold(s.text).split()))) for s in segments]


def _checked(raw: dict, labelled: dict[str, Segment]) -> Answer:
    """An answer is only as good as its sources: made-up labels are dropped, and without any there is no answer."""
    evidence = raw.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]
    labels = dict.fromkeys(str(item).strip().strip("[]") for item in evidence)
    sources = [labelled[label] for label in labels if label in labelled]
    text = str(raw.get("answer") or "").strip()
    if not text or not sources:
        return Answer(NOT_FOUND)
    return Answer(text, sources)
