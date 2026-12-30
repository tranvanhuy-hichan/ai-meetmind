from __future__ import annotations

from pydantic import BaseModel


class WorkerBody(BaseModel):
    name: str
    address: str
