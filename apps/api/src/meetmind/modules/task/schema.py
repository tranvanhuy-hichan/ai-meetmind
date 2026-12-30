from __future__ import annotations

from pydantic import BaseModel


class DoneBody(BaseModel):
    is_done: bool
