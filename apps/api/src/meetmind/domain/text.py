"""Vietnamese text as people type it in a hurry: without accents, in any case."""
from __future__ import annotations

import unicodedata


def fold(text: str) -> str:
    """'Phân công  Kiểm thử' -> 'phan cong kiem thu'. Both sides of a search go through here."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(without_accents.replace("đ", "d").split())
