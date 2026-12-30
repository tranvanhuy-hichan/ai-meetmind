from __future__ import annotations

from pydantic import BaseModel


class MessageBody(BaseModel):
    text: str
