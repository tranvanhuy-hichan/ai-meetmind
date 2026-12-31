from __future__ import annotations

import logging
import math
import re
from difflib import SequenceMatcher

from meetmind.common.errors import Invalid
from meetmind.common.ports import LLM
from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.minutes.models.minutes import Minutes
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.minutes.schemas.minutes import minutes_lines
from meetmind.modules.minutes.services.minutes import label_segments
from meetmind.modules.question.models.question import Answer
from meetmind.modules.question.ports.question import Embedder
from meetmind.modules.question.repositories.question import VectorRepository
from meetmind.modules.question.services.context import MeetingContext

log = logging.getLogger(__name__)

NOT_FOUND = "Không thấy trong cuộc họp này."
MAX_QUESTION_LENGTH = 500
DEFAULT_CONTEXT_CHARS = 5000    # what a small local model can take in
# Answers found outside the spoken lines have no sentence to point at.
SOURCES_WITHOUT_LINES = ("minutes", "documents", "chat", "polls", "members", "meeting")
BEST_SENTENCE_COUNT = 10
SENTENCES_AROUND = 1
EMBED_BATCH_SIZE = 64
ANSWER_SCHEMA = {"type": "object", "required": ["answer", "evidence"]}
ANSWER_CHECK_SCHEMA = {"type": "object", "required": ["answered"]}

# Common questions are answered from the stored data, because a small model often gets them wrong.
# All patterns read the question after fold(): lower case, without Vietnamese accents.
WHO_WAS_THERE = re.compile(
    r"((cuoc|buoi) hop (nay )?(bao gom|gom|co) (nhung )?ai( tham gia| tham du)?"
    r"|co (nhung )?ai (tham gia|tham du|du hop)( (cuoc|buoi) hop)?( nay)?"
    r"|(nhung )?ai (da )?(tham gia|tham du|du hop|phat bieu)( (cuoc|buoi) hop)?( nay)?)"
)
WHAT_SOMEONE_SAID = re.compile(r"(?P<name>.+?) (da )?(noi|phat bieu) (nhung )?gi( vay| the)?")
ASKS_DECISIONS = re.compile(
    r"(ket luan|quyet dinh)( (cua )?(cuoc|buoi) hop( nay)?)?( la)?( nhung)? (gi|the nao)"
    r"|((cuoc|buoi) hop( nay)? )?(da )?(chot|ket luan|quyet dinh)( duoc)?( nhung)? (gi|the nao)( (trong|o) (cuoc|buoi) hop( nay)?)?"
)
ASKS_TASKS = re.compile(r"ai (nhan|phu trach|lam) (viec|nhiem vu)? ?(gi|nao)")
ASKS_SUMMARY = re.compile(
    r"tom tat( (cuoc|buoi) hop)?( nay)?|(cuoc|buoi) hop( nay)? (noi|ban)( ve)?( nhung)? (gi|(noi dung|van de|chu de) (gi|nao))"
)
SAME_NAME_RATIO = 0.8    # lets a small typo through: "hhuy" is still "huy"
MAX_QUOTED_SENTENCES = 4


class QuestionService:
    def __init__(
        self,
        transcript_repository: TranscriptRepository,
        minutes_repository: MinutesRepository,
        access: AccessService,
        llm: LLM,
        embedder: Embedder,
        vectors: VectorRepository,
        context: MeetingContext,
        check_answers: bool = True,
        context_chars: int = DEFAULT_CONTEXT_CHARS,
    ):
        self._transcript_repository = transcript_repository
        self._minutes_repository = minutes_repository
        self._access = access
        self._llm = llm
        self._embedder = embedder
        self._vectors = vectors
        self._check_answers = check_answers
        self._context = context
        self._context_chars = context_chars

    async def ask(self, meeting_id: str, user_id: str, question: str) -> Answer:
        await self._access.require_member(meeting_id, user_id)
        question = self._clean_question(question)

        spoken_segments = await self._load_spoken_segments(meeting_id)
        member_names = await self._context.member_names(meeting_id)
        answer_from_names = _answer_from_names(question, spoken_segments, member_names)
        if answer_from_names is not None:
            return answer_from_names
        answer_from_minutes = await self._answer_from_minutes(meeting_id, question, spoken_segments)
        if answer_from_minutes is not None:
            return answer_from_minutes

        context_segments = await self._pick_context(meeting_id, question, spoken_segments)
        answer = await self._ask_model(meeting_id, question, context_segments)

        # The second look is for small local models; a strong one is turned down by it on summary questions.
        if not answer.sources or not self._check_answers:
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


    async def _answer_from_minutes(self, meeting_id: str, question: str, segments: list[Segment]) -> Answer | None:
        record = await self._minutes_repository.get_minutes(meeting_id)
        if record is None:
            return None
        return _read_minutes(question, record.minutes, segments)

    async def _pick_context(self, meeting_id: str, question: str, segments: list[Segment]) -> list[Segment]:
        if _total_length(segments) <= self._context_chars:
            return segments

        scores = await self._score_segments(meeting_id, question, segments)
        best_positions = _best_positions(scores)
        return _take_with_neighbours(segments, best_positions, self._context_chars)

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
            "transcript": _format_spoken_lines(labelled_segments),
            "minutes": await self._load_minutes_text(meeting_id),
            **await self._context.load(meeting_id),
        }
        reply = await self._llm.complete_json("answer", values, ANSWER_SCHEMA)
        return _read_answer(reply, dict(labelled_segments))

    async def _load_minutes_text(self, meeting_id: str) -> str:
        record = await self._minutes_repository.get_minutes(meeting_id)
        if record is None:
            return "-"

        lines = [line for line in minutes_lines(record.minutes) if line]
        text = "\n".join(lines)
        text = text[: self._context_chars]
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



def _answer_from_names(question: str, segments: list[Segment], member_names: list[str] | None = None) -> Answer | None:
    plain_question = fold(question).strip(" ?.!")
    if WHO_WAS_THERE.fullmatch(plain_question):
        return _list_speakers(segments, member_names)

    match = WHAT_SOMEONE_SAID.fullmatch(plain_question)
    if match is None:
        return None
    speaker = _find_speaker(match.group("name"), segments)
    if speaker is None:
        return None
    return _quote_speaker(speaker, segments)


def _list_speakers(segments: list[Segment], member_names: list[str] | None) -> Answer:
    first_segments: dict[str, Segment] = {}
    for segment in segments:
        first_segments.setdefault(segment.speaker, segment)

    names = ", ".join(first_segments)
    sources = list(first_segments.values())[:MAX_QUOTED_SENTENCES]
    text = f"Những người đã phát biểu trong cuộc họp: {names}."
    if member_names:
        text = f"Thành viên cuộc họp: {', '.join(member_names)}. {text}"
    return Answer(text, sources)


def _find_speaker(asked_name: str, segments: list[Segment]) -> str | None:
    matching_speakers = set()
    for segment in segments:
        for name_word in fold(segment.speaker).split():
            for asked_word in asked_name.split():
                if SequenceMatcher(None, name_word, asked_word).ratio() >= SAME_NAME_RATIO:
                    matching_speakers.add(segment.speaker)

    # Two people with that name: leave the question to the model.
    if len(matching_speakers) != 1:
        return None
    return matching_speakers.pop()


def _quote_speaker(speaker: str, segments: list[Segment]) -> Answer:
    own_segments = [segment for segment in segments if segment.speaker == speaker]
    sources = own_segments[-MAX_QUOTED_SENTENCES:]
    text = f"{speaker} đã nói {len(own_segments)} câu. Những câu gần nhất ở bên dưới."
    return Answer(text, sources)


def _read_minutes(question: str, minutes: Minutes, segments: list[Segment]) -> Answer | None:
    plain_question = fold(question).strip(" ?.!")

    if ASKS_DECISIONS.fullmatch(plain_question):
        if not minutes.decisions:
            return Answer("Biên bản không ghi kết luận hay quyết định nào.")
        lines = [decision.text for decision in minutes.decisions]
        segment_ids = [decision.evidence_segment_id for decision in minutes.decisions]
        return _answer_with_lines("Kết luận trong biên bản", lines, segment_ids, segments)

    if ASKS_TASKS.fullmatch(plain_question):
        if not minutes.action_items:
            return Answer("Biên bản không ghi việc nào được giao.")
        lines = []
        for action_item in minutes.action_items:
            owner = action_item.owner or "chưa rõ người làm"
            line = f"{action_item.task} ({owner})"
            if action_item.due_date:
                line = f"{line}, hạn {action_item.due_date}"
            lines.append(line)
        segment_ids = [action_item.evidence_segment_id for action_item in minutes.action_items]
        return _answer_with_lines("Việc được giao", lines, segment_ids, segments)

    if ASKS_SUMMARY.fullmatch(plain_question) and minutes.summary:
        return Answer(minutes.summary)

    return None


def _answer_with_lines(title: str, lines: list[str], segment_ids: list[str | None], segments: list[Segment]) -> Answer:
    sources = [segment for segment in segments if segment.id in segment_ids]
    text = f"{title}: " + "; ".join(lines) + "."
    return Answer(text, sources[:MAX_QUOTED_SENTENCES])


def _format_spoken_lines(labelled_segments: list[tuple[str, Segment]]) -> str:
    lines = []
    for label, segment in labelled_segments:
        minutes, seconds = divmod(segment.start_ms // 1000, 60)
        lines.append(f"[{label}] {segment.speaker}: {segment.text} ({minutes:02d}:{seconds:02d})")
    return "\n".join(lines)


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


def _take_with_neighbours(segments: list[Segment], best_positions: list[int], max_chars: int) -> list[Segment]:
    chosen_positions: set[int] = set()
    used_chars = 0

    for best in best_positions:
        first = max(0, best - SENTENCES_AROUND)
        last = min(len(segments) - 1, best + SENTENCES_AROUND)
        for position in range(first, last + 1):
            if position in chosen_positions:
                continue
            length = len(segments[position].text)
            if used_chars + length > max_chars:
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
    has_support = sources or reply.get("from") in SOURCES_WITHOUT_LINES
    if not text or not has_support:
        return Answer(NOT_FOUND)
    return Answer(text, sources)
