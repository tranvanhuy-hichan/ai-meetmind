"""The queries behind every list of meetings: what a person may see, filtered, searched and paged."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, exists, false, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import to_model as _to
from meetmind.modules.live.repositories.transcript import SegmentRow
from meetmind.modules.meeting.models.meeting import (
    ListedMeeting,
    Meeting,
    MeetingFilter,
    MeetingPage,
    MeetingQuery,
    MeetingStatus,
    TextMatch,
)
from meetmind.modules.meeting.repositories.meeting import MeetingRow, ParticipantRow
from meetmind.modules.meeting.models.platform import LIVEKIT
from meetmind.modules.minutes.repositories.minutes import MinutesRow
from meetmind.modules.organization.repositories.organization import OrgMemberRow

_LIVE = [status.value for status in MeetingStatus if status.is_live]
_WAITING = [MeetingStatus.CREATED.value, MeetingStatus.BOT_FAILED.value]
_LATE = timedelta(hours=1)  # a planned meeting that has not started stays on the agenda this long


class MeetingIndexRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def find(self, query: MeetingQuery) -> MeetingPage:
        is_live = or_(MeetingRow.status.in_(_LIVE), MeetingRow.id.in_(query.occupied_ids))
        is_upcoming = and_(
            MeetingRow.status == MeetingStatus.CREATED.value,
            MeetingRow.scheduled_at >= datetime.now(timezone.utc) - _LATE,
            not_(is_live),
        )
        filters = {
            MeetingFilter.LIVE: is_live,
            MeetingFilter.UPCOMING: is_upcoming,
            MeetingFilter.READY: MeetingRow.status == MeetingStatus.READY.value,
            MeetingFilter.RECENT: not_(or_(is_live, func.coalesce(is_upcoming, false()))),
        }
        visible = [or_(ParticipantRow.user_id.is_not(None), and_(is_live, _is_open_to(query.user_id)))]
        if query.org_id:
            visible.append(MeetingRow.org_id == query.org_id)
        if query.text:
            visible.append(_contains(query))

        joined = MeetingRow.__table__.outerjoin(
            ParticipantRow.__table__,
            and_(ParticipantRow.meeting_id == MeetingRow.id, ParticipantRow.user_id == query.user_id),
        )
        totals = [func.count(case((condition, 1))).label(name.value) for name, condition in filters.items()]
        counting = select(func.count().label(MeetingFilter.ALL.value), *totals).select_from(joined).where(*visible)
        listing = select(MeetingRow, ParticipantRow.role, is_live).select_from(joined).where(*visible)
        if query.show in filters:
            listing = listing.where(filters[query.show])
        if query.show is MeetingFilter.UPCOMING:
            listing = listing.order_by(MeetingRow.scheduled_at, MeetingRow.id)
        else:
            held_at = func.coalesce(MeetingRow.started_at, MeetingRow.scheduled_at, MeetingRow.created_at)
            listing = listing.order_by(case((is_live, 0), else_=1), held_at.desc(), MeetingRow.id)
        listing = listing.limit(query.page_size).offset((query.page - 1) * query.page_size)

        async with self._session() as s:
            counts = dict((await s.execute(counting)).mappings().one())
            rows = (await s.execute(listing)).all()
        return MeetingPage([ListedMeeting(_to(Meeting, row), role, bool(live)) for row, role, live in rows], counts)

    async def list_waiting_livekit(self, user_id: str, limit: int) -> list[str]:
        """Ids of LiveKit meetings, visible to the user once live, whose recording is not running."""
        is_mine = exists().where(ParticipantRow.meeting_id == MeetingRow.id, ParticipantRow.user_id == user_id)
        stmt = (
            select(MeetingRow.id)
            .where(MeetingRow.platform == LIVEKIT, MeetingRow.status.in_(_WAITING), or_(is_mine, _is_open_to(user_id)))
            .order_by(MeetingRow.created_at.desc())
            .limit(limit)
        )
        async with self._session() as s:
            return list((await s.execute(stmt)).scalars().all())

    async def match_transcripts(self, meeting_ids: list[str], text: str) -> dict[str, TextMatch]:
        """The first line of each meeting that contains the folded text."""
        place = func.row_number().over(partition_by=SegmentRow.meeting_id, order_by=SegmentRow.start_ms).label("place")
        found = (
            select(SegmentRow.meeting_id, SegmentRow.speaker, SegmentRow.text, place)
            .where(SegmentRow.meeting_id.in_(meeting_ids), SegmentRow.search_text.contains(text, autoescape=True))
            .subquery()
        )
        async with self._session() as s:
            rows = (await s.execute(select(found).where(found.c.place == 1))).all()
        return {row.meeting_id: TextMatch("transcript", row.text, row.speaker) for row in rows}


def _is_open_to(user_id: str):
    my_orgs = select(OrgMemberRow.org_id).where(OrgMemberRow.user_id == user_id)
    return and_(MeetingRow.invite_only.is_(False), MeetingRow.org_id.in_(my_orgs))


def _contains(query: MeetingQuery):
    """The title and the organization of any listed meeting; what was said and written only for those who are in it."""
    said = exists().where(SegmentRow.meeting_id == MeetingRow.id, SegmentRow.search_text.contains(query.text, autoescape=True))
    written = exists().where(MinutesRow.meeting_id == MeetingRow.id, MinutesRow.search_text.contains(query.text, autoescape=True))
    return or_(
        MeetingRow.search_text.contains(query.text, autoescape=True),
        MeetingRow.org_id.in_(query.text_org_ids),
        and_(ParticipantRow.user_id.is_not(None), or_(said, written)),
    )
