from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

IdentifierType = Literal["handle", "real_name", "organization", "domain", "unknown"]
ExistenceState = Literal[
    "confirmed",
    "not_found",
    "indeterminate",
    "restricted",
    "rate_limited",
    "unavailable",
    "timeout",
    "invalid_result",
]
UniquenessBand = Literal["low", "moderate", "distinctive", "high"]
AttributionBand = Literal["weak", "possible", "supported", "strong", "very_strong"]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IdentityAnchor(BaseModel):
    anchor_id: str
    anchor_type: str
    value: str
    normalized_value: str
    source: Literal["user", "verified_public_profile"] = "user"
    source_url: str | None = None
    strength: float = Field(ge=0.0, le=1.0)


class IdentitySeed(BaseModel):
    seed_id: str
    original_value: str
    normalized_value: str
    comparison_value: str
    identifier_type: IdentifierType
    user_supplied: bool = True


class HandleUniqueness(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    band: UniquenessBand
    length_signal: float = Field(ge=0.0, le=1.0)
    character_pattern_signal: float = Field(ge=0.0, le=1.0)
    rarity_signal: float | None = Field(default=None, ge=0.0, le=1.0)
    collision_signal: float = Field(ge=0.0, le=1.0)
    collision_count: int = 0
    model_version: str = "identity-uniqueness-v1"


class EvidenceObservation(BaseModel):
    evidence_id: str
    candidate_id: str
    evidence_type: str
    observed_value: str | None = None
    source_name: str
    source_url: str
    source_family: str
    collected_at: datetime = Field(default_factory=_utc_now)
    source_published_at: datetime | None = None
    verification_status: str = "observed"
    source_reliability: float = Field(default=0.7, ge=0.0, le=1.0)
    extraction_method: str = "identity_discovery"
    parser_version: str = "1"
    excerpt: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ScoringFactor(BaseModel):
    signal: str
    weight: float
    multiplier: float = 1.0
    contribution: float
    evidence_ids: list[str] = Field(default_factory=list)
    source_family: str | None = None
    note: str | None = None


class IdentityCandidate(BaseModel):
    candidate_id: str
    seed_id: str
    candidate_value: str
    identifier_type: IdentifierType
    platform: str | None = None
    profile_url: str | None = None
    generated_by: str
    transformation_rule: str | None = None
    parent_candidate_id: str | None = None
    pivot_depth: int = Field(default=0, ge=0, le=2)
    uniqueness: HandleUniqueness | None = None
    existence_state: ExistenceState = "indeterminate"
    existence_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    attribution_score: float = Field(default=0.0, ge=0.0, le=1.0)
    attribution_band: AttributionBand = "weak"
    scoring_factors: list[ScoringFactor] = Field(default_factory=list)
    positive_evidence_ids: list[str] = Field(default_factory=list)
    negative_evidence_ids: list[str] = Field(default_factory=list)
    supporting_signal_families: list[str] = Field(default_factory=list)
    independent_source_families: list[str] = Field(default_factory=list)
    model_version: str = "identity-attribution-v1"
    requires_review: bool = True
    quarantined: bool = True
    profile_fields: dict[str, Any] = Field(default_factory=dict)
    discovered_by_queries: list[str] = Field(default_factory=list)
    source_url: str | None = None
    links: list[dict[str, Any]] = Field(default_factory=list)
    conflict_reasons: list[str] = Field(default_factory=list)
    existence_evidence_ids: list[str] = Field(default_factory=list)
    attribution_evidence_ids: list[str] = Field(default_factory=list)


class SearchQuery(BaseModel):
    query_id: str
    query_text: str
    provider: str | None = None
    seed_id: str
    candidate_id: str
    template_id: str
    query_stage: str
    priority: int
    anchor_ids: list[str] = Field(default_factory=list)
    template_version: str = "1"
    status: str = "planned"
    result_count: int = 0
    error_code: str | None = None
    provider_results: list[dict[str, Any]] = Field(default_factory=list)


class SearchHitRecord(BaseModel):
    provider: str
    query_id: str
    query_text: str
    template_id: str
    title: str | None = None
    url: str
    snippet: str | None = None
    rank: int | None = None
    provider_timestamp: str | None = None
    collected_at: datetime = Field(default_factory=_utc_now)
    provider_status: str = "ok"
    warning: str | None = None


class PivotCandidate(BaseModel):
    pivot_id: str
    value: str
    pivot_type: str
    source_candidate_id: str
    evidence_id: str
    depth: int = Field(ge=1, le=2)
    attribution_score: float = Field(ge=0.0, le=1.0)
    status: Literal["queued", "processed", "rejected", "skipped"] = "queued"
    rejection_reason: str | None = None
    source_url: str | None = None
    excerpt: str | None = None
    priority: float = 0.0


class ProviderStatusRecord(BaseModel):
    kind: Literal["search_provider", "platform_adapter"]
    name: str
    status: str
    message: str | None = None
    http_status: int | None = None
    cache_hit: bool = False
    retries: int = 0
    calls: int = 0
    successes: int = 0
    failures: int = 0
    cache_hits: int = 0
