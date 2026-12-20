"""Wedding CRUD service with ownership enforcement."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from app.core.errors import ConflictError, NotFoundError
from app.core.permissions import require_owner_or_admin, require_roles
from app.database.connection import DatabaseContainer
from app.database.repositories.base import VersionConflictError
from app.schemas.wedding import WeddingIn, WeddingPatch
from app.services.audit import AuditService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WeddingService:
    def __init__(self, db: DatabaseContainer, audit: AuditService) -> None:
        self.db = db
        self.audit = audit

    def create(self, actor: dict[str, Any], payload: WeddingIn, correlation_id: str = "") -> dict[str, Any]:
        require_roles(actor, "ORGANIZER")
        ts = _now()
        wedding_id = f"wed_{uuid4().hex[:10]}"
        item = {
            "weddingId": wedding_id,
            "organizerId": actor["userId"],
            "eventName": payload.eventName,
            "weddingName": payload.weddingName,
            "eventDate": payload.eventDate,
            "venueName": payload.venueName,
            "venue": payload.venue,
            "city": payload.city,
            "area": (payload.area or "").strip(),
            "guestCount": int(payload.guestCount),
            "status": "PLANNED",
            "createdAt": ts,
            "updatedAt": ts,
            "version": 1,
        }
        self.db.weddings.put_new(item)
        self.audit.record(
            actor_id=actor["userId"],
            action="WEDDING_CREATED",
            resource_type="WEDDING",
            resource_id=wedding_id,
            metadata={"city": item["city"], "eventDate": item["eventDate"]},
            correlation_id=correlation_id,
        )
        return item

    def list_mine(self, actor: dict[str, Any], limit: int = 20, start_key: Optional[dict[str, Any]] = None):
        require_roles(actor, "ORGANIZER", "ADMIN")
        return self.db.weddings.list_by_organizer(actor["userId"], limit=limit, start_key=start_key)

    def get(self, actor: dict[str, Any], wedding_id: str) -> dict[str, Any]:
        w = self.db.weddings.get_by_id(wedding_id)
        if not w:
            raise NotFoundError("Wedding")
        require_owner_or_admin(actor, w["organizerId"], "wedding")
        return w

    def update(self, actor: dict[str, Any], wedding_id: str, payload: WeddingPatch, correlation_id: str = "") -> dict[str, Any]:
        w = self.get(actor, wedding_id)
        raw = payload.model_dump(exclude_none=True)
        if not raw:
            return w
        fields: dict[str, Any] = dict(raw)
        if "eventName" in fields or "weddingName" in fields:
            name = (fields.get("eventName") or fields.get("weddingName") or "").strip()
            fields["eventName"] = name
            fields["weddingName"] = name
        if "venueName" in fields or "venue" in fields:
            venue = (fields.get("venueName") or fields.get("venue") or "").strip()
            fields["venueName"] = venue
            fields["venue"] = venue
        fields["updatedAt"] = _now()
        try:
            updated = self.db.weddings.update(wedding_id, fields, expected_version=int(w.get("version", 1)))
        except VersionConflictError as exc:
            raise ConflictError("VERSION_CONFLICT", "Wedding was modified concurrently") from exc
        self.audit.record(
            actor_id=actor["userId"],
            action="WEDDING_UPDATED",
            resource_type="WEDDING",
            resource_id=wedding_id,
            metadata={"fields": list(raw.keys())},
            correlation_id=correlation_id,
        )
        return updated

    def archive(self, actor: dict[str, Any], wedding_id: str, correlation_id: str = "") -> dict[str, Any]:
        return self.update(actor, wedding_id, WeddingPatch(status="ARCHIVED"), correlation_id=correlation_id)
