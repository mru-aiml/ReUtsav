"""Wedding schemas supporting both api.md and current frontend payloads."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import WeddingStatus


class WeddingIn(BaseModel):
    eventName: Optional[str] = Field(default=None, min_length=2, max_length=160)
    weddingName: Optional[str] = Field(default=None, min_length=2, max_length=160)
    eventDate: str = Field(min_length=4, max_length=40)
    venueName: Optional[str] = Field(default=None, min_length=2, max_length=200)
    venue: Optional[str] = Field(default=None, min_length=2, max_length=200)
    city: str = Field(min_length=1, max_length=80)
    area: Optional[str] = Field(default="", max_length=120)
    guestCount: int = Field(gt=0, le=50000)

    @model_validator(mode="after")
    def coalesce_aliases(self) -> "WeddingIn":
        name = (self.eventName or self.weddingName or "").strip()
        venue = (self.venueName or self.venue or "").strip()
        if not name:
            raise ValueError("eventName (or weddingName) is required")
        if not venue:
            raise ValueError("venueName (or venue) is required")
        self.eventName = name
        self.weddingName = name
        self.venueName = venue
        self.venue = venue
        self.city = self.city.strip()
        return self


class WeddingPatch(BaseModel):
    eventName: Optional[str] = Field(default=None, min_length=2, max_length=160)
    weddingName: Optional[str] = Field(default=None, min_length=2, max_length=160)
    eventDate: Optional[str] = Field(default=None, min_length=4, max_length=40)
    venueName: Optional[str] = Field(default=None, min_length=2, max_length=200)
    venue: Optional[str] = Field(default=None, min_length=2, max_length=200)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    area: Optional[str] = Field(default=None, max_length=120)
    guestCount: Optional[int] = Field(default=None, gt=0, le=50000)
    status: Optional[WeddingStatus] = None
