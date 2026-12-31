from __future__ import annotations

from typing import Any

from app.modules.base import Evidence
from app.services.deduplication import normalize_value

ENTITY_TYPE_BY_INPUT = {
    "email": "email",
    "domain": "domain",
    "username": "username",
    "phone": "phone_number",
    "image": "image_file",
}

ENTITY_TYPE_BY_EVIDENCE = {
    "public_username_association": "username",
    "public_profile": "public_profile",
    "public_avatar_reference": "public_avatar_reference",
    "display_name": "display_name",
    "pgp_identity": "pgp_identity",
    "public_repository_reference": "public_repository_reference",
    "breach_metadata": "breach_metadata",
    "email_identity": "email",
    "username": "username",
}

PREDICATE_BY_EVIDENCE_TYPE = {
    "public_username_association": "has_public_username",
    "public_profile": "has_public_profile",
    "public_avatar_reference": "has_avatar_reference",
    "display_name": "has_display_name",
    "pgp_identity": "has_pgp_identity",
    "public_repository_reference": "linked_public_repository",
    "breach_metadata": "has_breach_metadata",
    "email_identity": "has_email_identity",
    "username": "has_username",
}


def extract_graph(
    input_type: str,
    input_value: str,
    findings: list[Evidence] | list[dict],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build entity and relationship records from evidence-backed findings."""
    subject_type = ENTITY_TYPE_BY_INPUT.get(input_type, input_type)
    subject_value = input_value
    subject_norm = normalize_value(subject_type, subject_value)

    entities: dict[tuple[str, str], dict[str, Any]] = {}

    def add_entity(entity_type: str, value: str, evidence_count: int = 0) -> None:
        normalized = normalize_value(entity_type, value)
        key = (entity_type, normalized)
        if key not in entities:
            entities[key] = {
                "type": entity_type,
                "value": value,
                "normalized_value": normalized,
                "evidence_count": evidence_count,
            }
        else:
            entities[key]["evidence_count"] += evidence_count

    add_entity(subject_type, subject_value, evidence_count=0)
    relationships: list[dict[str, Any]] = []
    for item in findings:
        data = item.model_dump(mode="json") if isinstance(item, Evidence) else item
        evidence_type = data["evidence_type"]
        object_type = ENTITY_TYPE_BY_EVIDENCE.get(evidence_type, evidence_type)
        object_value = data["value"]
        add_entity(object_type, object_value, evidence_count=1)
        entities[(subject_type, subject_norm)]["evidence_count"] += 1
        object_norm = normalize_value(object_type, object_value)
        predicate = PREDICATE_BY_EVIDENCE_TYPE.get(evidence_type, f"has_{evidence_type}")
        relationships.append(
            {
                "subject_type": subject_type,
                "subject_value": subject_value,
                "subject_normalized": subject_norm,
                "predicate": predicate,
                "object_type": object_type,
                "object_value": object_value,
                "object_normalized": object_norm,
                "evidence_type": evidence_type,
                "source": data.get("source"),
                "source_url": data.get("source_url"),
                "confidence": data.get("confidence", 0.0),
                "verification_status": data.get("verification_status", "unverified"),
                "observed_at": data.get("observed_at"),
            }
        )
    relation_keys: set[tuple[str, str, str, str]] = set()
    unique_relationships = []
    for rel in relationships:
        key = (
            rel["subject_normalized"],
            rel["predicate"],
            rel["object_normalized"],
            rel["source"] or "",
        )
        if key in relation_keys:
            continue
        relation_keys.add(key)
        unique_relationships.append(rel)
    return list(entities.values()), unique_relationships
