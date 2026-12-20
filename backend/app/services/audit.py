"""Audit event service with automatic secret/PII redaction."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.logging import redact
from app.database.connection import DatabaseContainer


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditService:
    def __init__(self, db: DatabaseContainer) -> None:
        self.db = db

    def record(
        self,
        *,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        metadata: Optional[dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
    ) -> dict[str, Any]:
        ts = _now()
        event_id = f"aud_{uuid4().hex[:10]}"
        safe_meta = redact(metadata or {})
        item = {
            "eventId": event_id,
            "auditId": event_id,
            "entityId": resource_id,
            "sortKey": f"{ts}#{event_id}",
            "actorId": actor_id,
            "action": action,
            "resourceType": resource_type,
            "resourceId": resource_id,
            "requestCorrelationId": correlation_id or "",
            "timestamp": ts,
            "createdAt": ts,
            "metadata": safe_meta,
        }
        return self.db.audit.append(item)

    def list_for_entity(self, entity_id: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None):
        return self.db.audit.list_by_entity(entity_id, limit=limit, start_key=start_key)

    def list_by_type(self, resource_type: str, limit: int = 50, start_key: Optional[dict[str, Any]] = None):
        return self.db.audit.list_by_resource_type(resource_type, limit=limit, start_key=start_key)
