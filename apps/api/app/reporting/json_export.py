from __future__ import annotations

from datetime import datetime, timezone


def build_report(investigation: dict, runs: list[dict], events: list[dict]) -> dict:
    results = investigation.get("results") or {}
    return {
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
        "module_runs": runs,
        "events": events,
    }
