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
from meetmind.integrations.llm.openai_llm_client import LLMError
from meetmind.modules.auth.routers import auth as auth_router
from meetmind.modules.chat.routers import chat as chat_router
from meetmind.modules.document.routers import document as document_router
from meetmind.modules.guest.routers import guest as guest_router
from meetmind.modules.live.routers import transcript as transcript_router, worker as worker_router
from meetmind.modules.meeting.routers import meeting as meeting_router
from meetmind.modules.minutes.routers import minutes as minutes_router
from meetmind.modules.organization.routers import organization as organization_router
from meetmind.modules.poll.routers import poll as poll_router
from meetmind.modules.question.routers import question as question_router
from meetmind.modules.recording.routers import recording as recording_router
from meetmind.modules.room.routers import socket as socket_router
from meetmind.modules.task.routers import task as task_router
from meetmind.modules.video_room.routers import meet_account as meet_account_router, video as video_router

log = logging.getLogger("meetmind")

_STATUS = {NotFound: 404, PermissionDenied: 403, Invalid: 400}


def create_app(settings: Settings | None = None, config: dict[str, Any] | None = None) -> FastAPI:
    if settings is None:
        settings = Settings()
    if not config:
        config = load_config(settings.config_path)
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

    @app.exception_handler(LLMError)
    async def model_unavailable(_: Request, exc: LLMError) -> JSONResponse:
        log.warning("language model failed: %s", exc)
        return JSONResponse({"detail": "Mô hình AI đang bận, hãy thử lại sau ít giây."}, status_code=503)

    routers = (
        auth_router, guest_router, organization_router, meeting_router, document_router,
        transcript_router, minutes_router, question_router, meet_account_router, video_router,
        chat_router, poll_router, recording_router, task_router, worker_router,
    )
    for router_module in routers:
        app.include_router(router_module.router)
    app.include_router(meeting_router.languages_router)
    app.include_router(socket_router.router)

    @app.get("/api/health")
    async def health() -> dict:
        shared_state_ok = await app.state.container.shared.is_healthy()
        return {"ok": True, "node": settings.node_id, "shared_state": shared_state_ok}

    return app
