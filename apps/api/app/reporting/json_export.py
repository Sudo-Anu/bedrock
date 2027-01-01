from __future__ import annotations

from datetime import datetime, timezone


def build_report(
    investigation: dict,
    runs: list[dict],
    events: list[dict],
    entities: list[dict] | None = None,
    relationships: list[dict] | None = None,
) -> dict:
    results = investigation.get("results") or {}
    report = {
        "report_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "investigation": {
            "id": investigation["id"],
            "input_type": investigation["input_type"],
            "value": investigation["value"],
            "mode": investigation["mode"],
            "status": investigation["status"],
            "created_at": investigation["created_at"],
            "completed_at": investigation.get("completed_at"),
        },
        "summary": results.get("summary", {}),
        "modules": results.get("modules", []),
        "findings": results.get("findings", []),
        "entities": entities or [],
        "relationships": relationships or [],
        "module_runs": runs,
        "events": events,
    }
    identity = results.get("identity")
    if isinstance(identity, dict):
        report["identity"] = identity
        report["candidates"] = identity.get("candidates", [])
        report["queries"] = identity.get("queries", [])
        report["provider_statuses"] = identity.get("provider_statuses", [])
        report["pivots"] = identity.get("pivots", [])
    return report
