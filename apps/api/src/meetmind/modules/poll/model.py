from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Poll:
    """A question put to everybody in a meeting. Only totals leave the server, never who chose what."""

    id: str
    meeting_id: str
    question: str
    options: list[str]
    is_multiple: bool
    created_at: datetime
    closed_at: datetime | None = None
    revision: int = 0  # grows with every change, so that a late event never replaces a newer result
    votes: list[int] = field(default_factory=list)  # one total per option
    voter_count: int = 0
