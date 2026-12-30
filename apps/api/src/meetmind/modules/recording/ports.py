from __future__ import annotations

from pathlib import Path
from typing import Protocol


class AudioEncoder(Protocol):
    async def encode(self, pcm_path: Path) -> bytes:
        """Raw 16 kHz mono 16-bit sound in, an AAC file (.m4a) out."""
        ...
