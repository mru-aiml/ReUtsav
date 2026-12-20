"""Persistent in-app notification service kept strictly separate from core DB transactions."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional, Protocol
from uuid import uuid4

from app.database.connection import DatabaseContainer

logger = logging.getLogger("reutsav.notifications")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExternalNotificationAdapter(Protocol):
    """Extension point for future SES/SNS/WhatsApp delivery without coupling to core logic."""

    def deliver(self, notification: dict[str, Any]) -> None: ...


class NotificationService:
    def __init__(self, db: DatabaseContainer, external_adapter: Optional[ExternalNotificationAdapter] = None) -> None:
        self.db = db
        self.external_adapter = external_adapter

    def emit(
        self,
        *,
        recipient_user_id: str,
        notif_type: str,
        title: str,
        message: str,
        resource_type: str,
        resource_id: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Optional[dict[str, Any]]:
        """Persist a notification (best-effort so core committed transactions are never rolled back)."""
        if not recipient_user_id:
            return None
        ts = _now()
        notif_id = f"ntf_{uuid4().hex[:10]}"
        item = {
            "notificationId": notif_id,
            "recipientUserId": recipient_user_id,
            "sortKey": f"{ts}#{notif_id}",
            "type": notif_type,
            "title": title,
            "message": message,
            "resourceType": resource_type,
            "resourceId": resource_id,
            "metadata": metadata or {},
            "createdAt": ts,
            "readAt": None,
        }
        try:
            saved = self.db.notifications.append(item)
            if self.external_adapter:
                try:
                    self.external_adapter.deliver(saved)
                except Exception as exc:
                    logger.warning("External notification delivery failed: %s", type(exc).__name__)
            return saved
        except Exception as exc:
            logger.warning("Notification persistence failed: %s", type(exc).__name__)
            return None

    def list_for_user(self, user_id: str, limit: int = 30, start_key: Optional[dict[str, Any]] = None):
        return self.db.notifications.list_for_user(user_id, limit=limit, start_key=start_key)

    def mark_read(self, user_id: str, sort_key: str) -> dict[str, Any]:
        return self.db.notifications.mark_read(user_id, sort_key, _now())
