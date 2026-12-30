from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, exists, false, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.meeting.models.meeting import (
    ListedMeeting,
    Meeting,
    MeetingFilter,
    MeetingPage,
    MeetingQuery,
    MeetingStatus,
    Participant,
    TextMatch,
)
from meetmind.modules.meeting.models.platform import LIVEKIT
from meetmind.modules.minutes.models.minutes import MinutesRow
from meetmind.modules.organization.models.organization import OrgMember


_LIVE = [status.value for status in MeetingStatus if status.is_live]
_WAITING = [MeetingStatus.CREATED.value, MeetingStatus.BOT_FAILED.value]
_LATE = timedelta(hours=1)    # a planned meeting that has not started stays on the agenda this long


class MeetingIndexRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def find(self, query: MeetingQuery) -> MeetingPage:
        is_live = or_(Meeting.status.in_(_LIVE), Meeting.id.in_(query.occupied_ids))
        is_upcoming = and_(
            Meeting.status == MeetingStatus.CREATED.value,
            Meeting.scheduled_at >= datetime.now(timezone.utc) - _LATE,
            not_(is_live),
        )
        filters = {
            MeetingFilter.LIVE: is_live,
            MeetingFilter.UPCOMING: is_upcoming,
            MeetingFilter.READY: Meeting.status == MeetingStatus.READY.value,
            MeetingFilter.RECENT: not_(or_(is_live, func.coalesce(is_upcoming, false()))),
        }
        visible = [or_(Participant.user_id.is_not(None), and_(is_live, _is_open_to(query.user_id)))]
        if query.org_id:
            visible.append(Meeting.org_id == query.org_id)
        if query.text:
            visible.append(_contains(query))

        joined = Meeting.__table__.outerjoin(
            Participant.__table__,
            and_(Participant.meeting_id == Meeting.id, Participant.user_id == query.user_id),
        )
        totals = [func.count(case((condition, 1))).label(name.value) for name, condition in filters.items()]
        counting = select(func.count().label(MeetingFilter.ALL.value), *totals).select_from(joined).where(*visible)
        listing = select(Meeting, Participant.role, is_live).select_from(joined).where(*visible)
        if query.show in filters:
            listing = listing.where(filters[query.show])
        if query.show is MeetingFilter.UPCOMING:
            listing = listing.order_by(Meeting.scheduled_at, Meeting.id)
        else:
            held_at = func.coalesce(Meeting.started_at, Meeting.scheduled_at, Meeting.created_at)
            listing = listing.order_by(case((is_live, 0), else_=1), held_at.desc(), Meeting.id)
        listing = listing.limit(query.page_size).offset((query.page - 1) * query.page_size)

        async with self._session() as s:
            counts = dict((await s.execute(counting)).mappings().one())
            rows = (await s.execute(listing)).all()
        return MeetingPage([ListedMeeting(row, role, bool(live)) for row, role, live in rows], counts)

    async def list_waiting_livekit(self, user_id: str, limit: int) -> list[str]:
        is_mine = exists().where(Participant.meeting_id == Meeting.id, Participant.user_id == user_id)
        stmt = (
            select(Meeting.id)
            .where(Meeting.platform == LIVEKIT, Meeting.status.in_(_WAITING), or_(is_mine, _is_open_to(user_id)))
            .order_by(Meeting.created_at.desc())
            .limit(limit)
        )
        async with self._session() as s:
            return list((await s.execute(stmt)).scalars().all())

    async def match_transcripts(self, meeting_ids: list[str], text: str) -> dict[str, TextMatch]:
        place = func.row_number().over(partition_by=Segment.meeting_id, order_by=Segment.start_ms).label("place")
        found = (
            select(Segment.meeting_id, Segment.speaker, Segment.text, place)
            .where(Segment.meeting_id.in_(meeting_ids), Segment.search_text.contains(text, autoescape=True))
            .subquery()
        )
        async with self._session() as s:
            rows = (await s.execute(select(found).where(found.c.place == 1))).all()
        return {row.meeting_id: TextMatch("transcript", row.text, row.speaker) for row in rows}


def _is_open_to(user_id: str):
    my_orgs = select(OrgMember.org_id).where(OrgMember.user_id == user_id)
    return and_(Meeting.invite_only.is_(False), Meeting.org_id.in_(my_orgs))


def _contains(query: MeetingQuery):
    said = exists().where(Segment.meeting_id == Meeting.id, Segment.search_text.contains(query.text, autoescape=True))
    written = exists().where(MinutesRow.meeting_id == Meeting.id, MinutesRow.search_text.contains(query.text, autoescape=True))
    return or_(
        Meeting.search_text.contains(query.text, autoescape=True),
        Meeting.org_id.in_(query.text_org_ids),
        and_(Participant.user_id.is_not(None), or_(said, written)),
    )
