"""Changes to databases made by earlier versions."""
from __future__ import annotations

from sqlalchemy import inspect, select, text, update

from meetmind.common.text import fold
from meetmind.modules.live.repositories.transcript import SegmentRow
from meetmind.modules.meeting.repositories.meeting import MeetingRow


def add_missing_columns(conn) -> None:
    """`create_all` leaves existing tables alone, so a column added later is added here for databases made before it."""
    have = {c["name"] for c in inspect(conn).get_columns("meetings")}
    if "platform" not in have:
        conn.execute(text("ALTER TABLE meetings ADD COLUMN platform VARCHAR(12) NOT NULL DEFAULT 'meet'"))
    if "invite_only" not in have:
        # meetings made before the choice existed stay closed to the rest of the organization
        conn.execute(text("ALTER TABLE meetings ADD COLUMN invite_only BOOLEAN NOT NULL DEFAULT TRUE"))
    for column in ("audio_only", "push_to_talk", "same_room"):
        if column not in have:
            conn.execute(text(f"ALTER TABLE meetings ADD COLUMN {column} BOOLEAN NOT NULL DEFAULT FALSE"))
    if "zoom_password" not in have:
        conn.execute(text("ALTER TABLE meetings ADD COLUMN zoom_password VARCHAR(64)"))
    if "zoom_zak" not in have:
        conn.execute(text("ALTER TABLE meetings ADD COLUMN zoom_zak TEXT"))
        conn.execute(text("ALTER TABLE meetings ADD COLUMN zoom_zak_at TIMESTAMP WITH TIME ZONE"))
        conn.execute(text("ALTER TABLE meetings ADD COLUMN zoom_host_id VARCHAR(32)"))
    if "reminded_at" not in have:
        conn.execute(text("ALTER TABLE meetings ADD COLUMN reminded_at TIMESTAMP WITH TIME ZONE"))
    if "spoken_at_ms" not in {c["name"] for c in inspect(conn).get_columns("segments")}:
        conn.execute(text("ALTER TABLE segments ADD COLUMN spoken_at_ms BIGINT"))
    for table in ("meetings", "segments", "minutes"):
        if "search_text" not in {c["name"] for c in inspect(conn).get_columns(table)}:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN search_text TEXT"))


def fill_search_text(conn) -> None:
    """For rows written before the column, or by an API process that does not know it yet."""
    for row, column in ((MeetingRow, MeetingRow.title), (SegmentRow, SegmentRow.text)):
        for row_id, original in conn.execute(select(row.id, column).where(row.search_text.is_(None))).all():
            conn.execute(update(row).where(row.id == row_id).values(search_text=fold(original)))
