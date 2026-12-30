from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from meetmind.app.deps import AppContainer, CurrentUser

router = APIRouter(prefix="/api/meetings/{meeting_id}/questions", tags=["questions"])


class QuestionBody(BaseModel):
    question: str


@router.post("")
async def ask(meeting_id: str, body: QuestionBody, user: CurrentUser, c: AppContainer) -> dict:
    answer = await c.questions.ask(meeting_id, user.id, body.question)
    return {"answer": answer.text, "sources": [asdict(segment) for segment in answer.sources]}
