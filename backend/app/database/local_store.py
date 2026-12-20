"""Atomic file-backed persistent store for LOCAL DEVELOPMENT and TESTING ONLY.

Never permitted when APP_ENV=production (enforced by Settings and connection factory).
Provides optimistic concurrency, unique key locks, TTL expiration, and atomic transactions.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from app.core.errors import DatabaseUnavailableError

T = TypeVar("T")

EMPTY_TABLES = (
    "users",
    "organizations",
    "weddings",
    "food",
    "flowers",
    "requests",
    "sessions",
    "rate_limits",
    "audit",
    "notifications",
    "unique_keys",
)


class ConditionalCheckFailed(Exception):
    """Raised when an optimistic lock or uniqueness condition fails."""


class LocalJsonStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._ensure_initialized()

    def _ensure_initialized(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if not self.path.exists():
                self._write_raw({t: {} for t in EMPTY_TABLES})

    def _read_raw(self) -> dict[str, dict[str, Any]]:
        try:
            with self.path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Store root must be a JSON object")
            for t in EMPTY_TABLES:
                data.setdefault(t, {})
            return data
        except FileNotFoundError:
            data = {t: {} for t in EMPTY_TABLES}
            self._write_raw(data)
            return data
        except Exception as exc:
            raise DatabaseUnavailableError(f"Local persistent store read failed: {type(exc).__name__}") from exc

    def _write_raw(self, data: dict[str, dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".reutsav_tmp_", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"), sort_keys=True, default=str)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
        except Exception as exc:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise DatabaseUnavailableError(f"Local persistent store write failed: {type(exc).__name__}") from exc

    def _prune_expired(self, data: dict[str, dict[str, Any]]) -> bool:
        now_ts = int(time.time())
        changed = False
        for table in ("sessions", "rate_limits", "unique_keys"):
            bucket = data.get(table, {})
            expired = [k for k, v in bucket.items() if isinstance(v, dict) and v.get("ttl") and int(v["ttl"]) <= now_ts]
            for k in expired:
                bucket.pop(k, None)
                changed = True
        return changed

    def read(self, fn: Callable[[dict[str, dict[str, Any]]], T]) -> T:
        with self._lock:
            data = self._read_raw()
            if self._prune_expired(data):
                self._write_raw(data)
            return copy.deepcopy(fn(data))

    def transact(self, fn: Callable[[dict[str, dict[str, Any]]], T]) -> T:
        """Execute fn against a mutable snapshot; commit atomically only if fn succeeds."""
        with self._lock:
            data = self._read_raw()
            self._prune_expired(data)
            snapshot = copy.deepcopy(data)
            result = fn(snapshot)
            self._write_raw(snapshot)
            return copy.deepcopy(result)

    def ping(self) -> dict[str, Any]:
        with self._lock:
            data = self._read_raw()
            return {
                "backend": "local_json",
                "status": "ready",
                "path": str(self.path),
                "tables": len(EMPTY_TABLES),
                "recordCounts": {t: len(data.get(t, {})) for t in EMPTY_TABLES},
            }
