"""Global logging filter (section 18).

Credentials must never appear in logs. Application code already avoids logging
them, but a third-party library or an unexpected traceback could still emit one.
This filter is the last line of defence: it rewrites every formatted log record
through the same redaction used for error messages.
"""

from __future__ import annotations

import logging

from .errors import redact

_FILTER_NAME = "credential-redaction"


class RedactionFilter(logging.Filter):
    def __init__(self) -> None:
        super().__init__(name=_FILTER_NAME)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - never let logging break a request
            return True

        cleaned = redact(message)
        if cleaned != message:
            record.msg = cleaned
            record.args = ()
        return True


def install_redaction_filter() -> None:
    """Attach the filter to the root logger and to uvicorn's loggers."""
    filt = RedactionFilter()
    targets = [
        logging.getLogger(),
        logging.getLogger("uvicorn"),
        logging.getLogger("uvicorn.error"),
        logging.getLogger("uvicorn.access"),
        logging.getLogger("httpx"),
        logging.getLogger("httpcore"),
    ]
    for logger in targets:
        if not any(getattr(f, "name", "") == _FILTER_NAME for f in logger.filters):
            logger.addFilter(filt)
        for handler in logger.handlers:
            if not any(getattr(f, "name", "") == _FILTER_NAME for f in handler.filters):
                handler.addFilter(filt)
