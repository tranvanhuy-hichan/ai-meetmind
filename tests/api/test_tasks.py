"""Tasks: from the minutes to done."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import text

NOON = datetime(2026, 11, 14, 5, 0, tzinfo=timezone.utc)  # 12:00 in Vietnam


@pytest.fixture
def meeting(client, make_user, make_org):
    host, huy, lan = make_user("host@example.com", "Lê Anh"), make_user("huy@example.com", "Trần Văn Huy"), make_user("lan@example.com", "Vũ Lan")
    body = {"org_id": make_org(host), "title": "Giao ban"}
    created = client.post("/api/meetings", json=body, headers=host.headers).json()
    for person in (huy, lan):
        client.post("/api/meetings/join", json={"invite_code": created["invite_code"]}, headers=person.headers)
    return f"/api/meetings/{created['id']}", host, huy, lan


def item(task: str, owner: str = "", due_date: str = "", **extra) -> dict:
    return {"task": task, "owner": owner, "due_date": due_date, "evidence_segment_id": None, **extra}


def save(client, path, user, items: list[dict]) -> dict:
    minutes = {"summary": "Tóm tắt", "topics": [], "decisions": [], "action_items": items}
    resp = client.put(f"{path}/minutes", json={"minutes": minutes, "status": "draft"}, headers=user.headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def tasks(client, user, **params) -> list[dict]:
    return client.get("/api/tasks", params=params, headers=user.headers).json()["items"]


def test_tasks_are_listed_finished_and_survive_edits(client, meeting, make_user):
    path, host, huy, lan = meeting
    saved = save(client, path, host, [item("Đặt phòng", "Lan"), item("Viết báo cáo", "Trần Văn Huy", "15/11/2026")])
    report = saved["tasks"][1]
    assert report["due_on"] == "2026-11-15" and saved["minutes"]["action_items"][1]["id"] == report["id"]

    assert [(t["task"], t["is_mine"], t["can_update"]) for t in tasks(client, huy)] == [("Viết báo cáo", True, True), ("Đặt phòng", False, False)]
    assert [t["task"] for t in tasks(client, lan, scope="mine")] == ["Đặt phòng"]
    assert tasks(client, make_user("x@example.com", "Người Ngoài")) == []

    done = {"is_done": True}
    assert client.patch(f"/api/tasks/{report['id']}", json=done, headers=lan.headers).status_code == 403
    assert client.patch(f"/api/tasks/{report['id']}", json=done, headers=huy.headers).status_code == 200
    assert client.patch("/api/tasks/missing", json=done, headers=huy.headers).status_code == 404

    # rewording a task, or drafting the same words again, does not reopen it
    reworded = saved["minutes"]["action_items"][1] | {"task": "Viết báo cáo quý"}
    save(client, path, host, [reworded])
    assert save(client, path, host, [item("viết báo cáo quý")])["tasks"][0]["is_done"] is True
    assert [t["task"] for t in tasks(client, huy, state="done")] == ["viết báo cáo quý"]
    assert tasks(client, huy) == []


def test_the_owner_is_reminded_once_the_day_before(client, meeting, outbox):
    path, host, huy, _ = meeting
    save(client, path, host, [item("Viết báo cáo", "Huy", "15/11/2026"), item("Việc xa", "Huy", "20/11/2026"), item("Chưa giao", "", "15/11/2026")])
    outbox.clear()
    reminders = client.app.state.container.reminders
    client.portal.call(lambda: reminders.send_due(NOON.replace(hour=18)))  # one in the morning
    assert outbox == []
    for _ in range(2):
        client.portal.call(lambda: reminders.send_due(NOON))
    assert [(mail.to, mail.subject) for mail in outbox] == [("huy@example.com", "Việc sắp đến hạn: Viết báo cáo")]


def test_minutes_from_before_tasks_are_tracked_once(client, meeting):
    path, host, huy, _ = meeting
    before = save(client, path, host, [item("Viết báo cáo", "Huy")])
    c = client.app.state.container

    async def forget() -> None:
        async with c.database.session() as s:
            await s.execute(text("DELETE FROM tasks"))
            await s.execute(text("UPDATE minutes SET search_text = NULL"))
            await s.commit()
        await c.minutes.track_older_minutes()

    client.portal.call(forget)
    after = client.get(f"{path}/minutes", headers=host.headers).json()
    assert [t["task"] for t in tasks(client, huy, scope="mine")] == ["Viết báo cáo"]
    assert after["updated_at"][:19] == before["updated_at"][:19]  # reading them again is not an edit
