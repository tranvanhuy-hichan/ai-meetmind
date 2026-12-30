from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from meetmind.app.container import Container
from meetmind.app.deps import current_user, get_container
from meetmind.modules.auth.auth_model import User
from meetmind.modules.recording.recording_mapper import recording_view

router = APIRouter(prefix="/api", tags=["recordings"])


@router.get("/meetings/{meeting_id}/recordings")
async def list_recordings(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> list[dict]:
    return [recording_view(r) for r in await c.recordings.list_for(meeting_id, user.id)]


@router.post("/meetings/{meeting_id}/recordings", status_code=201)
async def start_recording(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    return recording_view(await c.recorder.start(meeting_id, user.id))


@router.post("/meetings/{meeting_id}/recordings/stop", status_code=202)
async def stop_recording(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.recorder.stop(meeting_id, user.id)
    return {"ok": True}


@router.get("/recordings/{recording_id}/file")
async def recording_file(recording_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> Response:
    _, data = await c.recordings.read(recording_id, user.id)
    return Response(data, media_type="audio/mp4", headers={"Cache-Control": "private, max-age=3600"})


@router.delete("/recordings/{recording_id}", status_code=204)
async def delete_recording(recording_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> Response:
    await c.recordings.delete(recording_id, user.id)
    return Response(status_code=204)
