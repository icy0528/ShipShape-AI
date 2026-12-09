"""Logging configuration with credential redaction.

The platform handles untrusted projects, so log lines are scrubbed for common
credential shapes before they are emitted. This is defence in depth: code
should still avoid logging secrets in the first place.
"""

from __future__ import annotations

import contextvars
import logging
import logging.config
import re

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)

_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?i)\b(authorization|api[-_]?key|access[-_]?token|refresh[-_]?token|"
    r"client[-_]?secret|password|passwd|secret)\b(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&]+)"
)
_BEARER_TOKEN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-+/=]{8,}")
_KNOWN_KEY_PREFIX = re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}")
_DATABASE_PASSWORD = re.compile(
    r"(?i)\b(postgresql(?:\+asyncpg)?://[^:/\s]+:)([^@\s]+)(@)"
)


def redact_text(text: str, *, max_length: int = 4000) -> str:
    """Remove credential-looking fragments from a log message."""

    if not text:
        return text
    redacted = _SENSITIVE_ASSIGNMENT.sub(r"\1\2[REDACTED]", text)
    redacted = _BEARER_TOKEN.sub("Bearer [REDACTED]", redacted)
    redacted = _KNOWN_KEY_PREFIX.sub("[REDACTED]", redacted)
    redacted = _DATABASE_PASSWORD.sub(r"\1[REDACTED]\3", redacted)
    if len(redacted) > max_length:
        redacted = f"{redacted[:max_length]}...[truncated]"
    return redacted


class RequestIdFilter(logging.Filter):
    """Inject the current request id into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class RedactingFormatter(logging.Formatter):
    """Formatter that redacts credentials after the record is rendered."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging once, keeping uvicorn loggers usable."""

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": RequestIdFilter}},
            "formatters": {
                "console": {
                    "()": RedactingFormatter,
                    "fmt": "%(asctime)s %(levelname)-8s %(name)s "
                    "[%(request_id)s] %(message)s",
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "console",
                    "filters": ["request_id"],
                    "stream": "ext://sys.stdout",
                }
            },
            "root": {"level": level, "handlers": ["console"]},
            "loggers": {
                "uvicorn": {"handlers": ["console"], "level": level, "propagate": False},
                "uvicorn.error": {
                    "handlers": ["console"],
                    "level": level,
                    "propagate": False,
                },
                "uvicorn.access": {"handlers": ["console"], "level": "WARNING"},
            },
        }
    )
