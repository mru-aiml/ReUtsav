"""Validated, JSON-compatible listing and API schemas."""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ListingType(str, Enum):
    FOOD = "FOOD"
    FLOWER = "FLOWER"


class RecoveryMode(str, Enum):
    DONATE = "DONATE"
    SELL = "SELL"


class DraftBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantityKg: float | None = Field(default=None, gt=0)
    recoveryMode: RecoveryMode | None = None
    askingPrice: float | None = Field(default=None, ge=0)
    pickupDeadline: str | None = None
    city: str | None = None
    missingFields: list[str] = Field(default_factory=list)


class FoodListingDraft(DraftBase):
    foodName: str | None = None
    category: str | None = None
    preparedAt: str | None = None
    storageCondition: str | None = None
    storageDetails: str | None = None


class FlowerListingDraft(DraftBase):
    flowerType: str | None = None
    condition: str | None = None
    contamination: list[str] | None = None


class ParsedListingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listingType: ListingType
    fields: FoodListingDraft | FlowerListingDraft


class ParseListingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listingType: ListingType | None = None
    text: str = Field(min_length=1, max_length=5000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=4000)


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listingId: str = Field(min_length=1, max_length=128)
    listingType: ListingType


class AgentResponse(BaseModel):
    success: bool = True
    message: str | None = None
    draft: dict[str, Any] | None = None
    matches: list[dict[str, Any]] | None = None
    requiresUserConfirmation: bool = False
    error: dict[str, str] | None = None
