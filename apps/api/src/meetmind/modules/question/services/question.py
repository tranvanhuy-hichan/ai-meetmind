from __future__ import annotations

import logging
import math

from meetmind.common.errors import Invalid
from meetmind.common.ports import LLM
from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.minutes.schemas.minutes import minutes_lines
from meetmind.modules.minutes.services.minutes import format_transcript, label_segments
from meetmind.modules.question.models.question import Answer
from meetmind.modules.question.ports.question import Embedder
from meetmind.modules.question.repositories.question import VectorRepository

log = logging.getLogger(__name__)

NOT_FOUND = "Không thấy trong cuộc họp này."
MAX_QUESTION_LENGTH = 500
MAX_CONTEXT_CHARS = 5000
BEST_SENTENCE_COUNT = 10
SENTENCES_AROUND = 1
EMBED_BATCH_SIZE = 64
ANSWER_SCHEMA = {"type": "object", "required": ["answer", "evidence"]}
ANSWER_CHECK_SCHEMA = {"type": "object", "required": ["answered"]}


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
        await self._access.require_member(meeting_id, user_id)
        question = self._clean_question(question)

        spoken_segments = await self._load_spoken_segments(meeting_id)
        context_segments = await self._pick_context(meeting_id, question, spoken_segments)
        answer = await self._ask_model(meeting_id, question, context_segments)

        if not answer.sources:
            return answer
        is_correct = await self._double_check(question, answer.sources)
        if not is_correct:
            return Answer(NOT_FOUND)
        return answer


    def _clean_question(self, question: str) -> str:
        question = question.strip()
        if not question:
            raise Invalid("Hãy nhập câu hỏi")
        if len(question) > MAX_QUESTION_LENGTH:
            raise Invalid(f"Câu hỏi dài quá {MAX_QUESTION_LENGTH} ký tự")
        return question

    async def _load_spoken_segments(self, meeting_id: str) -> list[Segment]:
        segments = await self._transcript_repository.list_segments(meeting_id)

        spoken_segments = []
        for segment in segments:
            if segment.text.strip():
                spoken_segments.append(segment)

        if not spoken_segments:
            raise Invalid("Cuộc họp chưa có lời nói nào để hỏi")
        return spoken_segments


    async def _pick_context(self, meeting_id: str, question: str, segments: list[Segment]) -> list[Segment]:
        if _total_length(segments) <= MAX_CONTEXT_CHARS:
            return segments

        scores = await self._score_segments(meeting_id, question, segments)
        best_positions = _best_positions(scores)
        return _take_with_neighbours(segments, best_positions)

    async def _score_segments(self, meeting_id: str, question: str, segments: list[Segment]) -> list[float]:
        try:
            return await self._score_by_meaning(meeting_id, question, segments)
        except Exception:
            log.exception("no embeddings; looking for the words of the question instead")
            return _score_by_words(question, segments)

    async def _score_by_meaning(self, meeting_id: str, question: str, segments: list[Segment]) -> list[float]:
        vectors_by_id = await self._load_vectors(meeting_id, segments)
        [question_vector] = await self._embedder.embed([question])

        scores = []
        for segment in segments:
            score = _similarity(question_vector, vectors_by_id[segment.id])
            scores.append(score)
        return scores

    async def _load_vectors(self, meeting_id: str, segments: list[Segment]) -> dict[str, list[float]]:
        model = self._embedder.model
        vectors_by_id = await self._vectors.load(meeting_id, model)
        new_segments = [segment for segment in segments if segment.id not in vectors_by_id]

        for start in range(0, len(new_segments), EMBED_BATCH_SIZE):
            batch = new_segments[start : start + EMBED_BATCH_SIZE]
            texts = [segment.text for segment in batch]
            vectors = await self._embedder.embed(texts)

            batch_vectors = {}
            for segment, vector in zip(batch, vectors):
                batch_vectors[segment.id] = vector

            await self._vectors.save(meeting_id, model, batch_vectors)
            vectors_by_id.update(batch_vectors)
        return vectors_by_id


    async def _ask_model(self, meeting_id: str, question: str, segments: list[Segment]) -> Answer:
        labelled_segments = label_segments(segments)
        values = {
            "question": question,
            "transcript": format_transcript(labelled_segments),
            "minutes": await self._load_minutes_text(meeting_id),
        }
        reply = await self._llm.complete_json("answer", values, ANSWER_SCHEMA)
        return _read_answer(reply, dict(labelled_segments))

    async def _load_minutes_text(self, meeting_id: str) -> str:
        record = await self._minutes_repository.get_minutes(meeting_id)
        if record is None:
            return "-"

        lines = [line for line in minutes_lines(record.minutes) if line]
        text = "\n".join(lines)
        text = text[:MAX_CONTEXT_CHARS]
        if not text:
            return "-"
        return text


    async def _double_check(self, question: str, sources: list[Segment]) -> bool:
        lines = []
        for segment in sources:
            lines.append(f"{segment.speaker}: {segment.text}")
        values = {"question": question, "lines": "\n".join(lines)}

        verdict = await self._llm.complete_json("answer_check", values, ANSWER_CHECK_SCHEMA)
        return verdict.get("answered") is True



def _total_length(segments: list[Segment]) -> int:
    total = 0
    for segment in segments:
        total += len(segment.text)
    return total


def _similarity(first: list[float], second: list[float]) -> float:
    first_length = math.sqrt(sum(number * number for number in first))
    second_length = math.sqrt(sum(number * number for number in second))
    if first_length == 0 or second_length == 0:
        return 0.0
    dot_product = sum(a * b for a, b in zip(first, second))
    return dot_product / (first_length * second_length)


def _score_by_words(question: str, segments: list[Segment]) -> list[float]:
    question_words = set(fold(question).split())

    scores = []
    for segment in segments:
        segment_words = set(fold(segment.text).split())
        shared_words = question_words & segment_words
        scores.append(float(len(shared_words)))
    return scores


def _best_positions(scores: list[float]) -> list[int]:
    def score_at(position: int) -> float:
        return scores[position]

    positions = sorted(range(len(scores)), key=score_at, reverse=True)
    return positions[:BEST_SENTENCE_COUNT]


def _take_with_neighbours(segments: list[Segment], best_positions: list[int]) -> list[Segment]:
    chosen_positions: set[int] = set()
    used_chars = 0

    for best in best_positions:
        first = max(0, best - SENTENCES_AROUND)
        last = min(len(segments) - 1, best + SENTENCES_AROUND)
        for position in range(first, last + 1):
            if position in chosen_positions:
                continue
            length = len(segments[position].text)
            if used_chars + length > MAX_CONTEXT_CHARS:
                continue
            chosen_positions.add(position)
            used_chars += length

    return [segments[position] for position in sorted(chosen_positions)]


def _read_answer(reply: dict, segments_by_label: dict[str, Segment]) -> Answer:
    labels = reply.get("evidence") or []
    if isinstance(labels, str):
        labels = [labels]

    sources = []
    for label in labels:
        label = str(label).strip().strip("[]")
        segment = segments_by_label.get(label)
        if segment is not None and segment not in sources:
            sources.append(segment)

    text = str(reply.get("answer") or "").strip()
    if not text or not sources:
        return Answer(NOT_FOUND)
    return Answer(text, sources)
