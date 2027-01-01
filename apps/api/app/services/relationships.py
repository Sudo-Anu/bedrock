from __future__ import annotations

from typing import Any

from app.modules.base import Evidence
from app.services.deduplication import normalize_value

ENTITY_TYPE_BY_INPUT = {
    "email": "email",
    "domain": "domain",
    "username": "username",
    "nickname": "username",
    "name": "person_name",
    "identity": "identity",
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


def _certainty_label(metadata: dict[str, Any]) -> str:
    if metadata.get("quarantined"):
        return "Quarantined candidate association — not confirmed identity"
    if metadata.get("requires_review"):
        return "Candidate association requires analyst review — not proof of identity"
    band = metadata.get("attribution_band") or "weak"
    return f"{str(band).replace('_', ' ')} candidate association — evidence-backed, not proof of identity"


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
        metadata = data.get("metadata") or {}
        evidence_type = data["evidence_type"]

        if metadata.get("identity_candidate"):
            # Only verified public profile observations become graph candidate
            # entities. Internal attribution signals, snippets and conflicts are
            # preserved in findings/candidate detail without creating misleading
            # identity edges.
            if evidence_type != "public_profile":
                continue
            object_type = "public_profile"
            object_value = str(
                metadata.get("profile_url")
                or data.get("source_url")
                or data.get("value")
                or ""
            )
            if not object_value:
                continue
            add_entity(object_type, object_value, evidence_count=1)
            entities[(subject_type, subject_norm)]["evidence_count"] += 1
            object_norm = normalize_value(object_type, object_value)
            if metadata.get("quarantined"):
                predicate = "has_quarantined_profile_candidate"
                relationship_state = "quarantined_candidate"
            elif metadata.get("requires_review"):
                predicate = "has_review_profile_candidate"
                relationship_state = "needs_review_candidate"
            else:
                predicate = "has_supported_profile_candidate"
                relationship_state = "supported_candidate"
            attribution_score = float(
                metadata.get("attribution_score")
                if metadata.get("attribution_score") is not None
                else data.get("confidence", 0.0)
            )
            rel_metadata = {
                "identity_evidence": True,
                "candidate_id": metadata.get("candidate_id"),
                "candidate_value": metadata.get("candidate_value"),
                "platform": metadata.get("platform"),
                "existence_state": metadata.get("existence_state"),
                "existence_confidence": metadata.get("existence_confidence"),
                "attribution_score": attribution_score,
                "attribution_band": metadata.get("attribution_band"),
                "uniqueness": metadata.get("uniqueness"),
                "requires_review": bool(metadata.get("requires_review")),
                "quarantined": bool(metadata.get("quarantined")),
                "relationship_state": relationship_state,
                "certainty_label": _certainty_label(metadata),
                "supporting_signal_families": metadata.get("supporting_signal_families") or [],
                "conflict_reasons": metadata.get("conflict_reasons") or [],
                "discovered_by_queries": metadata.get("discovered_by_queries") or [],
                "transformation_rule": metadata.get("transformation_rule"),
                "pivot_depth": metadata.get("pivot_depth", 0),
                "parent_candidate_id": metadata.get("parent_candidate_id"),
                "model_version": metadata.get("attribution_model_version"),
                "not_proof_of_identity": True,
            }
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
                    "confidence": attribution_score,
                    "verification_status": relationship_state,
                    "observed_at": data.get("observed_at"),
                    "metadata": rel_metadata,
                    **{
                        key: value
                        for key, value in rel_metadata.items()
                        if key
                        not in {
                            "supporting_signal_families",
                            "conflict_reasons",
                            "discovered_by_queries",
                            "uniqueness",
                        }
                    },
                }
            )
            continue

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
    relation_keys: set[tuple[str, str, str, str, str]] = set()
    unique_relationships = []
    for rel in relationships:
        metadata = rel.get("metadata") or {}
        key = (
            rel["subject_normalized"],
            rel["predicate"],
            rel["object_normalized"],
            rel["source"] or "",
            str(metadata.get("candidate_id") or ""),
        )
        if key in relation_keys:
            continue
        relation_keys.add(key)
        unique_relationships.append(rel)
    return list(entities.values()), unique_relationships
