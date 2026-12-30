from __future__ import annotations

from pydantic import BaseModel, Field

from meetmind.common.timestamps import utc_iso
from meetmind.modules.poll.models.poll import Poll


class PollBody(BaseModel):
    question: str
    options: list[str] = Field(max_length=20)
    is_multiple: bool = False


class VoteBody(BaseModel):
    choices: list[int] = Field(max_length=20)


def poll_view(poll: Poll) -> dict:
    return {
        "id": poll.id,
        "question": poll.question,
        "options": [{"text": text, "votes": votes} for text, votes in zip(poll.options, poll.votes)],
        "is_multiple": poll.is_multiple,
        "is_open": poll.closed_at is None,
        "voter_count": poll.voter_count,
        "revision": poll.revision,
        "created_at": utc_iso(poll.created_at),
    }
