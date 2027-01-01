from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.modules.username.entropy import uniqueness_band
from app.modules.username.schemas import (
    AttributionBand,
    EvidenceObservation,
    HandleUniqueness,
    IdentityAnchor,
    IdentityCandidate,
    IdentitySeed,
    ScoringFactor,
)

MODEL_VERSION = "identity-attribution-v1"

DEFAULT_SIGNAL_WEIGHTS: dict[str, float] = {
    "direct_cross_link": 0.30,
    "same_public_domain": 0.22,
    "same_handle": 0.16,
    "avatar_asset_match": 0.10,
    "bio_overlap": 0.08,
    "organization_match": 0.06,
    "display_name_match": 0.04,
    "temporal_consistency": 0.04,
}

EVIDENCE_TO_SIGNAL_FAMILY: dict[str, str] = {
    "direct_cross_link": "direct_cross_link",
    "same_public_domain": "same_public_domain",
    "same_handle": "same_handle",
    "handle_variant": "same_handle",
    "avatar_asset_match": "avatar_asset_match",
    "bio_overlap": "bio_overlap",
    "field_match": "bio_overlap",
    "organization_match": "organization_match",
    "display_name_match": "display_name_match",
    "temporal_consistency": "temporal_consistency",
}

UNIQUENESS_RARITY_MULTIPLIER = {
    "low": 0.20,
    "moderate": 0.55,
    "distinctive": 0.80,
    "high": 1.00,
}


def attribution_band(score: float) -> AttributionBand:
    if score <= 0.24:
        return "weak"
    if score <= 0.49:
        return "possible"
    if score <= 0.69:
        return "supported"
    if score <= 0.84:
        return "strong"
    return "very_strong"


@dataclass
class AttributionConfig:
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_SIGNAL_WEIGHTS))
    max_organization_conflict: float = 0.10
    max_identity_conflict: float = 0.15
    max_common_handle_collision: float = 0.20
    low_uniqueness_min_corroborations: int = 2
    model_version: str = MODEL_VERSION


@dataclass
class AttributionResult:
    score: float
    band: AttributionBand
    requires_review: bool
    quarantined: bool
    scoring_factors: list[ScoringFactor]
    positive_evidence_ids: list[str]
    negative_evidence_ids: list[str]
    supporting_signal_families: list[str]
    independent_source_families: list[str]
    conflict_reasons: list[str]
    model_version: str = MODEL_VERSION


class AttributionEngine:
    def __init__(self, config: AttributionConfig | None = None) -> None:
        self.config = config or AttributionConfig()

    def score(
        self,
        *,
        candidate: IdentityCandidate,
        seed: IdentitySeed,
        anchors: list[IdentityAnchor],
        evidence: list[EvidenceObservation],
        uniqueness: HandleUniqueness | None = None,
        collision_count: int = 0,
    ) -> AttributionResult:
        weights = {**DEFAULT_SIGNAL_WEIGHTS, **self.config.weights}
        factors: list[ScoringFactor] = []
        positive_ids: list[str] = []
        negative_ids: list[str] = []
        conflict_reasons: list[str] = []
        independent_sources: set[str] = set()

        grouped: dict[str, list[EvidenceObservation]] = {}
        for item in evidence:
            if item.metadata.get("negative"):
                continue
            family = EVIDENCE_TO_SIGNAL_FAMILY.get(item.evidence_type)
            if not family:
                continue
            grouped.setdefault(family, []).append(item)

        positive_families: list[str] = []
        signal_evidence_ids: dict[str, list[str]] = {}

        for family, items in grouped.items():
            # Cross-links require both endpoints verified.
            usable: list[EvidenceObservation] = []
            for item in items:
                if item.evidence_type == "direct_cross_link" and not item.metadata.get(
                    "endpoints_verified", False
                ):
                    continue
                usable.append(item)
            if not usable:
                continue
            # Keep the strongest observation per (signal family, source family).
            by_source: dict[str, EvidenceObservation] = {}
            for item in usable:
                current = by_source.get(item.source_family)
                if current is None or item.source_reliability > current.source_reliability:
                    by_source[item.source_family] = item
            strongest = max(
                by_source.values(),
                key=lambda item: (
                    item.source_reliability,
                    -len(item.evidence_id),
                ),
            )
            base_weight = weights.get(family, 0.0)
            multiplier = max(
                0.0,
                min(1.0, float(strongest.metadata.get("signal_multiplier", 1.0) or 1.0)),
            )
            note = None
            if family == "same_handle":
                band = uniqueness_band(uniqueness)
                rarity_multiplier = UNIQUENESS_RARITY_MULTIPLIER.get(band, 0.55)
                multiplier *= rarity_multiplier
                note = f"Rarity adjustment for {band} uniqueness: ×{rarity_multiplier:.2f}."
                if strongest.evidence_type == "handle_variant":
                    multiplier *= 0.50
                    note += " Generated variant match: ×0.50."
                elif any(item.evidence_type == "handle_variant" for item in usable):
                    multiplier *= 0.50
                    note += " Generated variant match: ×0.50."
            contribution = round(base_weight * multiplier, 4)
            if contribution > 0:
                positive_families.append(family)
                evidence_ids = [item.evidence_id for item in usable]
                positive_ids.extend(evidence_ids)
                signal_evidence_ids[family] = evidence_ids
                for source_family in by_source:
                    independent_sources.add(source_family)
                factors.append(
                    ScoringFactor(
                        signal=family,
                        weight=base_weight,
                        multiplier=round(multiplier, 4),
                        contribution=contribution,
                        evidence_ids=evidence_ids,
                        source_family=strongest.source_family,
                        note=note,
                    )
                )

        # Also record a zero-contribution ledger entry for unverified cross-links.
        for item in evidence:
            if item.evidence_type == "direct_cross_link" and not item.metadata.get(
                "endpoints_verified", False
            ):
                factors.append(
                    ScoringFactor(
                        signal="direct_cross_link",
                        weight=weights.get("direct_cross_link", 0.30),
                        multiplier=0.0,
                        contribution=0.0,
                        evidence_ids=[item.evidence_id],
                        source_family=item.source_family,
                        note="Cross-link contribution withheld until both public endpoints are verified.",
                    )
                )

        # Explicit negative/conflict evidence.
        conflict_caps = {
            "organization_conflict": self.config.max_organization_conflict,
            "identity_conflict": self.config.max_identity_conflict,
            "common_handle_collision": self.config.max_common_handle_collision,
        }
        conflict_totals: dict[str, float] = {}
        for item in evidence:
            if not item.metadata.get("negative"):
                continue
            conflict_type = str(item.metadata.get("conflict_type") or "identity_conflict")
            penalty = max(0.0, float(item.metadata.get("penalty", 0.0) or 0.0))
            cap = conflict_caps.get(conflict_type, self.config.max_identity_conflict)
            used = conflict_totals.get(conflict_type, 0.0)
            effective = min(penalty, max(0.0, cap - used))
            if effective <= 0:
                continue
            conflict_totals[conflict_type] = used + effective
            negative_ids.append(item.evidence_id)
            reason = str(item.metadata.get("reason") or conflict_type.replace("_", " "))
            if reason not in conflict_reasons:
                conflict_reasons.append(reason)
            factors.append(
                ScoringFactor(
                    signal=conflict_type,
                    weight=effective,
                    multiplier=1.0,
                    contribution=-round(effective, 4),
                    evidence_ids=[item.evidence_id],
                    source_family=item.source_family,
                    note=reason,
                )
            )

        # Common-handle collision penalty (does not reward raw hit counts).
        band = uniqueness_band(uniqueness)
        if band in {"low", "moderate"} and collision_count >= 2:
            used = conflict_totals.get("common_handle_collision", 0.0)
            proposed = min(self.config.max_common_handle_collision, 0.08 * (collision_count - 1))
            effective = min(proposed, max(0.0, self.config.max_common_handle_collision - used))
            if effective > 0:
                conflict_totals["common_handle_collision"] = used + effective
                factor_ids = signal_evidence_ids.get("same_handle", [])
                negative_ids.extend(factor_ids)
                reason = "Common handle appears on multiple unrelated public profiles without enough corroboration."
                if reason not in conflict_reasons:
                    conflict_reasons.append(reason)
                factors.append(
                    ScoringFactor(
                        signal="common_handle_collision",
                        weight=effective,
                        multiplier=1.0,
                        contribution=-round(effective, 4),
                        evidence_ids=factor_ids,
                        note=reason,
                    )
                )

        raw_positive = sum(f.contribution for f in factors if f.contribution > 0)
        raw_negative = sum(-f.contribution for f in factors if f.contribution < 0)
        score = round(max(0.0, min(1.0, raw_positive - raw_negative)), 4)
        gate_reasons: list[str] = []

        positive_families_set = set(positive_families)
        non_handle_families = positive_families_set - {
            "same_handle",
            "display_name_match",
            "temporal_consistency",
        }
        snippet_evidence = [item for item in evidence if item.evidence_type == "search_snippet_match"]
        snippet_only = bool(snippet_evidence) and not positive_families_set
        requires_review = False
        quarantined = False
        low_uniqueness_blocked = False

        def cap_score(limit: float, reason: str) -> None:
            nonlocal score
            if score > limit:
                score = limit
            if reason not in gate_reasons:
                gate_reasons.append(reason)

        if candidate.existence_state != "confirmed":
            cap_score(0.49, "Candidate profile is not independently verified.")
            requires_review = True
        if snippet_only:
            cap_score(0.49, "Search-snippet-only candidate cannot exceed possible.")
            requires_review = True

        if positive_families_set and not non_handle_families:
            cap_score(
                0.49,
                "No candidate can be marked strong solely from a handle/name match.",
            )
            requires_review = True

        if seed.identifier_type == "handle" and band == "low":
            corroborating_families = len(positive_families_set)
            has_non_handle = bool(non_handle_families)
            if (
                corroborating_families < self.config.low_uniqueness_min_corroborations
                or not has_non_handle
            ):
                cap_score(
                    0.49,
                    "Low-uniqueness handle lacks two independent corroborating signal families including a non-handle signal.",
                )
                requires_review = True
                low_uniqueness_blocked = True

        if seed.identifier_type == "handle" and band == "moderate":
            if positive_families_set and not non_handle_families:
                cap_score(
                    0.49,
                    "Moderate-uniqueness handle requires a strong corroborating signal.",
                )
                requires_review = True

        if seed.identifier_type == "real_name":
            anchor_match = any(
                item.metadata.get("_anchor_matched") or item.metadata.get("anchor_id")
                for item in evidence
                if not item.metadata.get("negative")
                and item.evidence_type
                in {
                    "organization_match",
                    "same_public_domain",
                    "bio_overlap",
                    "field_match",
                    "display_name_match",
                    "same_handle",
                }
            )
            if not anchor_match or len(positive_families_set) < 2:
                cap_score(
                    0.49,
                    "Real-name candidate requires an anchor match and an independent supporting signal before exceeding possible.",
                )
                requires_review = True

        if seed.identifier_type == "handle" and band in {"distinctive", "high"}:
            if positive_families_set and not non_handle_families:
                cap_score(
                    0.49,
                    "Source verification and at least one corroborating non-handle signal are required.",
                )
                requires_review = True

        if conflict_reasons:
            requires_review = True

        score = round(max(0.0, min(1.0, score)), 4)
        final_band = attribution_band(score)
        if final_band in {"weak", "possible"}:
            requires_review = True
        if low_uniqueness_blocked:
            quarantined = True
        if final_band in {"weak", "possible"}:
            quarantined = True

        # Include gate reasons as explanatory factors when present (zero contribution).
        for reason in gate_reasons:
            factors.append(
                ScoringFactor(
                    signal="policy_gate",
                    weight=0.0,
                    multiplier=1.0,
                    contribution=0.0,
                    evidence_ids=[],
                    note=reason,
                )
            )

        # Deduplicate IDs while preserving order.
        positive_ids = list(dict.fromkeys(positive_ids))
        negative_ids = list(dict.fromkeys(negative_ids))
        return AttributionResult(
            score=score,
            band=final_band,
            requires_review=requires_review,
            quarantined=quarantined,
            scoring_factors=factors,
            positive_evidence_ids=positive_ids,
            negative_evidence_ids=negative_ids,
            supporting_signal_families=sorted(positive_families_set),
            independent_source_families=sorted(independent_sources),
            conflict_reasons=conflict_reasons,
            model_version=self.config.model_version,
        )
