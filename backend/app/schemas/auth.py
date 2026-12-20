"""Authentication, profile, and organization schemas."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import AccountStatus, OrganizationType, SelfRegisterRole, VerificationStatus


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=r"^\S+@\S+\.\S+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)
    role: Optional[SelfRegisterRole] = None
    roles: Optional[list[SelfRegisterRole]] = None
    city: str = Field(min_length=1, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=25)
    organizationName: Optional[str] = Field(default=None, max_length=140)
    address: Optional[str] = Field(default=None, max_length=240)
    serviceAreas: Optional[list[str]] = None
    supportedCategories: Optional[list[str]] = None
    acceptedContamination: Optional[list[str]] = None
    maxCapacityKg: Optional[float] = Field(default=None, gt=0, le=10000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name", "city")
    @classmethod
    def strip_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("must not be empty")
        return s

    @model_validator(mode="after")
    def resolve_role(self) -> "RegisterIn":
        if not self.role and not self.roles:
            raise ValueError("role (or roles) is required")
        if not self.role and self.roles:
            self.role = self.roles[0]
        return self


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ProfileUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=25)


class AccountStatusPatch(BaseModel):
    accountStatus: AccountStatus
    reason: Optional[str] = Field(default=None, max_length=500)


class VerifyUserPatch(BaseModel):
    verificationStatus: Optional[VerificationStatus] = None
    reason: Optional[str] = Field(default=None, max_length=500)


class OrganizationIn(BaseModel):
    organizationName: str = Field(min_length=2, max_length=140)
    organizationType: OrganizationType
    city: str = Field(min_length=1, max_length=80)
    address: str = Field(default="", max_length=240)
    serviceAreas: list[str] = Field(default_factory=list)
    contactEmail: Optional[str] = Field(default=None, max_length=254)
    contactPhone: Optional[str] = Field(default=None, max_length=25)
    supportedCategories: list[str] = Field(default_factory=list)
    acceptedConditions: list[str] = Field(default_factory=lambda: ["GOOD", "FAIR", "MIXED"])
    acceptedContamination: list[str] = Field(default_factory=lambda: ["NONE"])
    minCapacityKg: float = Field(default=1.0, gt=0)
    maxCapacityKg: float = Field(default=100.0, gt=0, le=10000)
    supportsDonation: bool = True
    supportsCommercial: bool = True
    distanceKm: Optional[float] = Field(default=None, ge=0, le=500)
    pickupHours: Optional[str] = Field(default=None, max_length=120)
    operationalNotes: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_capacity(self) -> "OrganizationIn":
        if self.minCapacityKg > self.maxCapacityKg:
            raise ValueError("minCapacityKg cannot exceed maxCapacityKg")
        return self


class OrganizationPatch(BaseModel):
    organizationName: Optional[str] = Field(default=None, min_length=2, max_length=140)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    address: Optional[str] = Field(default=None, max_length=240)
    serviceAreas: Optional[list[str]] = None
    contactEmail: Optional[str] = Field(default=None, max_length=254)
    contactPhone: Optional[str] = Field(default=None, max_length=25)
    supportedCategories: Optional[list[str]] = None
    acceptedConditions: Optional[list[str]] = None
    acceptedContamination: Optional[list[str]] = None
    minCapacityKg: Optional[float] = Field(default=None, gt=0)
    maxCapacityKg: Optional[float] = Field(default=None, gt=0, le=10000)
    supportsDonation: Optional[bool] = None
    supportsCommercial: Optional[bool] = None
    distanceKm: Optional[float] = Field(default=None, ge=0, le=500)
    pickupHours: Optional[str] = Field(default=None, max_length=120)
    operationalNotes: Optional[str] = Field(default=None, max_length=500)


class OrganizationVerifyPatch(BaseModel):
    verificationStatus: Literal["PENDING", "VERIFIED", "REJECTED"]
    verificationNotes: Optional[str] = Field(default=None, max_length=500)
