from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from meetmind.modules.room import room_socket_controller as ws
from meetmind.app.container import build_container
from meetmind.app.log_filter import hide_tokens_in_logs
from meetmind.modules.auth import auth_controller as auth
from meetmind.modules.video_room import meet_account_controller as google, video_controller as video
from meetmind.modules.meeting import meeting_controller as meetings
from meetmind.modules.live import transcript_controller as transcript, worker_controller as workers
from meetmind.modules.minutes import minutes_controller as minutes
from meetmind.modules.organization import organization_controller as orgs
from meetmind.modules.guest import guest_controller as guests
from meetmind.modules.question import question_controller as questions
from meetmind.modules.recording import recording_controller as recordings
from meetmind.modules.document import document_controller as documents
from meetmind.modules.task import task_controller as tasks
from meetmind.modules.chat import chat_controller as chat
from meetmind.app.settings import DEV_SECRET, Settings, load_config
from meetmind.common.errors import DomainError, Invalid, NotFound, PermissionDenied
from meetmind.modules.poll import poll_controller

log = logging.getLogger("meetmind")

_STATUS = {NotFound: 404, PermissionDenied: 403, Invalid: 400}


def create_app(settings: Settings | None = None, config: dict[str, Any] | None = None) -> FastAPI:
    settings = settings or Settings()
    config = config or load_config(settings.config_path)
    hide_tokens_in_logs()
    if settings.jwt_secret == DEV_SECRET:
        log.warning("MEETMIND_JWT_SECRET is not set: using the insecure development secret")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container = build_container(settings, config)
        await container.open()
        app.state.container = container
        yield
        await container.close()

    app = FastAPI(title="MeetMind API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=_STATUS.get(type(exc), 400))

    for module in (auth, guests, orgs, meetings, documents, transcript, minutes, questions, google, video, chat, poll_controller, recordings, tasks, workers):
        app.include_router(module.router)
    app.include_router(meetings.languages_router)
    app.include_router(ws.router)

    @app.get("/api/health")
    async def health() -> dict:
        """`node` tells which API process answered; behind the load balancer it changes between requests."""
        return {"ok": True, "node": settings.node_id, "shared_state": await app.state.container.shared.is_healthy()}

    return app
