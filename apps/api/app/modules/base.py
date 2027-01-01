from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext

ALLOWED_STATUSES = {
    "completed",
    "no_results",
    "skipped",
    "rate_limited",
    "timeout",
    "unavailable",
    "failed",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ModuleInput(BaseModel):
    investigation_id: str
    input_type: str
    value: str
    options: dict[str, Any] = Field(default_factory=dict)


class Evidence(BaseModel):
    value: str
    evidence_type: str
    source: str
    source_url: str | None = None
    observed_at: datetime = Field(default_factory=utc_now)
    confidence: float = Field(ge=0.0, le=1.0)
    verification_status: str = "unverified"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModuleResult(BaseModel):
    module: str
    status: str
    evidence: list[Evidence] = Field(default_factory=list)
    summary: str | None = None
    duration_ms: int = 0
    error_code: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IntelligenceModule(Protocol):
    name: str
    supported_input_types: set[str]
    description: str
    category: str
    cost: str

    async def run(self, request: ModuleInput, context: "ExecutionContext") -> ModuleResult:
        ...
