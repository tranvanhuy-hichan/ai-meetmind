from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class ChatMessage:
    id: str
    meeting_id: str
    user_id: str
    name: str
    text: str
    created_at: datetime
