"""The speaking queue over the socket: order, who may lower whose hand, and keeping a place."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.timeout(30)


def _queue_until(ws, expected: list[str], limit: int = 40) -> None:
    seen = None
    for _ in range(limit):
        event = ws.receive_json()
        if event["type"] == "hands":
            seen = [hand["user_id"] for hand in event["hands"]]
            if seen == expected:
                return
    raise AssertionError(f"queue never became {expected}, last was {seen}")


def test_hands_queue_in_order_and_only_managers_lower_others(client, make_user, make_org):
    host = make_user("host@example.com", "Chủ trì")
    lan = make_user("lan@example.com", "Lan")
    duc = make_user("duc@example.com", "Đức")
    meeting = client.post("/api/meetings", json={"org_id": make_org(host), "title": "Họp"}, headers=host.headers).json()
    path = f"/ws/meetings/{meeting['id']}"
    for member in (lan, duc):
        client.post("/api/meetings/join", json={"invite_code": meeting["invite_code"]}, headers=member.headers)

    with client.websocket_connect(path, subprotocols=host.socket) as hws:
        assert hws.receive_json()["hands"] == []
        with client.websocket_connect(path, subprotocols=duc.socket) as dws:
            with client.websocket_connect(path, subprotocols=lan.socket) as lws:
                lws.send_json({"type": "hand.raise"})
                _queue_until(hws, [lan.user_id])
                dws.send_json({"type": "hand.raise"})
                lws.send_json({"type": "hand.raise"})  # pressing again keeps the place
                _queue_until(hws, [lan.user_id, duc.user_id])

                dws.send_json({"type": "hand.lower", "user_id": lan.user_id})
                dws.send_json({"type": "hand.lower_all"})
                errors = 0
                while errors < 2:
                    errors += dws.receive_json()["type"] == "error"

            _queue_until(hws, [duc.user_id])  # Lan's connection dropped
            with client.websocket_connect(path, subprotocols=lan.socket) as lws:
                _queue_until(hws, [lan.user_id, duc.user_id])  # and is first again

                hws.send_json({"type": "hand.lower", "user_id": lan.user_id})
                _queue_until(lws, [duc.user_id])
                hws.send_json({"type": "hand.lower_all"})
                _queue_until(dws, [])
