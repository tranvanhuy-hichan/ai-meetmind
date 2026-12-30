from __future__ import annotations

from sqlalchemy import inspect, select, text, update

from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.meeting.models.meeting import Meeting


def add_missing_columns(connection) -> None:
    meeting_columns = _column_names(connection, "meetings")
    if "platform" not in meeting_columns:
        connection.execute(text("ALTER TABLE meetings ADD COLUMN platform VARCHAR(12) NOT NULL DEFAULT 'meet'"))
    if "invite_only" not in meeting_columns:
        # meetings made before the choice existed stay closed to the rest of the organization
        connection.execute(text("ALTER TABLE meetings ADD COLUMN invite_only BOOLEAN NOT NULL DEFAULT TRUE"))
    for column in ("audio_only", "push_to_talk", "same_room"):
        if column not in meeting_columns:
            connection.execute(text(f"ALTER TABLE meetings ADD COLUMN {column} BOOLEAN NOT NULL DEFAULT FALSE"))
    if "zoom_password" not in meeting_columns:
        connection.execute(text("ALTER TABLE meetings ADD COLUMN zoom_password VARCHAR(64)"))
    if "zoom_zak" not in meeting_columns:
        connection.execute(text("ALTER TABLE meetings ADD COLUMN zoom_zak TEXT"))
        connection.execute(text("ALTER TABLE meetings ADD COLUMN zoom_zak_at TIMESTAMP WITH TIME ZONE"))
        connection.execute(text("ALTER TABLE meetings ADD COLUMN zoom_host_id VARCHAR(32)"))
    if "reminded_at" not in meeting_columns:
        connection.execute(text("ALTER TABLE meetings ADD COLUMN reminded_at TIMESTAMP WITH TIME ZONE"))

    segment_columns = _column_names(connection, "segments")
    if "spoken_at_ms" not in segment_columns:
        connection.execute(text("ALTER TABLE segments ADD COLUMN spoken_at_ms BIGINT"))

    for table in ("meetings", "segments", "minutes"):
        table_columns = _column_names(connection, table)
        if "search_text" not in table_columns:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN search_text TEXT"))


def fill_search_text(connection) -> None:
    for model, source_column in ((Meeting, Meeting.title), (Segment, Segment.text)):
        query = select(model.id, source_column).where(model.search_text.is_(None))
        rows = connection.execute(query).all()
        for row_id, original_text in rows:
            statement = update(model).where(model.id == row_id).values(search_text=fold(original_text))
            connection.execute(statement)


def _column_names(connection, table: str) -> set[str]:
    columns = inspect(connection).get_columns(table)
    return {column["name"] for column in columns}
