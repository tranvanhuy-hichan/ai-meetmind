from __future__ import annotations

from pydantic import BaseModel


class QuestionBody(BaseModel):
    question: str
