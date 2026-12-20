"""Structured JSON logging with recursive secret/PII redaction."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = {
    "password",
    "pw",
    "passwordhash",
    "token",
    "accesstoken",
    "sessiontoken",
    "tokenhash",
    "csrftoken",
    "csrftokenhash",
    "authorization",
    "cookie",
    "set-cookie",
    "secret",
    "apikey",
    "x-csrf-token",
    "iphash",
}


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if str(k).lower().replace("_", "") in {s.replace("_", "").replace("-", "") for s in SENSITIVE_KEYS}:
                out[k] = "[REDACTED]"
            else:
                out[k] = redact(v)
        return out
    if isinstance(value, list):
        return [redact(x) for x in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_data", None)
        if extra:
            payload["data"] = redact(extra)
        req_id = getattr(record, "request_id", None)
        if req_id:
            payload["requestId"] = req_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> logging.Logger:
    root = logging.getLogger("reutsav")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.propagate = False
    return root
