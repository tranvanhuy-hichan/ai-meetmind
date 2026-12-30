from __future__ import annotations

import logging

from meetmind.common.models import EmailMessage

log = logging.getLogger("meetmind.mail")


class ConsoleEmailSender:
    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.outbox.append(message)
        log.info("EMAIL to %s | %s\n%s", message.to, message.subject, message.body)
