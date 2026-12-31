from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.registry import INPUT_TYPES

InvestigationMode = Literal["quick", "standard", "custom", "refresh"]


class CreateInvestigationRequest(BaseModel):
    input_type: str
    value: str
    mode: InvestigationMode = "standard"
    modules: list[str] = Field(default_factory=list)
    options: dict[str, Any] = Field(default_factory=dict)

    @field_validator("input_type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        if value not in INPUT_TYPES:
            raise ValueError(f"input_type must be one of: {', '.join(INPUT_TYPES)}")
        return value

    @field_validator("value")
    @classmethod
    def trim_value(cls, value: str) -> str:
        return value.strip()


class RefreshRequest(BaseModel):
    modules: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    modules: int
