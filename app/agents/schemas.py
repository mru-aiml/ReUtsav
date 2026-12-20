"""Validated, JSON-compatible listing and API schemas."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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


class ExtractionFieldsBase(BaseModel):
    """Shape shared by AI extraction drafts.

    quantityKg is intentionally unconstrained here so the service can normalise
    invalid model output to null + missingFields instead of inventing a value.
    """
    model_config = ConfigDict(extra="forbid")
    quantityKg: float | None = None
    recoveryMode: RecoveryMode | None = None
    askingPrice: float | None = Field(default=None, ge=0)
    pickupDeadline: str | None = None
    city: str | None = None
    missingFields: list[str] = Field(default_factory=list)


class AIFoodFields(ExtractionFieldsBase):
    foodName: str | None = None
    category: str | None = None
    preparedAt: str | None = None
    storageCondition: str | None = None
    storageDetails: str | None = None


class AIFlowerFields(ExtractionFieldsBase):
    flowerType: str | None = None
    condition: str | None = None
    contamination: list[str] | None = None


class ListingExtractionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listingType: ListingType
    fields: AIFoodFields | AIFlowerFields

    @model_validator(mode="after")
    def check_shape(self) -> "ListingExtractionDraft":
        if self.listingType is ListingType.FOOD and not isinstance(self.fields, AIFoodFields):
            raise ValueError("FOOD draft must use food fields")
        if self.listingType is ListingType.FLOWER and not isinstance(self.fields, AIFlowerFields):
            raise ValueError("FLOWER draft must use flower fields")
        return self


class ListingExtractionResult(BaseModel):
    """Structured output contract for POST /api/v1/agent/parse-listing."""
    model_config = ConfigDict(extra="forbid")
    drafts: list[ListingExtractionDraft] = Field(min_length=1, max_length=2)
    requiresUserConfirmation: Literal[True] = True
    humanReviewRequired: Literal[True] = True
    published: Literal[False] = False
    securityNote: str | None = None
