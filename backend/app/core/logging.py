"""Structured JSON logging configuration.

Usage:
    from app.core.logging import get_logger
    logger = get_logger(__name__)
    logger.info("Event occurred", extra={"key": "value"})

Rules:
- Never use print() anywhere in the codebase.
- Never log passwords, tokens, or secrets.
- Always pass contextual data via `extra={}`, not string interpolation.
"""
from __future__ import annotations

import logging
import sys
from typing import Any

from app.core.config import settings


class JSONFormatter(logging.Formatter):
    """Formats log records as structured JSON lines for production ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        import json
        import traceback
        from datetime import UTC, datetime

        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include any extra fields passed via extra={}
        for key, value in record.__dict__.items():
            if key not in (
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "funcName", "lineno", "created",
                "msecs", "relativeCreated", "thread", "threadName", "processName",
                "process", "exc_info", "exc_text", "stack_info", "message",
                "taskName",
            ):
                log_entry[key] = value

        # Exception info
        if record.exc_info:
            log_entry["exception"] = "".join(traceback.format_exception(*record.exc_info))

        return json.dumps(log_entry, default=str)


def configure_logging() -> None:
    """Configure the root logger. Called once at application startup."""
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)

    if settings.environment == "production":
        handler.setFormatter(JSONFormatter())
        root_logger.setLevel(logging.INFO)
    else:
        # Human-readable format for development
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        handler.setFormatter(logging.Formatter(fmt))
        root_logger.setLevel(logging.DEBUG if settings.debug else logging.INFO)

    root_logger.addHandler(handler)

    # Suppress noisy third-party loggers
    for noisy in ("uvicorn.access", "sqlalchemy.engine", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Call at module level: logger = get_logger(__name__)."""
    return logging.getLogger(name)
