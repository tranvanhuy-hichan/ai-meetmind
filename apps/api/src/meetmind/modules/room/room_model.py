from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Connection:
    """One open browser tab in a meeting."""

    conn_id: str
    meeting_id: str
    user_id: str
    name: str
    lang: str | None = None  # None = show original, no translation


@dataclass
class RaisedHand:
    user_id: str
    name: str
    raised_at: float


@dataclass
class PresenterState:
    user_id: str
    name: str
    position: dict | None = None
    seq: int = 0
