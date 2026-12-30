from __future__ import annotations

from typing import Any, Protocol

from meetmind.common.models import EmailMessage


class LLM(Protocol):
    async def complete_json(self, prompt_id: str, variables: dict[str, Any], schema: dict) -> dict: ...

    async def complete_text(self, prompt_id: str, variables: dict[str, Any]) -> str: ...


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


class ObjectStore(Protocol):
    async def ensure_ready(self) -> None: ...

    async def put(self, key: str, data: bytes) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...


class Subscription(Protocol):
    async def get(self) -> dict: ...

    def close(self) -> None: ...


class EventBus(Protocol):
    async def publish(self, topic: str, payload: dict) -> None: ...

    def subscribe(self, topic: str) -> Subscription: ...
