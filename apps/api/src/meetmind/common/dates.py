"""Dates as people say them in a meeting, and the clock they live by."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from meetmind.common.text import fold

LOCAL_TIME = timezone(timedelta(hours=7))  # Vietnam has no summer time

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DAY_MONTH = re.compile(r"\b(\d{1,2})\s*(?:/|-|\.|thang)\s*(\d{1,2})(?:\s*(?:/|-|\.|nam)\s*(\d{4}|\d{2}))?\b")
_WEEKDAYS = [
    r"thu (?:hai|2)|monday",
    r"thu (?:ba|3)|tuesday",
    r"thu (?:tu|4)|wednesday",
    r"thu (?:nam|5)|thursday",
    r"thu (?:sau|6)|friday",
    r"thu (?:bay|7)|saturday",
    r"chu nhat|sunday",
]
_LONG_PAST = timedelta(days=60)


def as_utc(moment: datetime) -> datetime:
    """A time without a zone is UTC: SQLite drops the zone of what it stores."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def local_date(moment: datetime) -> date:
    return as_utc(moment).astimezone(LOCAL_TIME).date()


def format_local(moment: datetime) -> str:
    return as_utc(moment).astimezone(LOCAL_TIME).strftime("%H:%M ngày %d/%m/%Y")


def parse_due_date(spoken: str, said_on: date) -> date | None:
    """'15/11', '2026-12-30', 'thứ Sáu tuần sau', 'ngày mai' -> a date; None when it names no particular day."""
    text = fold(spoken)
    iso = _ISO.search(text)
    if iso:
        return _date(int(iso[1]), int(iso[2]), int(iso[3]))
    numbers = _DAY_MONTH.search(text)
    if numbers:
        return _from_day_and_month(int(numbers[1]), int(numbers[2]), numbers[3], said_on)
    if re.search(r"\bhom nay\b|\btoday\b", text):
        return said_on
    if re.search(r"\bngay mai\b|\btomorrow\b", text):
        return said_on + timedelta(days=1)
    for weekday, names in enumerate(_WEEKDAYS):
        if re.search(rf"\b(?:{names})\b", text):
            return _from_weekday(weekday, text, said_on)
    return None


def _from_day_and_month(day: int, month: int, year: str | None, said_on: date) -> date | None:
    if year:
        return _date(int(year) if len(year) == 4 else 2000 + int(year), month, day)
    due = _date(said_on.year, month, day)
    if due and due < said_on - _LONG_PAST:
        return _date(said_on.year + 1, month, day)  # "10/1" said in December
    return due


def _from_weekday(weekday: int, text: str, said_on: date) -> date:
    if re.search(r"\btuan (?:sau|toi)\b|\bnext week\b", text):
        next_monday = said_on + timedelta(days=7 - said_on.weekday())
        return next_monday + timedelta(days=weekday)
    days_ahead = (weekday - said_on.weekday()) % 7
    return said_on + timedelta(days=days_ahead or 7)


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
