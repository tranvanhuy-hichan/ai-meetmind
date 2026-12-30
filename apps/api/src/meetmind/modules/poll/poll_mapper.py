from __future__ import annotations

from meetmind.application.services.timestamps import utc_iso
from meetmind.modules.poll.poll_model import Poll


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
