"""python -m meetmind.app.list_workers: the workers this installation knows at the moment (make workers)."""
from __future__ import annotations

import asyncio

from meetmind.app.settings import Settings
from meetmind.app.shared_state import build_shared_state
from meetmind.modules.live.models.worker import WorkerKind

_TITLES = {WorkerKind.API: "API", WorkerKind.TRANSCRIPTION: "Phiên âm"}


async def main() -> None:
    shared = build_shared_state(Settings())
    try:
        for kind, title in _TITLES.items():
            workers = await shared.workers.alive(kind)
            print(f"{title}: {len(workers)} worker ngoài máy chính")
            for worker in workers:
                print(f"  {worker.name}  {worker.address}")
    finally:
        await shared.close()


if __name__ == "__main__":
    asyncio.run(main())
