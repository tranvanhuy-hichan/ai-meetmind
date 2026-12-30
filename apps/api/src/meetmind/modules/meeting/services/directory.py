from __future__ import annotations

from meetmind.common.text import fold
from meetmind.modules.meeting.models.meeting import (
    ListedMeeting,
    Meeting,
    MeetingFilter,
    MeetingPage,
    MeetingQuery,
    MeetingStatus,
    TextMatch,
)
from meetmind.modules.meeting.repositories.index import MeetingIndexRepository
from meetmind.modules.meeting.models.platform import LIVEKIT
from meetmind.modules.room.services.presence import PresenceRegistry
from meetmind.modules.minutes.mappers.minutes import minutes_lines
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.organization.repositories.organization import OrganizationRepository

MAX_ROOMS_TO_CHECK = 50
OVERVIEW_SIZES = {MeetingFilter.LIVE: 12, MeetingFilter.UPCOMING: 4, MeetingFilter.RECENT: 4, MeetingFilter.READY: 4}


class MeetingDirectory:
    """Every list of meetings. A LiveKit room with people inside counts as live, even when nobody started recording."""

    def __init__(
        self,
        index: MeetingIndexRepository,
        organization_repository: OrganizationRepository,
        minutes_repository: MinutesRepository,
        presence: PresenceRegistry,
    ):
        self._index = index
        self._organization_repository = organization_repository
        self._minutes_repository = minutes_repository
        self._presence = presence

    async def is_live(self, meeting: Meeting) -> bool:
        status = MeetingStatus(meeting.status)
        if status.is_live:
            return True
        if status.is_over or meeting.platform != LIVEKIT:
            return False
        return bool(await self._presence.online(meeting.id))

    async def page(self, user_id: str, show: MeetingFilter, org_id: str | None, text: str, page: int, page_size: int) -> MeetingPage:
        query = MeetingQuery(user_id, show, org_id, fold(text), page=page, page_size=page_size)
        query.occupied_ids = await self._occupied_rooms(user_id)
        if query.text:
            orgs = await self._organization_repository.list_orgs_for_user(user_id)
            query.text_org_ids = [org.id for org, _ in orgs if query.text in fold(org.name)]
        found = await self._index.find(query)
        if query.text:
            await self._add_matches(found.items, query.text)
        return found

    async def overview(self, user_id: str) -> dict[str, list[ListedMeeting]]:
        """What the home page shows."""
        occupied = await self._occupied_rooms(user_id)
        lists = {}
        for show, size in OVERVIEW_SIZES.items():
            found = await self._index.find(MeetingQuery(user_id, show, occupied_ids=occupied, page_size=size))
            lists[show.value] = found.items
        return lists

    async def _occupied_rooms(self, user_id: str) -> list[str]:
        waiting = await self._index.list_waiting_livekit(user_id, MAX_ROOMS_TO_CHECK)
        return [meeting_id for meeting_id in waiting if await self._presence.online(meeting_id)]

    async def _add_matches(self, items: list[ListedMeeting], text: str) -> None:
        """Says where the words are, for meetings that were not found by their title. Only for those who are in them."""
        unexplained = [item for item in items if item.role is not None and text not in fold(item.meeting.title)]
        if not unexplained:
            return
        said = await self._index.match_transcripts([item.meeting.id for item in unexplained], text)
        for item in unexplained:
            item.match = await self._match_minutes(item.meeting.id, text) or said.get(item.meeting.id)

    async def _match_minutes(self, meeting_id: str, text: str) -> TextMatch | None:
        record = await self._minutes_repository.get_minutes(meeting_id)
        if record is None:
            return None
        for line in minutes_lines(record.minutes):
            if text in fold(line):
                return TextMatch("minutes", line)
        return None
