"""Structured (JSON) logs with the request and correlation IDs on every line.

Privacy rule: never log request or response bodies, names, answers, drawings or tokens.
Log identifiers (UUIDs), methods, routes, status codes and timings only.
"""
import json
import logging
import sys
from datetime import datetime, timezone

from .request_context import current_correlation_id, current_request_id


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": current_request_id() or None,
            "correlation_id": current_correlation_id() or None,
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            data.update(extra)
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # uvicorn's access log would duplicate ours (and includes query strings)
    logging.getLogger("uvicorn.access").disabled = True
