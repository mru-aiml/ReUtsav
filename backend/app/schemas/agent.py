"""Request schema for the AI listing assistant."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentParseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=5000)
    listingType: Optional[Literal["FOOD", "FLOWER"]] = None
