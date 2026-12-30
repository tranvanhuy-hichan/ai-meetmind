from __future__ import annotations

from pydantic import BaseModel, Field


class KnockBody(BaseModel):
    name: str = Field(max_length=120)


class SecretBody(BaseModel):
    secret: str = Field(max_length=64)


class DecisionBody(BaseModel):
    approve: bool
