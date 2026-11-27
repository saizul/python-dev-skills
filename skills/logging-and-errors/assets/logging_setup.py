"""Standard-library structured logging: JSON lines in production, readable text locally.

Copy into your application (not into a library) and call configure_logging() once at
startup, before other modules log anything:

    from myapp.logging_setup import configure_logging
    configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"), json_output=not sys.stderr.isatty())

Libraries only do `logger = logging.getLogger(__name__)` and never configure handlers.
Add context per call with `extra=`: logger.info("order paid", extra={"order_id": 42}).
"""

from __future__ import annotations

import json
import logging
import logging.config
import sys
from datetime import datetime, timezone

# Attributes every LogRecord has; anything else came from `extra=` and is emitted as a field.
_STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}
_REDACT_KEYS = {"password", "passwd", "secret", "token", "api_key", "apikey", "authorization", "cookie", "session"}


def _redact(key: str, value: object) -> object:
    return "[REDACTED]" if key.lower() in _REDACT_KEYS else value


class JsonFormatter(logging.Formatter):
    """One JSON object per line with timestamp, level, logger, message, extra fields and exception."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                payload[key] = _redact(key, value)
        if record.exc_info:
            payload["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str | int = "INFO", json_output: bool = True, quiet_loggers: tuple[str, ...] = ()) -> None:
    """Configure the root logger. Call once, from the application's entry point."""
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,  # keep loggers created at import time working
            "formatters": {
                "json": {"()": JsonFormatter},
                "text": {"format": "%(asctime)s %(levelname)-8s %(name)s: %(message)s"},
            },
            "handlers": {
                "stderr": {
                    "class": "logging.StreamHandler",
                    "stream": sys.stderr,
                    "formatter": "json" if json_output else "text",
                }
            },
            "root": {"level": level, "handlers": ["stderr"]},
            "loggers": {name: {"level": "WARNING"} for name in quiet_loggers},
        }
    )
    logging.captureWarnings(True)
