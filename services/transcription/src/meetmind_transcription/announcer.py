from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

EVERY_S = 10
TIMEOUT_S = 8


class Announcer:
    def __init__(self, server_url: str, api_key: str, name: str, address: str, every_s: float = EVERY_S):
        base_url = server_url.rstrip("/")
        self._url = base_url + "/api/workers/transcription"
        self._key = api_key
        worker = {"name": name, "address": address}
        self._body = json.dumps(worker).encode()
        self._address = address
        self._every = every_s
        self._status = ""

    async def run(self) -> None:
        while True:
            status = await asyncio.to_thread(self._announce)
            self._report(status)
            await asyncio.sleep(self._every)

    async def leave(self) -> None:
        try:
            await asyncio.to_thread(self._post, "/leave")
        except (OSError, ValueError):
            log.warning("could not tell the main machine that this worker stops; it notices within 30 seconds")

    def _announce(self) -> str:
        try:
            response_body = self._post("")
            answer = json.loads(response_body)
            if answer["reachable"]:
                return "connected to the main machine, ready for meetings"
            return f"the main machine cannot connect to {self._address}; check WORKER_IP and the firewall of this machine"
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                return "the main machine refused WHISPER_API_KEY; it must be the same on both machines"
            return f"the main machine answered {exc.code}"
        except (OSError, ValueError, KeyError) as exc:
            return f"cannot reach the main machine: {exc}"

    def _report(self, status: str) -> None:
        if status != self._status:
            log.warning("worker: %s", status)
        self._status = status

    def _post(self, path: str) -> bytes:
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "User-Agent": "meetmind-worker",
        }
        request = urllib.request.Request(self._url + path, data=self._body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.read()
