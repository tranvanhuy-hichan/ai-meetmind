from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from meetmind.app.container import Container
from meetmind.app.deps import AppContainer, get_container
from meetmind.modules.live.models.worker import WorkerKind, parse_worker
from meetmind.modules.live.schemas.worker import WorkerBody


_bearer = HTTPBearer(auto_error=False)


def require_worker_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(get_container)
) -> None:
    if not _is_worker_key(credentials, c.transcription_key):
        raise HTTPException(401, "Khóa worker không đúng")


router = APIRouter(prefix="/api/workers/transcription", tags=["workers"], dependencies=[Depends(require_worker_key)])


@router.post("")
async def announce(body: WorkerBody, c: AppContainer) -> dict:
    worker = parse_worker(body.name, body.address)
    is_reachable = await c.transcription.is_reachable(worker)
    if not is_reachable:
        return {"reachable": False}
    await c.shared.workers.announce(WorkerKind.TRANSCRIPTION, worker)
    return {"reachable": True}


@router.post("/leave", status_code=204)
async def leave(body: WorkerBody, c: AppContainer) -> None:
    worker = parse_worker(body.name, body.address)
    await c.shared.workers.withdraw(WorkerKind.TRANSCRIPTION, worker)


def _is_worker_key(credentials: HTTPAuthorizationCredentials | None, key: str | None) -> bool:
    if not key or credentials is None:
        return False
    given = credentials.credentials.encode()
    expected = key.encode()
    return secrets.compare_digest(given, expected)
