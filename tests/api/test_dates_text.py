from __future__ import annotations

import logging
from datetime import date

import pytest

from meetmind.app.log_filter import HideTokens
from meetmind.modules.minutes.services.minutes import find_owner, identify_items
from meetmind.common.dates import parse_due_date
from meetmind.modules.minutes.models.minutes import ActionItem
from meetmind.modules.meeting.models.meeting import Participant
from meetmind.modules.task.models.task import Task
from meetmind.common.text import fold

TUESDAY = date(2026, 12, 29)


@pytest.mark.parametrize(
    "spoken, due",
    [
        ("15/11", date(2026, 11, 15)),
        ("trước 10/1", date(2027, 1, 10)),    # said in December
        ("ngày 5 tháng 1 năm 2027", date(2027, 1, 5)),
        ("2026-12-31", date(2026, 12, 31)),
        ("ngày mai", date(2026, 12, 30)),
        ("thứ Sáu", date(2027, 1, 1)),
        ("thứ 3", date(2027, 1, 5)),          # today is one already
        ("thứ hai tuần sau", date(2027, 1, 4)),
        ("next Friday", date(2027, 1, 1)),
        ("cuối tháng", None),
        ("31/02", None),
        ("", None),
    ],
)
def test_due_dates_as_people_say_them(spoken, due):
    assert parse_due_date(spoken, TUESDAY) == due


def test_text_is_compared_without_accents():
    assert fold("Đặng  Thị ÁNH") == "dang thi anh"


def test_an_owner_is_found_by_full_or_last_name_when_only_one_fits():
    people = [Participant("m", "1", "host", name="Trần Văn Huy"), Participant("m", "2", "member", name="Lê Lan"), Participant("m", "3", "member", name="Vũ Lan")]
    assert find_owner("trần văn huy", people) == "1" and find_owner("Huy", people) == "1"
    assert find_owner("Lan", people) is None and find_owner("", people) is None


def test_an_item_keeps_its_task_through_edits():
    known = [Task("a", "m", "Viết báo cáo"), Task("b", "m", "Gửi email")]
    items = [ActionItem("Gửi email"), ActionItem("Viết báo cáo quý", id="a"), ActionItem("Mới", id="of-another-meeting")]
    ids = [item.id for item in identify_items(items, known)]
    assert ids[:2] == ["b", "a"] and ids[2] not in ("", "a", "b", "of-another-meeting")


def test_tokens_do_not_reach_the_log():
    record = logging.LogRecord("uvicorn.error", logging.INFO, "", 0, '%s - "WebSocket %s" [accepted]', ("1.2.3.4", "/ws/meetings/m?token=abc.def"), None)
    HideTokens().filter(record)
    assert record.getMessage() == '1.2.3.4 - "WebSocket /ws/meetings/m?token=***" [accepted]'
