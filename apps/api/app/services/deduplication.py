from __future__ import annotations

import json
import re
from typing import Any

from app.modules.base import Evidence


def normalize_value(evidence_type: str, value: str) -> str:
    cleaned = value.strip()
    if evidence_type in {"email", "email_identity", "domain"}:
        return cleaned.lower()
    if evidence_type in {"username", "public_username_association"}:
        return cleaned.lower()
    if evidence_type == "phone_number":
        return re.sub(r"[^\d+]", "", cleaned)
    if evidence_type in {
        "public_profile",
        "public_avatar_reference",
        "public_repository_reference",
        "search_snippet_match",
        "direct_cross_link",
    }:
        return cleaned.rstrip("/").lower()
    return cleaned.lower()


def _dedupe_items(values: list[Any]) -> list[Any]:
    seen: set[str] = set()
    result: list[Any] = []
    for value in values:
        try:
            key = json.dumps(value, sort_keys=True, default=str)
        except TypeError:
            key = str(value)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def merge_evidence(items: list[Evidence]) -> list[Evidence]:
    """Merge equivalent observations while retaining every source attribution."""
    groups: dict[tuple[str, str, str], Evidence] = {}
    for item in items:
        candidate_key = str(
            item.metadata.get("identity_candidate_id")
            or item.metadata.get("candidate_id")
            or ""
        )
        key = (
            item.evidence_type,
            normalize_value(item.evidence_type, item.value),
            candidate_key if item.metadata.get("identity_evidence") else "",
        )
        if key not in groups:
            merged = item.model_copy(
                deep=True,
                update={
                    "metadata": {
                        **item.metadata,
                        "sources": [
                            {
                                "source": item.source,
                                "source_url": item.source_url,
                                "observed_at": item.observed_at.isoformat(),
                            }
                        ],
                        "source_families": [
                            item.metadata.get("source_family") or item.source
                        ],
                    }
                },
            )
            groups[key] = merged
        else:
            existing = groups[key]
            sources = list(existing.metadata.get("sources", []))
            sources.append(
                {
                    "source": item.source,
                    "source_url": item.source_url,
                    "observed_at": item.observed_at.isoformat(),
                }
            )
            sources = list({(s["source"], s["source_url"]): s for s in sources}.values())
            stronger = item.confidence > existing.confidence
            if stronger:
                existing.confidence = item.confidence
                # Keep source attribution of the strongest observation.
                existing.source = item.source
                existing.source_url = item.source_url
            merged_meta: dict[str, Any] = {**existing.metadata, **item.metadata}
            for list_key in (
                "query_provenance",
                "discovered_by_queries",
                "source_families",
            ):
                combined = list(existing.metadata.get(list_key) or []) + list(
                    item.metadata.get(list_key) or []
                )
                if combined:
                    merged_meta[list_key] = _dedupe_items(combined)
            merged_meta["sources"] = sources
            existing.metadata = merged_meta
    return list(groups.values())
