"""FoodLoop and FlowerLoop listing schemas."""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    FlowerCondition,
    FlowerRecoveryMode,
    FoodCategory,
    FoodRecoveryMode,
    FoodServingState,
    QuantityUnit,
    normalize_contamination,
)


class FoodIn(BaseModel):
    weddingId: str = Field(min_length=1, max_length=80)
    foodName: str = Field(min_length=2, max_length=160)
    category: FoodCategory
    dietaryType: Optional[Literal["VEG", "NON_VEG"]] = None
    quantityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityAvailable: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityUnit: QuantityUnit = "KG"
    preparedAt: str = Field(min_length=4, max_length=50)
    storageCondition: Optional[str] = Field(default=None, max_length=400)
    storageDetails: Optional[str] = Field(default=None, max_length=600)
    handlingDetails: Optional[str] = Field(default="", max_length=600)
    servingState: FoodServingState = "UNTOUCHED_COVERED"
    allergens: list[str] = Field(default_factory=list)
    recoveryMode: FoodRecoveryMode
    askingPrice: Optional[float] = Field(default=None, ge=0)
    askingPriceMinor: Optional[int] = Field(default=None, ge=0)
    currency: str = "INR"
    pickupDeadline: str = Field(min_length=4, max_length=50)
    city: str = Field(min_length=1, max_length=80)
    area: Optional[str] = Field(default="", max_length=120)
    imageKeys: list[str] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_food(self) -> "FoodIn":
        qty = self.quantityAvailable if self.quantityAvailable is not None else self.quantityKg
        if qty is None or qty <= 0:
            raise ValueError("quantityAvailable (or quantityKg) must be greater than zero")
        self.quantityAvailable = float(qty)
        self.quantityKg = float(qty)
        storage = (self.storageDetails or self.storageCondition or "").strip()
        if not storage:
            raise ValueError("storageDetails (or storageCondition) is required")
        self.storageDetails = storage
        self.storageCondition = storage
        if self.recoveryMode in ("AFFORDABLE_SALE", "AFFORDABLE_RECOVERY"):
            price_minor = self.askingPriceMinor if self.askingPriceMinor is not None else (
                int(round(self.askingPrice * 100)) if self.askingPrice is not None else 0
            )
            if price_minor <= 0:
                raise ValueError("Asking price is required for affordable recovery/sale listings")
            self.askingPriceMinor = price_minor
            self.askingPrice = price_minor / 100.0
        else:
            self.askingPriceMinor = 0
            self.askingPrice = None
        if not self.dietaryType:
            self.dietaryType = "NON_VEG" if self.category == "NON_VEG" else "VEG"
        self.city = self.city.strip()
        self.foodName = self.foodName.strip()
        return self


class FoodPatch(BaseModel):
    foodName: Optional[str] = Field(default=None, min_length=2, max_length=160)
    category: Optional[FoodCategory] = None
    quantityAvailable: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    preparedAt: Optional[str] = Field(default=None, max_length=50)
    storageCondition: Optional[str] = Field(default=None, max_length=400)
    storageDetails: Optional[str] = Field(default=None, max_length=600)
    handlingDetails: Optional[str] = Field(default=None, max_length=600)
    servingState: Optional[FoodServingState] = None
    allergens: Optional[list[str]] = None
    recoveryMode: Optional[FoodRecoveryMode] = None
    askingPrice: Optional[float] = Field(default=None, ge=0)
    askingPriceMinor: Optional[int] = Field(default=None, ge=0)
    pickupDeadline: Optional[str] = Field(default=None, max_length=50)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    area: Optional[str] = Field(default=None, max_length=120)


class FoodReviewIn(BaseModel):
    decision: Optional[Literal["ELIGIBLE", "REJECTED", "NEEDS_INFORMATION"]] = None
    status: Optional[Literal["ELIGIBLE", "REJECTED", "NEEDS_INFORMATION"]] = None
    reason: Optional[str] = Field(default="", max_length=1000)
    checklistRef: Optional[str] = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def resolve_decision(self) -> "FoodReviewIn":
        dec = self.decision or self.status
        if not dec:
            raise ValueError("decision (or status) is required")
        self.decision = dec
        self.status = dec
        return self


class FlowerIn(BaseModel):
    weddingId: str = Field(min_length=1, max_length=80)
    flowerType: str = Field(min_length=2, max_length=120)
    quantityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityAvailable: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityUnit: QuantityUnit = "KG"
    condition: FlowerCondition
    contamination: Union[str, list[str]] = "NONE"
    hasPlastic: Optional[bool] = None
    hasWire: Optional[bool] = None
    hasFoam: Optional[bool] = None
    otherContamination: Optional[str] = Field(default=None, max_length=300)
    contaminationNotes: Optional[str] = Field(default="", max_length=600)
    recoveryMode: FlowerRecoveryMode
    askingPrice: Optional[float] = Field(default=None, ge=0)
    askingPriceMinor: Optional[int] = Field(default=None, ge=0)
    currency: str = "INR"
    pickupDeadline: str = Field(default="", max_length=50)
    city: str = Field(min_length=1, max_length=80)
    area: Optional[str] = Field(default="", max_length=120)
    imageKeys: list[str] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_flower(self) -> "FlowerIn":
        qty = self.quantityAvailable if self.quantityAvailable is not None else self.quantityKg
        if qty is None or qty <= 0:
            raise ValueError("quantityAvailable (or quantityKg) must be greater than zero")
        self.quantityAvailable = float(qty)
        self.quantityKg = float(qty)

        contam = normalize_contamination(self.contamination)
        flags: list[str] = []
        if self.hasPlastic:
            flags.append("PLASTIC")
        if self.hasWire:
            flags.append("WIRE")
        if self.hasFoam:
            flags.append("FOAM")
        if self.otherContamination and self.otherContamination.strip():
            flags.append("OTHER")
        if flags:
            contam = sorted({x for x in contam + flags if x != "NONE"})
        self.contamination = contam
        self.hasPlastic = "PLASTIC" in contam
        self.hasWire = "WIRE" in contam
        self.hasFoam = "FOAM" in contam

        if self.recoveryMode == "SELL":
            price_minor = self.askingPriceMinor if self.askingPriceMinor is not None else (
                int(round(self.askingPrice * 100)) if self.askingPrice is not None else 0
            )
            if price_minor <= 0:
                raise ValueError("Asking price is required when selling flowers")
            self.askingPriceMinor = price_minor
            self.askingPrice = price_minor / 100.0
        else:
            self.askingPriceMinor = 0
            self.askingPrice = None
        self.city = self.city.strip()
        self.flowerType = self.flowerType.strip()
        return self


class FlowerPatch(BaseModel):
    flowerType: Optional[str] = Field(default=None, min_length=2, max_length=120)
    quantityAvailable: Optional[float] = Field(default=None, gt=0, le=10000)
    quantityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    condition: Optional[FlowerCondition] = None
    contamination: Optional[Union[str, list[str]]] = None
    hasPlastic: Optional[bool] = None
    hasWire: Optional[bool] = None
    hasFoam: Optional[bool] = None
    otherContamination: Optional[str] = Field(default=None, max_length=300)
    contaminationNotes: Optional[str] = Field(default=None, max_length=600)
    recoveryMode: Optional[FlowerRecoveryMode] = None
    askingPrice: Optional[float] = Field(default=None, ge=0)
    askingPriceMinor: Optional[int] = Field(default=None, ge=0)
    pickupDeadline: Optional[str] = Field(default=None, max_length=50)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    area: Optional[str] = Field(default=None, max_length=120)
