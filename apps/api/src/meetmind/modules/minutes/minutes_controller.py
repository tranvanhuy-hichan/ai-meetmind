from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from meetmind.app.container import Container
from meetmind.app.deps import current_user, get_container
from meetmind.modules.task.task_mapper import task_view
from meetmind.common.errors import Invalid, NotFound
from meetmind.modules.minutes.minutes_model import MinutesRecord
from meetmind.modules.auth.auth_model import User
from meetmind.modules.minutes.minutes_mapper import minutes_to_dict
from meetmind.common.topics import meeting_topic

router = APIRouter(prefix="/api/meetings/{meeting_id}/minutes", tags=["minutes"])


class MinutesBody(BaseModel):
    minutes: dict
    status: str = "draft"


async def _view(record: MinutesRecord, user: User, role: str, c: Container) -> dict:
    tasks = await c.tasks.list_for(record.meeting_id)
    return {
        "minutes": minutes_to_dict(record.minutes),
        "tasks": [task_view(task, user.id, role) for task in tasks],
        "status": record.status,
        "updated_at": record.updated_at,
    }


@router.get("")
async def get_minutes(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict | None:
    actor = await c.access.member(meeting_id, user.id)
    record = await c.minutes.get(meeting_id)
    return await _view(record, user, actor.role.value, c) if record else None


@router.post("/generate")
async def generate_minutes(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    actor = await c.access.manager(meeting_id, user.id)
    record = await c.minutes.generate(meeting_id)
    await c.bus.publish(meeting_topic(meeting_id), {"type": "minutes.ready"})
    return await _view(record, user, actor.role.value, c)


@router.put("")
async def save_minutes(meeting_id: str, body: MinutesBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    actor = await c.access.manager(meeting_id, user.id)
    record = await c.minutes.update(meeting_id, body.minutes, body.status)
    return await _view(record, user, actor.role.value, c)


@router.get("/export")
async def export_minutes(
    meeting_id: str,
    format: str = Query("docx"),
    user: User = Depends(current_user),
    c: Container = Depends(get_container),
) -> Response:
    await c.access.member(meeting_id, user.id)
    exporter = c.exporters.get(format)
    if exporter is None:
        raise Invalid("Định dạng xuất không được hỗ trợ")
    record = await c.minutes.get(meeting_id)
    if record is None:
        raise NotFound("Chưa có biên bản")
    meeting = await c.access.meeting(meeting_id)
    data = exporter.export(meeting, record.minutes, await c.meetings.participants(meeting_id))
    filename = quote(f"Bien-ban-{meeting.title}.{exporter.extension}")
    return Response(
        data,
        media_type=exporter.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
