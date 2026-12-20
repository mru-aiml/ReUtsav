"""Recovery request schemas covering the full lifecycle."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ListingType, QuantityUnit, RequestStatus


class RequestIn(BaseModel):
    listingId: str = Field(min_length=1, max_length=80)
    listingType: ListingType
    requestedQuantityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    requestedQuantity: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityUnit: QuantityUnit = "KG"
    offeredPrice: Optional[float] = Field(default=None, ge=0)
    offeredPriceMinor: Optional[int] = Field(default=None, ge=0)
    currency: str = "INR"
    notes: Optional[str] = Field(default="", max_length=500)
    idempotencyKey: Optional[str] = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def coalesce_qty_and_price(self) -> "RequestIn":
        qty = self.requestedQuantity if self.requestedQuantity is not None else self.requestedQuantityKg
        if qty is None or qty <= 0:
            raise ValueError("requestedQuantity (or requestedQuantityKg) must be greater than zero")
        self.requestedQuantity = float(qty)
        self.requestedQuantityKg = float(qty)
        if self.offeredPriceMinor is None:
            self.offeredPriceMinor = int(round(self.offeredPrice * 100)) if self.offeredPrice is not None else 0
        self.offeredPrice = (self.offeredPriceMinor / 100.0) if self.offeredPriceMinor else None
        return self


class RequestPatch(BaseModel):
    status: RequestStatus
    pickupTime: Optional[str] = Field(default=None, max_length=50)
    pickupNotes: Optional[str] = Field(default=None, max_length=500)
    reason: Optional[str] = Field(default=None, max_length=500)


class SchedulePickupIn(BaseModel):
    pickupTime: str = Field(min_length=4, max_length=50)
    pickupNotes: Optional[str] = Field(default="", max_length=500)


class ConfirmPickupIn(BaseModel):
    notes: Optional[str] = Field(default="", max_length=500)
