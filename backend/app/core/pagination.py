"""HMAC-signed opaque pagination cursors to prevent client tampering."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any, Optional

from app.core.errors import ApiError


def encode_cursor(key: dict[str, Any] | None, secret: str) -> Optional[str]:
    if not key:
        return None
    raw = json.dumps(key, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(sig + raw).decode("ascii").rstrip("=")


def decode_cursor(token: Optional[str], secret: str) -> Optional[dict[str, Any]]:
    if not token:
        return None
    try:
        padded = token + "=" * (-len(token) % 4)
        blob = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(blob) < 17:
            raise ValueError("short token")
        sig, raw = blob[:16], blob[16:]
        expected = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(sig, expected):
            raise ValueError("bad signature")
        decoded = json.loads(raw.decode("utf-8"))
        if not isinstance(decoded, dict):
            raise ValueError("not object")
        return decoded
    except Exception as exc:
        raise ApiError("INVALID_CURSOR", "Invalid pagination token", 400) from exc
