from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, replace
from datetime import datetime, timezone
from typing import Any

from meetmind.common.errors import Invalid
from meetmind.common.dates import local_date, parse_due_date
from meetmind.domain.models import ActionItem, Decision, Minutes, MinutesRecord, Participant, Segment
from meetmind.modules.task.task_model import Task
from meetmind.common.text import fold
from meetmind.common.ports import LLM
from meetmind.application.ports import Repository
from meetmind.modules.task.task_ports import TaskRepository

log = logging.getLogger(__name__)

MINUTES_SCHEMA = {"required": ["summary", "topics", "decisions", "action_items"]}


Labelled = list[tuple[str, Segment]]


def label_segments(segments: list[Segment]) -> Labelled:
    """Short ids (L1, L2, ...) for the prompt: a small model cites these reliably, unlike long random ids."""
    return [(f"L{i}", s) for i, s in enumerate(segments, 1)]


def format_transcript(labelled: Labelled) -> str:
    """One line per segment. No timestamps: a model tends to mistake them for deadlines."""
    return "\n".join(f"[{label}] {s.speaker}: {s.text}" for label, s in labelled)


def _chunk(labelled: Labelled, max_chars: int) -> list[Labelled]:
    chunks: list[Labelled] = []
    current: Labelled = []
    size = 0
    for label, s in labelled:
        cost = len(s.text) + len(s.speaker) + 12
        if current and size + cost > max_chars:
            chunks.append(current)
            current, size = [], 0
        current.append((label, s))
        size += cost
    if current:
        chunks.append(current)
    return chunks


def _restore_ids(raw: dict[str, Any], ids: dict[str, str]) -> dict[str, Any]:
    """Swap the labels the model cited back to real segment ids; anything it made up is dropped."""

    def fix(items: Any) -> list[Any]:
        out = []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                item = {**item, "evidence_segment_id": ids.get(str(item.get("evidence_segment_id", "")).strip())}
            out.append(item)
        return out

    return {**raw, "decisions": fix(raw.get("decisions")), "action_items": fix(raw.get("action_items"))}


def minutes_from_dict(data: dict[str, Any], valid_ids: set[str] | None = None) -> Minutes:
    """Tolerant conversion from LLM or client JSON. Evidence ids that do not exist are dropped."""

    def evidence(value: Any) -> str | None:
        value = str(value) if value else None
        return value if value and (valid_ids is None or value in valid_ids) else None

    def text(value: Any) -> str:
        return str(value).strip() if value else ""

    return Minutes(
        summary=text(data.get("summary")),
        topics=[text(t) for t in data.get("topics") or [] if text(t)],
        decisions=[
            Decision(text=text(d.get("text")), evidence_segment_id=evidence(d.get("evidence_segment_id")))
            for d in data.get("decisions") or []
            if isinstance(d, dict) and text(d.get("text"))
        ],
        action_items=[
            ActionItem(
                task=text(a.get("task")),
                owner=text(a.get("owner")),
                due_date=text(a.get("due_date")),
                evidence_segment_id=evidence(a.get("evidence_segment_id")),
                id=text(a.get("id")),
            )
            for a in data.get("action_items") or []
            if isinstance(a, dict) and text(a.get("task"))
        ],
    )


def minutes_to_dict(minutes: Minutes) -> dict[str, Any]:
    return asdict(minutes)


def minutes_lines(minutes: Minutes) -> list[str]:
    """Everything a reader sees, in reading order. Searched, and quoted in the results."""
    tasks = [" · ".join(part for part in (a.task, a.owner, a.due_date) if part) for a in minutes.action_items]
    return [minutes.summary, *[d.text for d in minutes.decisions], *tasks, *minutes.topics]


def find_owner(owner: str, participants: list[Participant]) -> str | None:
    """The participant a name stands for: the full name, or its last words when only one person fits ('Huy')."""
    wanted = fold(owner)
    if not wanted:
        return None
    exact = [p.user_id for p in participants if fold(p.name) == wanted]
    partial = [p.user_id for p in participants if fold(p.name).endswith(f" {wanted}")]
    candidates = exact or partial
    return candidates[0] if len(candidates) == 1 else None


def identify_items(items: list[ActionItem], known: list[Task]) -> list[ActionItem]:
    """Gives every item the id of the task it continues: by id, then by the same words; otherwise a new one."""
    unclaimed = {task.id: fold(task.task) for task in known}
    identified = []
    for item in items:
        task_id = item.id if item.id in unclaimed else None
        if task_id is None:
            task_id = next((known_id for known_id, words in unclaimed.items() if words == fold(item.task)), None)
        if task_id is None:
            task_id = uuid.uuid4().hex[:12]
        unclaimed.pop(task_id, None)
        identified.append(replace(item, id=task_id))
    return identified


class MinutesService:
    def __init__(self, repo: Repository, llm: LLM, tasks: TaskRepository, chunk_chars: int = 6000, output_lang: str = "Vietnamese"):
        self._repo = repo
        self._llm = llm
        self._tasks = tasks
        self._chunk_chars = chunk_chars
        self._output_lang = output_lang

    async def generate(self, meeting_id: str) -> MinutesRecord:
        segments = await self._repo.list_segments(meeting_id)
        if not segments:
            raise Invalid("Chưa có transcript để tạo biên bản")
        labelled = label_segments(segments)
        partials = [
            await self._llm.complete_json(
                "minutes_map",
                {"transcript": format_transcript(chunk), "output_lang": self._output_lang},
                MINUTES_SCHEMA,
            )
            for chunk in _chunk(labelled, self._chunk_chars)
        ]
        if len(partials) == 1:
            raw = partials[0]
        else:
            raw = await self._llm.complete_json(
                "minutes_reduce",
                {"partials": json.dumps(partials, ensure_ascii=False), "output_lang": self._output_lang},
                MINUTES_SCHEMA,
            )
        minutes = minutes_from_dict(_restore_ids(raw, {label: s.id for label, s in labelled}), {s.id for s in segments})
        return await self._save(meeting_id, minutes, "draft")

    async def get(self, meeting_id: str) -> MinutesRecord | None:
        return await self._repo.get_minutes(meeting_id)

    async def update(self, meeting_id: str, data: dict[str, Any], status: str) -> MinutesRecord:
        if status not in ("draft", "final"):
            raise Invalid("Trạng thái không hợp lệ")
        segments = await self._repo.list_segments(meeting_id)
        minutes = minutes_from_dict(data, {s.id for s in segments})
        return await self._save(meeting_id, minutes, status)

    async def track_older_minutes(self) -> None:
        """Once per database: makes tasks out of the minutes written before tasks existed."""
        for record in await self._repo.list_untracked_minutes():
            try:
                await self._save(record.meeting_id, record.minutes, record.status, record.updated_at)
            except Exception:
                log.exception("could not track the minutes of %s", record.meeting_id)

    async def _save(self, meeting_id: str, minutes: Minutes, status: str, updated_at: datetime | None = None) -> MinutesRecord:
        minutes.action_items = identify_items(minutes.action_items, await self._tasks.list_for(meeting_id))
        await self._tasks.replace(meeting_id, await self._to_tasks(meeting_id, minutes.action_items))
        return await self._repo.save_minutes(meeting_id, minutes, status, updated_at)

    async def _to_tasks(self, meeting_id: str, items: list[ActionItem]) -> list[Task]:
        meeting = await self._repo.get_meeting(meeting_id)
        participants = await self._repo.list_participants(meeting_id)
        held_at = (meeting and (meeting.started_at or meeting.created_at)) or datetime.now(timezone.utc)
        said_on = local_date(held_at)
        return [
            Task(
                id=item.id,
                meeting_id=meeting_id,
                task=item.task,
                owner=item.owner,
                owner_id=find_owner(item.owner, participants),
                due_date=item.due_date,
                due_on=parse_due_date(item.due_date, said_on),
                position=position,
            )
            for position, item in enumerate(items)
        ]
