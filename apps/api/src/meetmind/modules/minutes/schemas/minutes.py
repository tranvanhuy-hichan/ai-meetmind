from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from meetmind.modules.minutes.models.minutes import ActionItem, Decision, Minutes


class MinutesBody(BaseModel):
    minutes: dict
    status: str = "draft"


def minutes_from_dict(data: dict[str, Any], valid_ids: set[str] | None = None) -> Minutes:
    return Minutes(
        summary=_text(data.get("summary")),
        topics=_topics_from(data),
        decisions=_decisions_from(data, valid_ids),
        action_items=_action_items_from(data, valid_ids),
    )


def minutes_to_dict(minutes: Minutes) -> dict[str, Any]:
    decisions = []
    for decision in minutes.decisions:
        decisions.append({"text": decision.text, "evidence_segment_id": decision.evidence_segment_id})

    action_items = []
    for action_item in minutes.action_items:
        action_items.append(
            {
                "task": action_item.task,
                "owner": action_item.owner,
                "due_date": action_item.due_date,
                "evidence_segment_id": action_item.evidence_segment_id,
                "id": action_item.id,
            }
        )

    return {
        "summary": minutes.summary,
        "topics": list(minutes.topics),
        "decisions": decisions,
        "action_items": action_items,
    }


def minutes_lines(minutes: Minutes) -> list[str]:
    lines = [minutes.summary]
    for decision in minutes.decisions:
        lines.append(decision.text)
    for action_item in minutes.action_items:
        lines.append(_action_item_line(action_item))
    lines.extend(minutes.topics)
    return lines


def _text(value: Any) -> str:
    if not value:
        return ""
    return str(value).strip()


def _topics_from(data: dict[str, Any]) -> list[str]:
    topics = []
    for value in data.get("topics") or []:
        topic = _text(value)
        if topic:
            topics.append(topic)
    return topics


def _decisions_from(data: dict[str, Any], valid_ids: set[str] | None) -> list[Decision]:
    decisions = []
    for item in data.get("decisions") or []:
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"))
        if not text:
            continue
        evidence_segment_id = _evidence(item.get("evidence_segment_id"), valid_ids)
        decisions.append(Decision(text=text, evidence_segment_id=evidence_segment_id))
    return decisions


def _action_items_from(data: dict[str, Any], valid_ids: set[str] | None) -> list[ActionItem]:
    action_items = []
    for item in data.get("action_items") or []:
        if not isinstance(item, dict):
            continue
        task = _text(item.get("task"))
        if not task:
            continue
        action_item = ActionItem(
            task=task,
            owner=_text(item.get("owner")),
            due_date=_text(item.get("due_date")),
            evidence_segment_id=_evidence(item.get("evidence_segment_id"), valid_ids),
            id=_text(item.get("id")),
        )
        action_items.append(action_item)
    return action_items


# An id that is not in valid_ids was made up, so it is dropped.
def _evidence(value: Any, valid_ids: set[str] | None) -> str | None:
    if not value:
        return None
    segment_id = str(value)
    if valid_ids is not None and segment_id not in valid_ids:
        return None
    return segment_id


def _action_item_line(action_item: ActionItem) -> str:
    parts = []
    for part in (action_item.task, action_item.owner, action_item.due_date):
        if part:
            parts.append(part)
    return " · ".join(parts)
