from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from meetmind.modules.meeting.meeting_model import Connection, Meeting, MeetingPage, MeetingQuery, Participant, PresenterState, RaisedHand, TextMatch


class MeetRooms(Protocol):
    def authorize_url(self, state: str) -> str: ...

    async def create_room(self, code: str) -> str:
        """Exchanges the authorization code and creates a room. Returns its meeting URL."""
        ...


class VideoRooms(Protocol):
    """Rooms on a media server that MeetMind runs its own meetings on."""

    url: str

    def issue_token(self, room: str, identity: str, name: str, audio_only: bool = False) -> str:
        """A short-lived pass that lets one person into one room."""
        ...

    async def close(self, room: str) -> None:
        """Disconnects everybody. Closing a room that is already gone is not an error."""
        ...


class PresenceStore(Protocol):
    """Open connections per meeting. A connection that is not saved again in time counts as gone."""

    async def save(self, conn: Connection) -> None: ...

    async def remove(self, conn: Connection) -> None: ...

    async def connections(self, meeting_id: str) -> list[Connection]: ...


class PresenterStore(Protocol):
    async def get(self, meeting_id: str) -> PresenterState | None: ...

    async def put(self, meeting_id: str, state: PresenterState) -> None: ...

    async def put_if_absent(self, meeting_id: str, state: PresenterState) -> bool:
        """False when somebody else became the presenter first."""
        ...

    async def move(self, meeting_id: str, user_id: str, position: dict) -> int | None:
        """Stores the position and returns its sequence number; None when `user_id` is no longer the presenter."""
        ...

    async def delete(self, meeting_id: str) -> bool:
        """True when there was a presenter to remove."""
        ...


class HandStore(Protocol):
    async def add(self, meeting_id: str, user_id: str, name: str) -> None:
        """A hand that is up already keeps its place."""
        ...

    async def remove(self, meeting_id: str, user_id: str) -> None: ...

    async def clear(self, meeting_id: str) -> None: ...

    async def list(self, meeting_id: str) -> list[RaisedHand]:
        """First raised first."""
        ...


class MeetingLeases(Protocol):
    """Which API process is listening to the bot of a meeting. A lease expires unless its owner renews it."""

    async def acquire(self, meeting_id: str) -> bool: ...

    async def renew(self, meeting_id: str) -> bool:
        """False when another process owns the meeting now."""
        ...

    async def release(self, meeting_id: str) -> None: ...

    async def is_held(self, meeting_id: str) -> bool:
        """True when any process, this one included, owns the meeting."""
        ...


class MeetingIndex(Protocol):
    """Finds the meetings a person may see: their own, and the live open ones of their organizations."""

    async def find(self, query: MeetingQuery) -> MeetingPage: ...

    async def list_waiting_livekit(self, user_id: str, limit: int) -> list[str]:
        """Ids of LiveKit meetings, visible to the user once live, whose recording is not running."""
        ...

    async def match_transcripts(self, meeting_ids: list[str], text: str) -> dict[str, TextMatch]:
        """The first line of each meeting that contains the folded text."""
        ...


class MeetingRepository(Protocol):
    # meetings
    async def create_meeting(self, org_id: str, owner_id: str, title: str, meet_url: str | None, scheduled_at, platform: str = "meet", invite_only: bool = True, audio_only: bool = False, push_to_talk: bool = False, same_room: bool = False) -> Meeting: ...
    async def get_meeting(self, meeting_id: str) -> Meeting | None: ...
    async def get_meeting_by_code(self, code: str) -> Meeting | None: ...
    async def list_meetings_by_status(self, statuses: list[str]) -> list[Meeting]: ...
    async def claim_starting_meetings(self, start: datetime, end: datetime) -> list[Meeting]:
        """Meetings planned in that range and not reminded of yet. Each is returned only once, to one process."""
        ...
    async def update_meeting(self, meeting_id: str, **fields: Any) -> None: ...
    # participants
    async def add_participant(self, meeting_id: str, user_id: str, role: str, display_lang: str | None) -> Participant: ...
    async def get_participant(self, meeting_id: str, user_id: str) -> Participant | None: ...
    async def list_participants(self, meeting_id: str) -> list[Participant]: ...
    async def update_participant(self, meeting_id: str, user_id: str, **fields: Any) -> None: ...
