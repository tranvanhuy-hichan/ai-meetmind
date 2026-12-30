"""Lists of meetings: pages, search, rooms with people inside, planning and reminders."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from meetmind.modules.meeting.meeting_model import Connection
from meetmind.modules.live.transcript_model import Segment


@pytest.fixture
def host(make_user):
    return make_user("host@example.com", "Lê Minh Anh")


@pytest.fixture
def org(host, make_org):
    return make_org(host, "Phòng Kỹ thuật")


def container(client):
    return client.app.state.container


def create(client, user, org: str, title: str, **extra) -> str:
    resp = client.post("/api/meetings", json={"org_id": org, "title": title, **extra}, headers=user.headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def find(client, user, **params) -> dict:
    resp = client.get("/api/meetings", params=params, headers=user.headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def in_minutes(minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def test_pages_and_counts(client, host, org):
    ids = [create(client, host, org, f"Phiên {n}") for n in range(5)]
    repo = container(client).meeting_repository
    client.portal.call(lambda: repo.update_meeting(ids[0], status="live"))
    client.portal.call(lambda: repo.update_meeting(ids[1], status="ready"))

    first, second = find(client, host, page_size=3), find(client, host, page_size=3, page=2)
    assert first["total"] == 5 and first["items"][0]["id"] == ids[0]  # live ones come first
    assert len(first["items"]) == 3 and len(second["items"]) == 2
    assert {m["id"] for m in first["items"] + second["items"]} == set(ids)
    assert first["counts"] == {"all": 5, "live": 1, "upcoming": 0, "ready": 1, "recent": 4}
    assert [m["id"] for m in find(client, host, state="ready")["items"]] == [ids[1]]
    assert client.get("/api/meetings", params={"page_size": 1000}, headers=host.headers).status_code == 422


def test_search_reads_titles_organizations_speech_and_minutes(client, host, org, make_user, make_org):
    spoken, plain = create(client, host, org, "Giao ban"), create(client, host, make_org(host, "Kế toán"), "Đối soát 100%")
    c = container(client)
    line = Segment("s1", spoken, "Trần Văn B", 0, 1000, "Ngân sách quý sau tăng mười phần trăm.")
    client.portal.call(lambda: c.transcript_repository.add_segment(line))
    minutes = {"summary": "", "decisions": [{"text": "Đổi nhà cung cấp"}], "action_items": [], "topics": []}
    client.put(f"/api/meetings/{spoken}/minutes", json={"minutes": minutes}, headers=host.headers)

    def ids(text: str) -> list[str]:
        return [m["id"] for m in find(client, host, q=text)["items"]]

    assert ids("doi soat") == [plain] and ids("ke toan") == [plain] and ids("100%") == [plain]
    assert ids("%") == [plain]  # a wildcard is an ordinary character
    said = find(client, host, q="ngan sach")["items"][0]
    assert said["id"] == spoken and said["match"] == {"kind": "transcript", "text": line.text, "speaker": "Trần Văn B"}
    assert find(client, host, q="nhà cung cấp")["items"][0]["match"]["text"] == "Đổi nhà cung cấp"
    assert ids("không có") == []


def test_what_was_said_is_not_searchable_from_outside(client, host, org, make_user):
    colleague = make_user("c@example.com", "Đồng Nghiệp")
    client.post(f"/api/orgs/{org}/invitations", json={"emails": [colleague.email], "role": "member"}, headers=host.headers)
    meeting = create(client, host, org, "Giao ban", invite_only=False)
    c = container(client)
    client.portal.call(lambda: c.meeting_repository.update_meeting(meeting, status="live"))
    client.portal.call(lambda: c.transcript_repository.add_segment(Segment("s1", meeting, "A", 0, 1, "Chuyện lương thưởng")))
    assert find(client, colleague, q="giao ban")["total"] == 1
    assert find(client, colleague, q="lương")["total"] == 0


def test_a_livekit_room_with_people_inside_is_live(client, host, org, make_user):
    colleague = make_user("c@example.com", "Đồng Nghiệp")
    client.post(f"/api/orgs/{org}/invitations", json={"emails": [colleague.email], "role": "member"}, headers=host.headers)
    room = create(client, host, org, "Họp nhanh", platform="livekit", invite_only=False)
    private = create(client, host, org, "Riêng", platform="livekit", invite_only=True)
    meet = create(client, host, org, "Meet", platform="meet", invite_only=False)
    assert find(client, colleague)["total"] == 0

    presence = container(client).presence
    tabs = [Connection(f"t{n}", meeting, host.user_id, "Anh") for n, meeting in enumerate((room, private, meet))]
    for tab in tabs:
        client.portal.call(lambda tab=tab: presence.save(tab))
    seen = find(client, colleague)["items"]
    assert [(m["id"], m["is_live"], m["status"], m["role"]) for m in seen] == [(room, True, "created", None)]
    home = client.get("/api/meetings/overview", headers=host.headers).json()
    assert {m["id"] for m in home["live"]} == {room, private} and [m["id"] for m in home["recent"]] == [meet]

    client.portal.call(lambda: presence.leave(tabs[0]))
    assert find(client, colleague)["total"] == 0


def test_access_can_be_changed_later_by_managers_only(client, host, org, make_user):
    colleague = make_user("c@example.com", "Đồng Nghiệp")
    client.post(f"/api/orgs/{org}/invitations", json={"emails": [colleague.email], "role": "member"}, headers=host.headers)
    link = "https://meet.google.com/abc-defg-hij"
    path = f"/api/meetings/{create(client, host, org, 'Giao ban', meet_url=link, invite_only=False)}"
    client.post(f"{path}/join", headers=colleague.headers)
    assert client.patch(path, json={"invite_only": True}, headers=colleague.headers).status_code == 403
    changed = client.patch(path, json={"invite_only": True}, headers=host.headers).json()
    assert changed["invite_only"] is True and changed["meet_url"] == link  # what was not sent stays
    assert client.get(path, headers=colleague.headers).status_code == 200  # those already in stay in


def test_planning_a_meeting_and_one_reminder(client, host, org, outbox):
    body = {"org_id": org, "title": "Quá khứ", "scheduled_at": in_minutes(-60)}
    assert client.post("/api/meetings", json=body, headers=host.headers).status_code == 400
    later = create(client, host, org, "Tuần sau", scheduled_at=in_minutes(7 * 24 * 60))
    soon = create(client, host, org, "Lát nữa", scheduled_at=in_minutes(10))
    assert [m["id"] for m in find(client, host, state="upcoming")["items"]] == [soon, later]
    client.post(f"/api/meetings/{soon}/invitations", json={"emails": ["new@example.com"]}, headers=host.headers)
    assert "Thời gian: " in outbox[-1].body

    outbox.clear()
    reminders = container(client).reminders
    for _ in range(2):
        client.portal.call(lambda: reminders.send_due(datetime.now(timezone.utc)))
    mails = [mail for mail in outbox if mail.subject == "Sắp họp: Lát nữa"]
    assert sorted(mail.to for mail in mails) == ["host@example.com", "new@example.com"] and len(outbox) == 2

    client.patch(f"/api/meetings/{soon}", json={"scheduled_at": in_minutes(12)}, headers=host.headers)
    client.portal.call(lambda: reminders.send_due(datetime.now(timezone.utc)))
    assert len(outbox) == 4  # a new time is a new reminder
    client.portal.call(lambda: container(client).meeting_repository.update_meeting(soon, status="live"))
    assert client.patch(f"/api/meetings/{soon}", json={"scheduled_at": None}, headers=host.headers).status_code == 400
