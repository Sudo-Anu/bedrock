from __future__ import annotations

from app.modules.base import Evidence


def rationale_for(item: Evidence) -> str:
    reasons = []
    if item.metadata.get("identity_evidence"):
        state = item.metadata.get("existence_state", "indeterminate")
        band = item.metadata.get("attribution_band", "weak")
        reasons.append(
            f"identity candidate existence is {state} and attribution band is {band}"
        )
        if item.metadata.get("quarantined"):
            reasons.append("quarantined pending analyst review")
        families = item.metadata.get("supporting_signal_families") or []
        if families:
            reasons.append(
                "supported by signal families: " + ", ".join(str(f) for f in families)
            )
        if item.metadata.get("search_snippet_only") or item.evidence_type == "search_snippet_match":
            reasons.append("search snippet is unverified and not independent proof")
        reasons.append("candidate association is not proof of identity")
        sources = item.metadata.get("sources") or [{"source": item.source}]
        independent = len({s.get("source") for s in sources})
        if independent > 1:
            reasons.append(f"corroborated by {independent} independent sources")
        else:
            reasons.append("not independently corroborated")
        return "; ".join(reasons).capitalize() + "."

    if item.verification_status in {"verified", "observed"}:
        reasons.append("directly observed from the named source")
    elif item.verification_status == "reported":
        reasons.append("reported by the named provider and not independently verified")
    elif item.verification_status == "single_source":
        reasons.append("supported by a single source without independent corroboration")
    else:
        reasons.append("inferred, unverified, or possible association")

    sources = item.metadata.get("sources") or [{"source": item.source}]
    independent = len({s.get("source") for s in sources})
    if independent > 1:
        reasons.append(f"corroborated by {independent} independent sources")
    else:
        reasons.append("not independently corroborated")

    if item.confidence < 0.5:
        reasons.append("confidence kept low due to ambiguity")
    elif item.confidence >= 0.85:
        reasons.append("high-confidence association, still not proof of identity")
    else:
        reasons.append("moderate confidence based on source reliability")
    return "; ".join(reasons).capitalize() + "."


def annotate_confidence(items: list[Evidence]) -> None:
    for item in items:
        item.metadata = {**item.metadata, "confidence_rationale": rationale_for(item)}


def overall_confidence(items: list[Evidence]) -> float:
    if not items:
        return 0.0
    total = sum(item.confidence for item in items) / len(items)
    return round(min(max(total, 0.0), 1.0), 2)
