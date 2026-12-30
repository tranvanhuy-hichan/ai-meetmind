"""Transcription workers report here. They hold the transcription key and nothing else, so they cannot use Redis."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from meetmind.api.container import Container
from meetmind.api.deps import get_container
from meetmind.modules.live.worker_model import WorkerKind, parse_worker

_bearer = HTTPBearer(auto_error=False)


def require_worker_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(get_container)
) -> None:
    key = c.transcription_key
    if not key or credentials is None or not secrets.compare_digest(credentials.credentials.encode(), key.encode()):
        raise HTTPException(401, "Khóa worker không đúng")


router = APIRouter(prefix="/api/workers/transcription", tags=["workers"], dependencies=[Depends(require_worker_key)])


class WorkerBody(BaseModel):
    name: str
    address: str


@router.post("")
async def announce(body: WorkerBody, c: Container = Depends(get_container)) -> dict:
    """`reachable: false` tells the worker that this machine cannot connect to it, so it gets no work."""
    worker = parse_worker(body.name, body.address)
    if not await c.transcription.is_reachable(worker):
        return {"reachable": False}
    await c.shared.workers.announce(WorkerKind.TRANSCRIPTION, worker)
    return {"reachable": True}


@router.post("/leave", status_code=204)
async def leave(body: WorkerBody, c: Container = Depends(get_container)) -> None:
    await c.shared.workers.withdraw(WorkerKind.TRANSCRIPTION, parse_worker(body.name, body.address))
