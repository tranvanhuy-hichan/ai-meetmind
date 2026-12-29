from __future__ import annotations

from datetime import datetime, timezone


def utc_iso(moment: datetime) -> str:
    """SQLite gives times back without a zone; they are always stored in UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.isoformat()
