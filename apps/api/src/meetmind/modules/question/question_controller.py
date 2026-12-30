from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from meetmind.app.container import Container
from meetmind.app.deps import current_user, get_container
from meetmind.modules.auth.auth_model import User

router = APIRouter(prefix="/api/meetings/{meeting_id}/questions", tags=["questions"])


class QuestionBody(BaseModel):
    question: str


@router.post("")
async def ask(meeting_id: str, body: QuestionBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    answer = await c.questions.ask(meeting_id, user.id, body.question)
    return {"answer": answer.text, "sources": [asdict(segment) for segment in answer.sources]}
