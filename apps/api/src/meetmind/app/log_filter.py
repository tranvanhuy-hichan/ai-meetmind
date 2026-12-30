from __future__ import annotations

import logging
import re

_TOKEN = re.compile(r"(token=)[^&\s\"]+")


class HideTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not isinstance(record.args, tuple):
            return True

        hidden_args = []
        for arg in record.args:
            if isinstance(arg, str):
                arg = _TOKEN.sub(r"\1***", arg)
            hidden_args.append(arg)
        record.args = tuple(hidden_args)
        return True


def hide_tokens_in_logs() -> None:
    for name in ("uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).addFilter(HideTokens())
