from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.live.schemas.transcript import segment_view
from meetmind.modules.question.schemas.question import QuestionBody


router = APIRouter(prefix="/api/meetings/{meeting_id}/questions", tags=["questions"])


@router.post("")
async def ask(meeting_id: str, body: QuestionBody, user: CurrentUser, c: AppContainer) -> dict:
    answer = await c.questions.ask(meeting_id, user.id, body.question)
    return {"answer": answer.text, "sources": [segment_view(segment) for segment in answer.sources]}
