from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from meetmind.app.container import build_container
from meetmind.app.log_filter import hide_tokens_in_logs
from meetmind.app.settings import DEV_SECRET, Settings, load_config
from meetmind.common.errors import DomainError, Invalid, NotFound, PermissionDenied
from meetmind.modules.auth import controller as auth_controller
from meetmind.modules.chat import controller as chat_controller
from meetmind.modules.document import controller as document_controller
from meetmind.modules.guest import controller as guest_controller
from meetmind.modules.live.controllers import transcript as transcript_controller, worker as worker_controller
from meetmind.modules.meeting.controllers import meeting as meeting_controller
from meetmind.modules.minutes.controllers import minutes as minutes_controller
from meetmind.modules.organization.controllers import organization as organization_controller
from meetmind.modules.poll import controller as poll_controller
from meetmind.modules.question import controller as question_controller
from meetmind.modules.recording import controller as recording_controller
from meetmind.modules.room.controllers import socket as socket_controller
from meetmind.modules.task import controller as task_controller
from meetmind.modules.video_room.controllers import meet_account as meet_account_controller, video as video_controller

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

    controllers = (
        auth_controller, guest_controller, organization_controller, meeting_controller, document_controller,
        transcript_controller, minutes_controller, question_controller, meet_account_controller, video_controller,
        chat_controller, poll_controller, recording_controller, task_controller, worker_controller,
    )
    for controller in controllers:
        app.include_router(controller.router)
    app.include_router(meeting_controller.languages_router)
    app.include_router(socket_controller.router)

    @app.get("/api/health")
    async def health() -> dict:
        """`node` tells which API process answered; behind the load balancer it changes between requests."""
        return {"ok": True, "node": settings.node_id, "shared_state": await app.state.container.shared.is_healthy()}

    return app
