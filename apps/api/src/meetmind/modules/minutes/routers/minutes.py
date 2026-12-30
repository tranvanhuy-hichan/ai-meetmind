from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Query, Response

from meetmind.app.container import Container
from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.common.errors import Invalid, NotFound
from meetmind.common.topics import meeting_topic
from meetmind.modules.auth.models.auth import User
from meetmind.modules.minutes.models.minutes import MinutesRecord
from meetmind.modules.minutes.schemas.minutes import MinutesBody, minutes_to_dict
from meetmind.modules.task.schemas.task import task_view

router = APIRouter(prefix="/api/meetings/{meeting_id}/minutes", tags=["minutes"])


@router.get("")
async def get_minutes(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict | None:
    actor = await c.access.require_member(meeting_id, user.id)
    record = await c.minutes.get(meeting_id)
    if record is None:
        return None
    return await _view(record, user, actor.role.value, c)


@router.post("/generate")
async def generate_minutes(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    actor = await c.access.require_manager(meeting_id, user.id)
    record = await c.minutes.generate(meeting_id)

    topic = meeting_topic(meeting_id)
    await c.bus.publish(topic, {"type": "minutes.ready"})

    return await _view(record, user, actor.role.value, c)


@router.put("")
async def save_minutes(meeting_id: str, body: MinutesBody, user: CurrentUser, c: AppContainer) -> dict:
    actor = await c.access.require_manager(meeting_id, user.id)
    record = await c.minutes.update(meeting_id, body.minutes, body.status)
    return await _view(record, user, actor.role.value, c)


@router.get("/export")
async def export_minutes(meeting_id: str, user: CurrentUser, c: AppContainer, format: str = Query("docx")) -> Response:
    await c.access.require_member(meeting_id, user.id)
    exporter = c.exporters.get(format)
    if exporter is None:
        raise Invalid("Định dạng xuất không được hỗ trợ")
    record = await c.minutes.get(meeting_id)
    if record is None:
        raise NotFound("Chưa có biên bản")

    meeting = await c.access.get_meeting(meeting_id)
    participants = await c.meetings.participants(meeting_id)
    data = exporter.export(meeting, record.minutes, participants)

    filename = quote(f"Bien-ban-{meeting.title}.{exporter.extension}")
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
    return Response(data, media_type=exporter.content_type, headers=headers)


async def _view(record: MinutesRecord, user: User, role: str, c: Container) -> dict:
    tasks = await c.tasks.list_for(record.meeting_id)
    task_views = [task_view(task, user.id, role) for task in tasks]
    return {
        "minutes": minutes_to_dict(record.minutes),
        "tasks": task_views,
        "status": record.status,
        "updated_at": record.updated_at,
    }
