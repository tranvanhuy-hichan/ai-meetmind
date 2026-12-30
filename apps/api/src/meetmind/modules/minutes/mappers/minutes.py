from __future__ import annotations

from dataclasses import asdict
from typing import Any

from meetmind.modules.minutes.models.minutes import ActionItem, Decision, Minutes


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
