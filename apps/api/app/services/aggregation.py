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
    merged = merge_evidence(all_evidence)
    annotate_confidence(merged)
    findings = [item.model_dump(mode="json") for item in merged]
    return {
        "investigation_id": investigation_id,
        "input": {"type": input_type, "value": value},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "modules": module_summaries,
        "findings": findings,
        "summary": {
            "evidence_count": len(findings),
            "module_count": len(results),
            "completed_modules": sum(1 for r in results if r.status in {"completed", "no_results"}),
            "failed_modules": sum(
                1 for r in results if r.status in {"failed", "timeout", "unavailable", "rate_limited"}
            ),
            "overall_confidence": overall_confidence(merged),
        },
    }
