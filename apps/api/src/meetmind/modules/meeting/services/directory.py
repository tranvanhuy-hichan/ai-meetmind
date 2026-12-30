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
from meetmind.modules.minutes.schemas.minutes import minutes_lines
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.organization.repositories.organization import OrganizationRepository

MAX_ROOMS_TO_CHECK = 50
OVERVIEW_SIZES = {MeetingFilter.LIVE: 12, MeetingFilter.UPCOMING: 4, MeetingFilter.RECENT: 4, MeetingFilter.READY: 4}


class MeetingDirectory:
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
        if status.is_over:
            return False
        if meeting.platform != LIVEKIT:
            return False
        people = await self._presence.online(meeting.id)
        return len(people) > 0

    async def page(self, user_id: str, show: MeetingFilter, org_id: str | None, text: str, page: int, page_size: int) -> MeetingPage:
        search_text = fold(text)
        query = MeetingQuery(user_id, show, org_id, search_text, page=page, page_size=page_size)
        query.occupied_ids = await self._occupied_rooms(user_id)
        if query.text:
            query.text_org_ids = await self._orgs_named(user_id, query.text)

        found = await self._index.find(query)
        if query.text:
            await self._add_matches(found.items, query.text)
        return found

    async def overview(self, user_id: str) -> dict[str, list[ListedMeeting]]:
        occupied_ids = await self._occupied_rooms(user_id)

        lists = {}
        for show, size in OVERVIEW_SIZES.items():
            query = MeetingQuery(user_id, show, occupied_ids=occupied_ids, page_size=size)
            found = await self._index.find(query)
            lists[show.value] = found.items
        return lists

    async def _occupied_rooms(self, user_id: str) -> list[str]:
        waiting_ids = await self._index.list_waiting_livekit(user_id, MAX_ROOMS_TO_CHECK)

        occupied_ids = []
        for meeting_id in waiting_ids:
            people = await self._presence.online(meeting_id)
            if people:
                occupied_ids.append(meeting_id)
        return occupied_ids

    async def _orgs_named(self, user_id: str, text: str) -> list[str]:
        memberships = await self._organization_repository.list_orgs_for_user(user_id)

        organization_ids = []
        for organization, _ in memberships:
            if text in fold(organization.name):
                organization_ids.append(organization.id)
        return organization_ids

    async def _add_matches(self, items: list[ListedMeeting], text: str) -> None:
        unexplained_items = self._items_without_title_match(items, text)
        if not unexplained_items:
            return

        meeting_ids = [item.meeting.id for item in unexplained_items]
        transcript_matches = await self._index.match_transcripts(meeting_ids, text)
        for item in unexplained_items:
            match = await self._match_minutes(item.meeting.id, text)
            if match is None:
                match = transcript_matches.get(item.meeting.id)
            item.match = match

    def _items_without_title_match(self, items: list[ListedMeeting], text: str) -> list[ListedMeeting]:
        unexplained_items = []
        for item in items:
            if item.role is None:
                continue
            if text in fold(item.meeting.title):
                continue
            unexplained_items.append(item)
        return unexplained_items

    async def _match_minutes(self, meeting_id: str, text: str) -> TextMatch | None:
        record = await self._minutes_repository.get_minutes(meeting_id)
        if record is None:
            return None
        for line in minutes_lines(record.minutes):
            if text in fold(line):
                return TextMatch("minutes", line)
        return None
