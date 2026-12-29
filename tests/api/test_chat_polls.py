from __future__ import annotations

import pytest


@pytest.fixture
def room(client, make_user, make_org):
    host, guest = make_user("a@x.vn", "Lan"), make_user("b@x.vn", "Đức")
    org = make_org(host)
    meeting = client.post("/api/meetings", json={"org_id": org, "title": "Họp"}, headers=host.headers).json()
    client.post("/api/meetings/join", json={"invite_code": meeting["invite_code"]}, headers=guest.headers)
    return host, guest, f"/api/meetings/{meeting['id']}"


def until(ws, kind: str) -> dict:
    while (event := ws.receive_json())["type"] != kind:
        pass
    return event


def create_poll(client, host, path, **extra) -> dict:
    body = {"question": "Chốt lịch nào?", "options": ["Thứ hai", "Thứ ba"], **extra}
    resp = client.post(f"{path}/polls", json=body, headers=host.headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_a_message_reaches_everybody_and_is_kept(client, room):
    host, guest, path = room
    with client.websocket_connect(f"/ws{path.removeprefix('/api')}", subprotocols=host.socket) as ws:
        sent = client.post(f"{path}/messages", json={"text": "  Chào cả nhà  "}, headers=guest.headers).json()
        assert until(ws, "chat.message")["message"] == sent
    assert sent["text"] == "Chào cả nhà" and sent["name"] == "Đức"
    assert client.get(f"{path}/messages", headers=host.headers).json() == [sent]


def test_chat_refuses_empty_text_and_strangers(client, room, make_user):
    host, _, path = room
    stranger = make_user("c@x.vn", "Lạ")
    assert client.post(f"{path}/messages", json={"text": "  "}, headers=host.headers).status_code == 400
    assert client.get(f"{path}/messages", headers=stranger.headers).status_code == 403
    assert client.get(f"{path}/polls", headers=stranger.headers).status_code == 403


def test_everybody_sees_the_poll_and_its_totals_but_not_who_voted(client, room):
    host, guest, path = room
    with client.websocket_connect(f"/ws{path.removeprefix('/api')}", subprotocols=guest.socket) as ws:
        poll = create_poll(client, host, path)
        assert until(ws, "poll.changed")["poll"]["question"] == "Chốt lịch nào?"
        client.put(f"{path}/polls/{poll['id']}/vote", json={"choices": [1]}, headers=host.headers)
        shown = until(ws, "poll.changed")["poll"]
    assert [option["votes"] for option in shown["options"]] == [0, 1]
    assert "my_choices" not in shown and host.user_id not in str(shown)
    assert client.get(f"{path}/polls", headers=host.headers).json()[0]["my_choices"] == [1]
    assert client.get(f"{path}/polls", headers=guest.headers).json()[0]["my_choices"] == []


def test_voting_again_replaces_the_vote(client, room):
    host, guest, path = room
    vote = f"{path}/polls/{create_poll(client, host, path)['id']}/vote"
    client.put(vote, json={"choices": [0]}, headers=guest.headers)
    again = client.put(vote, json={"choices": [1]}, headers=guest.headers).json()
    assert [option["votes"] for option in again["options"]] == [0, 1]
    assert again["voter_count"] == 1 and again["revision"] == 2


def test_choices_have_to_fit_the_poll(client, room):
    host, guest, path = room
    single = f"{path}/polls/{create_poll(client, host, path)['id']}/vote"
    for choices in ([], [2], [-1], [0, 1]):
        assert client.put(single, json={"choices": choices}, headers=guest.headers).status_code == 400
    several = f"{path}/polls/{create_poll(client, host, path, is_multiple=True)['id']}/vote"
    assert client.put(several, json={"choices": [0, 1]}, headers=guest.headers).json()["voter_count"] == 1


def test_only_hosts_ask_and_close_and_a_closed_poll_takes_no_votes(client, room):
    host, guest, path = room
    body = {"question": "?", "options": ["a", "b"]}
    assert client.post(f"{path}/polls", json=body, headers=guest.headers).status_code == 403
    poll = f"{path}/polls/{create_poll(client, host, path)['id']}"
    assert client.post(f"{poll}/close", headers=guest.headers).status_code == 403
    assert client.post(f"{poll}/close", headers=host.headers).status_code == 204
    assert client.post(f"{poll}/close", headers=host.headers).status_code == 204
    assert client.put(f"{poll}/vote", json={"choices": [0]}, headers=guest.headers).status_code == 400


@pytest.mark.parametrize("options", [["một"], ["a", "A"], ["a", " "], [str(i) for i in range(9)]])
def test_a_poll_needs_two_to_eight_different_options(client, room, options):
    host, _, path = room
    assert client.post(f"{path}/polls", json={"question": "?", "options": options}, headers=host.headers).status_code == 400


def test_a_poll_is_only_reachable_through_its_own_meeting(client, room, make_org):
    host, _, path = room
    poll = create_poll(client, host, path)
    other = client.post("/api/meetings", json={"org_id": make_org(host), "title": "Khác"}, headers=host.headers).json()
    resp = client.put(f"/api/meetings/{other['id']}/polls/{poll['id']}/vote", json={"choices": [0]}, headers=host.headers)
    assert resp.status_code == 404
