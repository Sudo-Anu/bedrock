from __future__ import annotations

import re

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
    }:
        return cleaned.rstrip("/").lower()
    return cleaned.lower()


def merge_evidence(items: list[Evidence]) -> list[Evidence]:
    """Merge equivalent observations while retaining every source attribution."""
    groups: dict[tuple[str, str], Evidence] = {}
    for item in items:
        key = (item.evidence_type, normalize_value(item.evidence_type, item.value))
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
            existing.metadata = {**existing.metadata, **item.metadata, "sources": sources}
    return list(groups.values())
