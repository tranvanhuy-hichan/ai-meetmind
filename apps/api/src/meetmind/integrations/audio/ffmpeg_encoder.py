from __future__ import annotations

import asyncio
from pathlib import Path

from meetmind.integrations.speech.whisper_stream_client import SAMPLE_RATE


class FfmpegEncoder:
    """AAC at 32 kbit/s: about 14 MB an hour, and every browser plays it."""

    async def encode(self, pcm_path: Path) -> bytes:
        out = pcm_path.with_suffix(".m4a")
        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", str(pcm_path),
            "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", str(out),
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, errors = await process.communicate()
            if process.returncode != 0:
                raise RuntimeError(f"ffmpeg failed: {errors.decode(errors='replace')[-500:]}")
            return await asyncio.to_thread(out.read_bytes)
        finally:
            if process.returncode is None:
                process.kill()
            out.unlink(missing_ok=True)
