from __future__ import annotations

import json
import logging
import uuid
from dataclasses import replace
from datetime import date, datetime, timezone
from typing import Any

from meetmind.common.dates import local_date, parse_due_date
from meetmind.common.errors import Invalid
from meetmind.common.ports import LLM
from meetmind.common.text import fold
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.minutes.schemas.minutes import minutes_from_dict
from meetmind.modules.minutes.models.minutes import ActionItem, Minutes, MinutesRecord
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.task.models.task import Task
from meetmind.modules.task.repositories.task import TaskRepository

log = logging.getLogger(__name__)

MINUTES_SCHEMA = {"required": ["summary", "topics", "decisions", "action_items"]}
# room taken in the prompt by the label and punctuation around one sentence
LINE_EXTRA_CHARS = 12

Labelled = list[tuple[str, Segment]]


class MinutesService:
    def __init__(
        self,
        meeting_repository: MeetingRepository,
        transcript_repository: TranscriptRepository,
        minutes_repository: MinutesRepository,
        llm: LLM,
        tasks: TaskRepository,
        chunk_chars: int = 6000,
        output_lang: str = "Vietnamese",
    ):
        self._meeting_repository = meeting_repository
        self._transcript_repository = transcript_repository
        self._minutes_repository = minutes_repository
        self._llm = llm
        self._tasks = tasks
        self._chunk_chars = chunk_chars
        self._output_lang = output_lang

    async def generate(self, meeting_id: str) -> MinutesRecord:
        segments = await self._transcript_repository.list_segments(meeting_id)
        if not segments:
            raise Invalid("Chưa có transcript để tạo biên bản")

        labelled_segments = label_segments(segments)
        summary = await self._summarize(labelled_segments)

        ids_by_label = {label: segment.id for label, segment in labelled_segments}
        summary_with_ids = _restore_ids(summary, ids_by_label)
        valid_ids = {segment.id for segment in segments}
        minutes = minutes_from_dict(summary_with_ids, valid_ids)

        return await self._save(meeting_id, minutes, "draft")

    async def get(self, meeting_id: str) -> MinutesRecord | None:
        return await self._minutes_repository.get_minutes(meeting_id)

    async def update(self, meeting_id: str, data: dict[str, Any], status: str) -> MinutesRecord:
        if status not in ("draft", "final"):
            raise Invalid("Trạng thái không hợp lệ")

        segments = await self._transcript_repository.list_segments(meeting_id)
        valid_ids = {segment.id for segment in segments}
        minutes = minutes_from_dict(data, valid_ids)

        return await self._save(meeting_id, minutes, status)

    async def track_older_minutes(self) -> None:
        records = await self._minutes_repository.list_untracked_minutes()
        for record in records:
            try:
                await self._save(record.meeting_id, record.minutes, record.status, record.updated_at)
            except Exception:
                log.exception("could not track the minutes of %s", record.meeting_id)

    async def _summarize(self, labelled_segments: Labelled) -> dict[str, Any]:
        partial_summaries = []
        for chunk in _split_into_chunks(labelled_segments, self._chunk_chars):
            values = {"transcript": format_transcript(chunk), "output_lang": self._output_lang}
            partial_summary = await self._llm.complete_json("minutes_map", values, MINUTES_SCHEMA)
            partial_summaries.append(partial_summary)

        if len(partial_summaries) == 1:
            return partial_summaries[0]

        partials_text = json.dumps(partial_summaries, ensure_ascii=False)
        values = {"partials": partials_text, "output_lang": self._output_lang}
        return await self._llm.complete_json("minutes_reduce", values, MINUTES_SCHEMA)

    async def _save(self, meeting_id: str, minutes: Minutes, status: str, updated_at: datetime | None = None) -> MinutesRecord:
        known_tasks = await self._tasks.list_for(meeting_id)
        minutes.action_items = identify_items(minutes.action_items, known_tasks)

        tasks = await self._to_tasks(meeting_id, minutes.action_items)
        await self._tasks.replace(meeting_id, tasks)

        return await self._minutes_repository.save_minutes(meeting_id, minutes, status, updated_at)

    async def _to_tasks(self, meeting_id: str, items: list[ActionItem]) -> list[Task]:
        meeting = await self._meeting_repository.get_meeting(meeting_id)
        participants = await self._meeting_repository.list_participants(meeting_id)
        said_on = _meeting_date(meeting)

        tasks = []
        for position, item in enumerate(items):
            owner_id = find_owner(item.owner, participants)
            due_on = parse_due_date(item.due_date, said_on)
            task = Task(
                id=item.id,
                meeting_id=meeting_id,
                task=item.task,
                owner=item.owner,
                owner_id=owner_id,
                due_date=item.due_date,
                due_on=due_on,
                position=position,
            )
            tasks.append(task)
        return tasks


def label_segments(segments: list[Segment]) -> Labelled:
    labelled_segments: Labelled = []
    for number, segment in enumerate(segments, 1):
        labelled_segments.append((f"L{number}", segment))
    return labelled_segments


def format_transcript(labelled: Labelled) -> str:
    lines = []
    for label, segment in labelled:
        lines.append(f"[{label}] {segment.speaker}: {segment.text}")
    return "\n".join(lines)


def find_owner(owner: str, participants: list[Participant]) -> str | None:
    wanted_name = fold(owner)
    if not wanted_name:
        return None

    exact_matches = []
    last_name_matches = []
    for participant in participants:
        name = fold(participant.name)
        if name == wanted_name:
            exact_matches.append(participant.user_id)
        if name.endswith(f" {wanted_name}"):
            last_name_matches.append(participant.user_id)

    candidates = exact_matches
    if not candidates:
        candidates = last_name_matches
    if len(candidates) != 1:
        return None
    return candidates[0]


def identify_items(items: list[ActionItem], known: list[Task]) -> list[ActionItem]:
    unclaimed_words = {task.id: fold(task.task) for task in known}

    identified_items = []
    for item in items:
        if item.id in unclaimed_words:
            task_id = item.id
        else:
            item_words = fold(item.task)
            task_id = _find_by_words(unclaimed_words, item_words)
        if task_id is None:
            task_id = uuid.uuid4().hex[:12]

        unclaimed_words.pop(task_id, None)
        identified_items.append(replace(item, id=task_id))
    return identified_items


def _split_into_chunks(labelled_segments: Labelled, max_chars: int) -> list[Labelled]:
    chunks: list[Labelled] = []
    current_chunk: Labelled = []
    current_size = 0

    for label, segment in labelled_segments:
        line_size = len(segment.text) + len(segment.speaker) + LINE_EXTRA_CHARS
        if current_chunk and current_size + line_size > max_chars:
            chunks.append(current_chunk)
            current_chunk = []
            current_size = 0
        current_chunk.append((label, segment))
        current_size += line_size

    if current_chunk:
        chunks.append(current_chunk)
    return chunks


def _restore_ids(summary: dict[str, Any], ids_by_label: dict[str, str]) -> dict[str, Any]:
    result = dict(summary)
    result["decisions"] = _restore_item_ids(summary.get("decisions"), ids_by_label)
    result["action_items"] = _restore_item_ids(summary.get("action_items"), ids_by_label)
    return result


def _restore_item_ids(items: Any, ids_by_label: dict[str, str]) -> list[Any]:
    if not isinstance(items, list):
        return []

    restored_items = []
    for item in items:
        if isinstance(item, dict):
            item = dict(item)
            label = str(item.get("evidence_segment_id", "")).strip()
            item["evidence_segment_id"] = ids_by_label.get(label)
        restored_items.append(item)
    return restored_items


def _meeting_date(meeting: Meeting | None) -> date:
    held_at = None
    if meeting is not None:
        held_at = meeting.started_at
        if held_at is None:
            held_at = meeting.created_at
    if held_at is None:
        held_at = datetime.now(timezone.utc)
    return local_date(held_at)


def _find_by_words(unclaimed_words: dict[str, str], words: str) -> str | None:
    for task_id, task_words in unclaimed_words.items():
        if task_words == words:
            return task_id
    return None
