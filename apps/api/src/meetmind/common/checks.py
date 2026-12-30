"""Checks that every service repeats."""
from __future__ import annotations

from typing import TypeVar

from meetmind.common.errors import Invalid, NotFound

T = TypeVar("T")


def require_found(value: T | None, message: str) -> T:
    if value is None:
        raise NotFound(message)
    return value


def require_text(value: str, max_length: int, label: str) -> str:
    """The trimmed text, which must be neither empty nor too long. `label` names it in the message."""
    text = value.strip()
    if not text:
        raise Invalid(f"Hãy nhập {label.lower()}")
    if len(text) > max_length:
        raise Invalid(f"{label} dài tối đa {max_length} ký tự")
    return text
