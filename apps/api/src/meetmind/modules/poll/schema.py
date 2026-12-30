from __future__ import annotations

from pydantic import BaseModel, Field


class PollBody(BaseModel):
    question: str
    options: list[str] = Field(max_length=20)
    is_multiple: bool = False


class VoteBody(BaseModel):
    choices: list[int] = Field(max_length=20)
