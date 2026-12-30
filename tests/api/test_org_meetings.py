"""Live meetings of an organization: who sees them, and who may walk in without a code."""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from meetmind.app.database import Database
from meetmind.modules.meeting.meeting_repository import SqlMeetingRepository
from meetmind.modules.organization.organization_repository import SqlOrganizationRepository
from meetmind.modules.auth.user_repository import SqlUserRepository

MEET_LINK = "https://meet.google.com/abc-defg-hij"


@pytest.fixture
def team(client, make_user, make_org):
    """An organization with its owner and one member, and somebody from outside."""
    owner = make_user("owner@example.com", "Chủ Trì")
    colleague = make_user("colleague@example.com", "Đồng Nghiệp")
    outsider = make_user("outsider@example.com", "Người Ngoài")
    org = make_org(owner)
    invited = client.post(f"/api/orgs/{org}/invitations", json={"emails": [colleague.email], "role": "member"}, headers=owner.headers)
    assert invited.status_code == 200, invited.text
    return org, owner, colleague, outsider


def create(client, owner, org: str, **choices) -> str:
    body = {"org_id": org, "title": "Giao ban", "meet_url": MEET_LINK, **choices}
    resp = client.post("/api/meetings", json=body, headers=owner.headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def set_status(client, meeting_id: str, status: str) -> None:
    client.portal.call(lambda: client.app.state.container.meeting_repository.update_meeting(meeting_id, status=status))


def listed(client, user) -> dict[str, dict]:
    return {m["id"]: m for m in client.get("/api/meetings", headers=user.headers).json()["items"]}


def test_a_live_open_meeting_is_shown_to_the_organization_only(client, team):
    org, owner, colleague, outsider = team
    meeting_id = create(client, owner, org, invite_only=False)
    assert meeting_id not in listed(client, colleague)  # nothing to join before it starts

    set_status(client, meeting_id, "live")
    seen = listed(client, colleague)[meeting_id]
    assert seen["role"] is None
    assert seen["meet_url"] is None and seen["invite_code"] is None  # joining comes first
    assert meeting_id not in listed(client, outsider)
    assert listed(client, owner)[meeting_id]["role"] == "host"

    set_status(client, meeting_id, "ready")
    assert meeting_id not in listed(client, colleague)


def test_a_member_joins_without_a_code(client, team):
    org, owner, colleague, outsider = team
    meeting_id = create(client, owner, org, invite_only=False)
    set_status(client, meeting_id, "live")
    assert client.get(f"/api/meetings/{meeting_id}", headers=colleague.headers).status_code == 403
    assert client.post(f"/api/meetings/{meeting_id}/join", headers=outsider.headers).status_code == 403

    for _ in range(2):  # a second click changes nothing
        joined = client.post(f"/api/meetings/{meeting_id}/join", headers=colleague.headers)
        assert joined.status_code == 200 and joined.json()["role"] == "member"
        assert joined.json()["meet_url"] == MEET_LINK
    mine = [m for m in client.get("/api/meetings", headers=colleague.headers).json()["items"] if m["id"] == meeting_id]
    assert [m["role"] for m in mine] == ["member"]


def test_an_invite_only_meeting_stays_hidden_and_closed(client, team):
    org, owner, colleague, _ = team
    chosen, by_default = create(client, owner, org, invite_only=True), create(client, owner, org)
    for meeting_id in (chosen, by_default):
        set_status(client, meeting_id, "live")
        assert meeting_id not in listed(client, colleague)
        assert client.post(f"/api/meetings/{meeting_id}/join", headers=colleague.headers).status_code == 403


def test_nobody_new_joins_a_finished_meeting_and_former_members_lose_sight(client, team):
    org, owner, colleague, _ = team
    finished, live = create(client, owner, org, invite_only=False), create(client, owner, org, invite_only=False)
    set_status(client, finished, "ready")
    set_status(client, live, "live")
    assert client.post(f"/api/meetings/{finished}/join", headers=colleague.headers).status_code == 400

    client.delete(f"/api/orgs/{org}/members/{colleague.user_id}", headers=owner.headers)
    assert live not in listed(client, colleague)
    assert client.post(f"/api/meetings/{live}/join", headers=colleague.headers).status_code == 403


def test_meetings_from_before_the_choice_stay_invite_only(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'old.db'}"

    async def upgrade() -> bool:
        database = Database(url)
        users, orgs, meetings = (
            SqlUserRepository(database.session),
            SqlOrganizationRepository(database.session),
            SqlMeetingRepository(database.session),
        )
        await database.create_schema()
        user = await users.create_user("a@example.com", "A")
        org = await orgs.create_org("Cũ", user.id)
        meeting = await meetings.create_meeting(org.id, user.id, "Phiên cũ", None, None, invite_only=False)
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            await conn.execute(text("ALTER TABLE meetings DROP COLUMN invite_only"))
        await engine.dispose()
        await database.create_schema()
        upgraded = await meetings.get_meeting(meeting.id)
        await database.dispose()
        return upgraded.invite_only

    assert asyncio.run(upgrade()) is True
