"""Shared repository exceptions and DynamoDB-safe serialization helpers."""
from __future__ import annotations

from decimal import Decimal
from typing import Any


class DuplicateRecordError(Exception):
    """Raised on uniqueness violation (e.g. email already exists, duplicate active request)."""


class VersionConflictError(Exception):
    """Raised when optimistic concurrency version check fails."""


class PreconditionFailedError(Exception):
    """Raised when a conditional write precondition (e.g. available quantity) fails."""


def to_dynamodb(obj: Any) -> Any:
    """Convert Python floats to Decimal recursively for boto3 DynamoDB writes."""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: to_dynamodb(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [to_dynamodb(x) for x in obj]
    return obj


def from_dynamodb(obj: Any) -> Any:
    """Convert Decimal values returned by boto3 back to int/float for JSON serialization."""
    if isinstance(obj, Decimal):
        if obj % 1 == 0:
            return int(obj)
        return float(obj)
    if isinstance(obj, dict):
        return {k: from_dynamodb(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [from_dynamodb(x) for x in obj]
    return obj


def build_update_expression(fields: dict[str, Any], expected_version: int | None = None) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Build safe parameterized DynamoDB UpdateExpression with optional optimistic locking."""
    names: dict[str, str] = {}
    values: dict[str, Any] = {}
    sets: list[str] = []
    removes: list[str] = []

    idx = 0
    for k, v in fields.items():
        if k == "version":
            continue
        idx += 1
        nk = f"#f{idx}"
        names[nk] = k
        if v is None:
            removes.append(nk)
        else:
            vk = f":v{idx}"
            values[vk] = to_dynamodb(v)
            sets.append(f"{nk} = {vk}")

    if expected_version is not None:
        names["#ver"] = "version"
        values[":next_ver"] = expected_version + 1
        values[":cur_ver"] = expected_version
        sets.append("#ver = :next_ver")

    parts = []
    if sets:
        parts.append("SET " + ", ".join(sets))
    if removes:
        parts.append("REMOVE " + ", ".join(removes))
    return " ".join(parts), names, values


def paginate_in_memory_slice(
    items: list[dict[str, Any]],
    limit: int,
    start_key: dict[str, Any] | None,
    sort_key_field: str,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Deterministic keyset pagination helper for the local_json dev/test backend."""
    start_after = start_key.get("after") if start_key else None
    if start_after is not None:
        idx = next((i for i, x in enumerate(items) if x.get(sort_key_field) == start_after), None)
        if idx is not None:
            items = items[idx + 1 :]
    page = items[:limit]
    has_more = len(items) > limit
    next_key = {"after": page[-1][sort_key_field]} if has_more and page else None
    return page, next_key
