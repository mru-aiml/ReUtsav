"""Verified impact aggregation service (counts COMPLETED requests ONLY)."""
from __future__ import annotations

from typing import Any

from app.core.errors import NotFoundError
from app.core.permissions import has_role, require_owner_or_admin
from app.database.connection import DatabaseContainer


class ImpactService:
    def __init__(self, db: DatabaseContainer) -> None:
        self.db = db

    def _aggregate(self, completed_reqs: list[dict[str, Any]]) -> dict[str, Any]:
        verified_done = [r for r in completed_reqs if r.get("status") == "COMPLETED"]
        food_reqs = [r for r in verified_done if r.get("listingType") == "FOOD"]
        flower_reqs = [r for r in verified_done if r.get("listingType") == "FLOWER"]
        donations = [r for r in verified_done if int(r.get("offeredPriceMinor") or 0) == 0]
        sales = [r for r in verified_done if int(r.get("offeredPriceMinor") or 0) > 0]
        money_minor = sum(int(r.get("offeredPriceMinor") or 0) for r in sales)

        ngos, _ = self.db.organizations.list_by_type("NGO", verification_status="VERIFIED", limit=200)
        recs, _ = self.db.organizations.list_by_type("RECYCLER", verification_status="VERIFIED", limit=200)

        return {
            "success": True,
            "foodKg": round(sum(float(r.get("requestedQuantity") or 0) for r in food_reqs), 3),
            "flowerKg": round(sum(float(r.get("requestedQuantity") or 0) for r in flower_reqs), 3),
            "completedCount": len(verified_done),
            "foodCollections": len(food_reqs),
            "flowerCollections": len(flower_reqs),
            "donations": len(donations),
            "sales": len(sales),
            "moneyRecoveredMinor": money_minor,
            "moneyRecovered": round(money_minor / 100.0, 2),
            "currency": "INR",
            "partners": len(ngos) + len(recs),
            "verifiedNote": "Counts only recovery requests confirmed completed by both parties or admin dispute resolution.",
        }

    def platform(self) -> dict[str, Any]:
        return self._aggregate(self.db.requests.query_completed_all())

    def organizer(self, actor: dict[str, Any], organizer_id: str) -> dict[str, Any]:
        require_owner_or_admin(actor, organizer_id, "organizer impact")
        return self._aggregate(self.db.requests.query_completed_all(organizer_id=organizer_id))

    def me(self, actor: dict[str, Any]) -> dict[str, Any]:
        if has_role(actor, "ADMIN"):
            return self.platform()
        if has_role(actor, "ORGANIZER"):
            return self._aggregate(self.db.requests.query_completed_all(organizer_id=actor["userId"]))
        done, _ = self.db.requests.query_by_recipient(actor["userId"], status="COMPLETED", limit=500)
        return self._aggregate(done)

    def wedding(self, actor: dict[str, Any], wedding_id: str) -> dict[str, Any]:
        w = self.db.weddings.get_by_id(wedding_id)
        if not w:
            raise NotFoundError("Wedding")
        require_owner_or_admin(actor, w["organizerId"], "wedding impact")
        return self._aggregate(self.db.requests.query_completed_all(organizer_id=w["organizerId"], wedding_id=wedding_id))
