from __future__ import annotations

from datetime import datetime, timezone

from app.modules.base import ModuleResult
from app.services.confidence import annotate_confidence, overall_confidence
from app.services.deduplication import merge_evidence


def aggregate_results(
    investigation_id: str,
    input_type: str,
    value: str,
    results: list[ModuleResult],
) -> dict:
    all_evidence = []
    module_summaries = []
    identity_payload: dict | None = None
    for result in results:
        all_evidence.extend(result.evidence)
        module_summaries.append(
            {
                "module": result.module,
                "status": result.status,
                "summary": result.summary,
                "duration_ms": result.duration_ms,
                "error_code": result.error_code,
                "evidence_count": len(result.evidence),
            }
        )
        metadata = getattr(result, "metadata", None) or {}
        identity = metadata.get("identity")
        if isinstance(identity, dict):
            if identity_payload is None:
                identity_payload = identity
            else:
                # Merge defensive: only one identity module normally runs.
                identity_payload = {
                    **identity_payload,
                    **identity,
                    "candidates": [
                        *(identity_payload.get("candidates") or []),
                        *(identity.get("candidates") or []),
                    ],
                    "queries": [
                        *(identity_payload.get("queries") or []),
                        *(identity.get("queries") or []),
                    ],
                }
    merged = merge_evidence(all_evidence)
    annotate_confidence(merged)
    findings = [item.model_dump(mode="json") for item in merged]
    summary = {
        "evidence_count": len(findings),
        "module_count": len(results),
        "completed_modules": sum(1 for r in results if r.status in {"completed", "no_results"}),
        "failed_modules": sum(
            1 for r in results if r.status in {"failed", "timeout", "unavailable", "rate_limited"}
        ),
        "overall_confidence": overall_confidence(merged),
    }
    if identity_payload:
        counts = identity_payload.get("counts") or {}
        summary["identity_candidates"] = counts.get(
            "candidates", len(identity_payload.get("candidates") or [])
        )
        summary["identity_quarantined"] = counts.get(
            "quarantined_candidates",
            sum(1 for c in identity_payload.get("candidates") or [] if c.get("quarantined")),
        )
        summary["identity_provider_failures"] = counts.get("provider_failures", 0)
    result_payload = {
        "investigation_id": investigation_id,
        "input": {"type": input_type, "value": value},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "modules": module_summaries,
        "findings": findings,
        "summary": summary,
    }
    if identity_payload is not None:
        result_payload["identity"] = identity_payload
    return result_payload
