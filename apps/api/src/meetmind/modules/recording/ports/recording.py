from __future__ import annotations

from pathlib import Path
from typing import Protocol


class AudioEncoder(Protocol):
    async def encode(self, pcm_path: Path) -> bytes:
        ...
