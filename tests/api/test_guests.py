"""Guests get in only with the host's yes, and only into that meeting."""
from __future__ import annotations

import pytest
from starlette.websockets import WebSocketDisconnect

pytestmark = pytest.mark.timeout(30)


@pytest.fixture
def room(client, make_user, make_org):
    host = make_user("host@example.com", "Chủ trì")
    org = make_org(host)
    body = {"org_id": org, "title": "Họp tại chỗ", "platform": "livekit"}
    client.app.state.container.video_rooms = client.app.state.container.video_rooms or object()
    created = client.post("/api/meetings", json=body, headers=host.headers)
    assert created.status_code == 200, created.text
    return host, org, created.json()["id"]


def _knock(client, host, meeting):
    code = client.post(f"/api/meetings/{meeting}/guests/link", headers=host.headers).json()["code"]
    assert client.get(f"/api/guest/{code}").json() == {"title": "Họp tại chỗ"}
    return code, client.post(f"/api/guest/{code}/requests", json={"name": "  Khách   A "}).json()


def _status(client, request, secret=None):
    return client.post(f"/api/guest/requests/{request['id']}/status", json={"secret": secret or request["secret"]})


def _admit(client, host, meeting):
    _, request = _knock(client, host, meeting)
    decided = client.post(f"/api/meetings/{meeting}/guests/requests/{request['id']}", json={"approve": True}, headers=host.headers)
    assert decided.status_code == 204, decided.text
    token = _status(client, request).json()["token"]
    return token, {"Authorization": f"Bearer {token}"}


def test_no_token_before_the_host_says_yes(client, room):
    host, _, meeting = room
    _, request = _knock(client, host, meeting)
    assert _status(client, request).json() == {"status": "pending", "token": None, "meeting_id": None}
    assert _status(client, request, "wrong").status_code == 404
    waiting = client.get(f"/api/meetings/{meeting}/guests", headers=host.headers).json()["waiting"]
    assert waiting == [{"id": request["id"], "name": "Khách A"}]


def test_a_guest_sees_their_meeting_and_nothing_else(client, room):
    host, org, meeting = room
    token, guest = _admit(client, host, meeting)

    page = client.get(f"/api/meetings/{meeting}", headers=guest).json()
    assert {p["email"] for p in page["participants"]} == {""}
    assert page["meeting"]["invite_code"] is None
    assert client.post(f"/api/meetings/{meeting}/messages", json={"text": "chào"}, headers=guest).status_code < 300
    assert client.get("/api/me", headers=guest).json()["is_guest"] is True

    other = client.post("/api/meetings", json={"org_id": org, "title": "Khác"}, headers=host.headers).json()["id"]
    closed = [
        ("get", "/api/meetings", None),
        ("get", f"/api/meetings/{other}", None),
        ("get", "/api/orgs", None),
        ("post", "/api/orgs", {"name": "x"}),
        ("get", "/api/tasks", None),
        ("patch", "/api/me", {"name": "x"}),
        ("get", f"/api/meetings/{meeting}/recordings", None),
        ("get", f"/api/meetings/{meeting}/minutes", None),
        ("post", f"/api/meetings/{meeting}/questions", {"question": "gì?"}),
        ("post", f"/api/meetings/{meeting}/end", None),
        ("get", f"/api/meetings/{meeting}/guests", None),
    ]
    for method, path, body in closed:
        response = client.request(method, path, json=body, headers=guest)
        assert response.status_code == 403, (method, path, response.status_code)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/meetings/{other}", subprotocols=["meetmind", token]) as ws:
            ws.receive_json()
    with client.websocket_connect(f"/ws/meetings/{meeting}", subprotocols=["meetmind", token]) as ws:
        assert ws.receive_json()["type"] == "hello"


def test_a_guest_cannot_be_promoted_and_a_closed_link_is_dead(client, room):
    host, _, meeting = room
    _, guest = _admit(client, host, meeting)
    guest_id = client.get("/api/me", headers=guest).json()["id"]
    promoted = client.put(f"/api/meetings/{meeting}/participants/{guest_id}", json={"role": "cohost"}, headers=host.headers)
    assert promoted.status_code == 400

    code, request = _knock(client, host, meeting)
    assert client.delete(f"/api/meetings/{meeting}/guests/link", headers=host.headers).status_code == 204
    assert client.get(f"/api/guest/{code}").status_code == 404
    assert _status(client, request).json()["status"] == "rejected"
