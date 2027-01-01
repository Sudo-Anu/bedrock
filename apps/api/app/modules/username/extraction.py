from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.modules.username.net import canonicalize_url
from app.modules.username.normalization import comparison_key
from app.modules.username.platforms.base import ProfileObservation
from app.modules.username.schemas import (
    EvidenceObservation,
    IdentityAnchor,
    IdentityCandidate,
    IdentitySeed,
    SearchHitRecord,
)
from app.modules.username.variants import VariantRecord

STOPWORDS = {
    "about",
    "with",
    "from",
    "that",
    "this",
    "your",
    "their",
    "have",
    "will",
    "into",
    "over",
    "under",
    "public",
    "profile",
    "official",
    "personal",
    "account",
    "user",
    "page",
    "the",
    "and",
    "for",
    "are",
    "was",
    "were",
    "not",
}


def _new_evidence_id() -> str:
    import uuid

    return f"ev_{uuid.uuid4().hex[:16]}"


def _tokens(value: str | None) -> set[str]:
    if not value:
        return set()
    return {
        token
        for token in re.findall(r"[\w@.+-]+", value.casefold(), flags=re.UNICODE)
        if len(token) >= 3 and token not in STOPWORDS
    }


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            timestamp = float(value)
            if timestamp > 10_000_000_000:
                timestamp /= 1000.0
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        try:
            if cleaned.endswith("Z"):
                cleaned = cleaned[:-1] + "+00:00"
            parsed = datetime.fromisoformat(cleaned)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            try:
                return datetime.fromtimestamp(float(cleaned), tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                return None
    return None


def _profile_datetime(observation: ProfileObservation) -> datetime | None:
    metadata = observation.metadata or {}
    for key in ("updated_at", "created_at", "creation_date", "created_utc", "joined_at", "published_at"):
        value = metadata.get(key)
        if value is None:
            continue
        parsed = _parse_datetime(value)
        if parsed:
            return parsed
    public = observation.public_fields or {}
    for key in ("updated_at", "created_at", "creation_date", "created_utc", "joined_at", "published_at"):
        parsed = _parse_datetime(public.get(key))
        if parsed:
            return parsed
    return None


def _link_domains(observation: ProfileObservation) -> set[str]:
    domains: set[str] = set()
    for link in observation.links:
        url = link.get("url") if isinstance(link, dict) else None
        if not isinstance(url, str):
            continue
        host = (urlparse(url).hostname or "").lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        if host and host != observation.platform.lower():
            domains.add(host)
    return domains


def build_profile_evidence(
    *,
    candidate: IdentityCandidate,
    observation: ProfileObservation,
    seed: IdentitySeed,
    anchors: list[IdentityAnchor],
    variants: list[VariantRecord] | None = None,
) -> list[EvidenceObservation]:
    """Extract normalized public evidence observations for one profile candidate."""
    variants = variants or []
    profile_url = observation.profile_url or observation.source_url or ""
    source_url = observation.source_url or profile_url
    platform = observation.platform
    base_meta: dict[str, Any] = {
        "candidate_id": candidate.candidate_id,
        "seed_id": seed.seed_id,
        "platform": platform,
        "profile_url": profile_url,
        "identity_evidence": True,
        "parser_version": observation.parser_version,
    }
    evidence: list[EvidenceObservation] = []

    def add(
        evidence_type: str,
        observed_value: str | None,
        *,
        verification_status: str = "observed",
        source_reliability: float = 0.8,
        excerpt: str | None = None,
        metadata: dict[str, Any] | None = None,
        source_published_at: datetime | None = None,
    ) -> EvidenceObservation:
        item = EvidenceObservation(
            evidence_id=_new_evidence_id(),
            candidate_id=candidate.candidate_id,
            evidence_type=evidence_type,
            observed_value=observed_value,
            source_name=platform,
            source_url=source_url or profile_url or "https://invalid.local",
            source_family=observation.source_family or platform,
            collected_at=observation.collected_at,
            source_published_at=source_published_at,
            verification_status=verification_status,
            source_reliability=source_reliability,
            extraction_method=observation.extraction_method,
            parser_version=observation.parser_version,
            excerpt=excerpt,
            metadata={**base_meta, **(metadata or {})},
        )
        evidence.append(item)
        return item

    if observation.existence_state == "confirmed" and profile_url:
        profile_evidence = add(
            "public_profile",
            profile_url,
            excerpt=observation.excerpt,
            metadata={
                "handle": observation.handle,
                "display_name": observation.display_name,
                "bio": observation.bio,
                "organization": observation.organization,
                "location": observation.location,
                "website": observation.website,
                "avatar_url": observation.avatar_url,
                "links": observation.links,
                "profile_fields": observation.public_fields,
                "existence_state": observation.existence_state,
                "existence_confidence": observation.existence_confidence,
                "existence_evidence": True,
            },
        )
        candidate.existence_evidence_ids.append(profile_evidence.evidence_id)

    handle_comp = comparison_key(observation.handle or "")
    seed_comp = seed.comparison_value
    variant_map = {comparison_key(item.value): item for item in variants}
    known_handle_anchors = [a for a in anchors if a.anchor_type == "known_handle"]
    if observation.handle:
        if seed.identifier_type == "handle" and handle_comp == seed_comp:
            add(
                "same_handle",
                observation.handle,
                metadata={"match": "exact_seed_handle"},
            )
        elif handle_comp in variant_map:
            variant = variant_map[handle_comp]
            add(
                "handle_variant",
                observation.handle,
                metadata={
                    "match": "generated_variant",
                    "transformation_rule": variant.transformation_rule,
                    "parent_value": variant.parent_value,
                },
            )
        else:
            for anchor in known_handle_anchors:
                if handle_comp == comparison_key(anchor.normalized_value):
                    add(
                        "same_handle",
                        observation.handle,
                        metadata={
                            "match": "known_handle_anchor",
                            "anchor_id": anchor.anchor_id,
                            "anchor_type": anchor.anchor_type,
                        },
                    )
                    break

    display_comp = comparison_key(observation.display_name or "")
    name_anchors = [a for a in anchors if a.anchor_type == "real_name"]
    name_seed_match = seed.identifier_type == "real_name" and display_comp == seed_comp
    anchor_name_match = any(display_comp == comparison_key(a.normalized_value) for a in name_anchors)
    if display_comp and (name_seed_match or anchor_name_match):
        matched_anchor = next(
            (a for a in name_anchors if display_comp == comparison_key(a.normalized_value)),
            None,
        )
        add(
            "display_name_match",
            observation.display_name,
            metadata={
                "match": "exact_real_name" if name_seed_match else "real_name_anchor",
                "anchor_id": matched_anchor.anchor_id if matched_anchor else None,
                "anchor_type": matched_anchor.anchor_type if matched_anchor else None,
                "_anchor_matched": bool(matched_anchor),
            },
        )

    # Organization/context matching and explicit conflicts.
    org_anchors = [
        a for a in anchors if a.anchor_type in {"organization", "school_or_company"}
    ]
    profile_org = observation.organization or str(
        (observation.public_fields or {}).get("organization") or ""
    )
    if profile_org and org_anchors:
        profile_tokens = _tokens(profile_org)
        matched = None
        for anchor in org_anchors:
            anchor_tokens = _tokens(anchor.normalized_value)
            if (
                comparison_key(anchor.normalized_value) in comparison_key(profile_org)
                or (profile_tokens and anchor_tokens and (profile_tokens <= anchor_tokens or anchor_tokens <= profile_tokens))
            ):
                matched = anchor
                break
        if matched:
            add(
                "organization_match",
                profile_org,
                metadata={
                    "anchor_id": matched.anchor_id,
                    "anchor_type": matched.anchor_type,
                    "match": "organization_anchor",
                    "_anchor_matched": True,
                },
            )
        else:
            add(
                "organization_conflict",
                profile_org,
                verification_status="observed",
                metadata={
                    "negative": True,
                    "conflict_type": "organization_conflict",
                    "penalty": 0.10,
                    "reason": "Public organization context differs from the supplied organization anchor.",
                    "anchors_compared": [a.value for a in org_anchors],
                },
            )

    bio = observation.bio or ""
    bio_tokens = _tokens(bio)
    field_anchors = [a for a in anchors if a.anchor_type == "field_keyword"]
    for anchor in field_anchors:
        anchor_comp = comparison_key(anchor.normalized_value)
        anchor_tokens = _tokens(anchor.normalized_value)
        phrase_match = bool(anchor_comp and anchor_comp in comparison_key(bio))
        token_match = bool(anchor_tokens and bio_tokens and anchor_tokens <= bio_tokens)
        if phrase_match or token_match:
            add(
                "field_match",
                anchor.value,
                excerpt=observation.excerpt,
                metadata={
                    "signal_family": "bio_overlap",
                    "anchor_id": anchor.anchor_id,
                    "anchor_type": anchor.anchor_type,
                    "match": "bio_field_keyword",
                    "_anchor_matched": True,
                },
            )
    # Meaningful bio overlap with organization/domain anchors (generic boilerplate excluded).
    contextual_anchors = [
        a
        for a in anchors
        if a.anchor_type in {"organization", "school_or_company", "domain", "field_keyword"}
    ]
    for anchor in contextual_anchors:
        anchor_tokens = _tokens(anchor.normalized_value)
        overlap = bio_tokens & anchor_tokens
        if len(overlap) >= 2 or (len(anchor_tokens) == 1 and overlap):
            if anchor.anchor_type == "field_keyword":
                continue  # field_match already records this signal family
            add(
                "bio_overlap",
                ", ".join(sorted(overlap)[:6]),
                excerpt=observation.excerpt,
                metadata={
                    "signal_family": "bio_overlap",
                    "anchor_id": anchor.anchor_id,
                    "anchor_type": anchor.anchor_type,
                    "match": "meaningful_bio_overlap",
                    "_anchor_matched": True,
                },
            )
            break

    # Public domain matching against supplied domain anchors.
    domains = _link_domains(observation)
    domain_anchors = [a for a in anchors if a.anchor_type == "domain"]
    for anchor in domain_anchors:
        if anchor.normalized_value.lower().removeprefix("www.") in domains:
            add(
                "same_public_domain",
                anchor.normalized_value,
                metadata={
                    "anchor_id": anchor.anchor_id,
                    "anchor_type": "domain",
                    "match": "public_domain_anchor",
                    "domains": sorted(domains),
                    "_anchor_matched": True,
                },
            )

    # Verified profile timestamps are weak supporting context only.
    published_at = _profile_datetime(observation)
    if published_at is not None:
        add(
            "temporal_consistency",
            published_at.isoformat(),
            source_published_at=published_at,
            metadata={"match": "public_profile_timestamp_present"},
        )

    return evidence


def build_search_snippet_evidence(
    *,
    candidate_id: str,
    hit: SearchHitRecord,
) -> EvidenceObservation:
    return EvidenceObservation(
        evidence_id=_new_evidence_id(),
        candidate_id=candidate_id,
        evidence_type="search_snippet_match",
        observed_value=hit.url,
        source_name=hit.provider,
        source_url=hit.url,
        source_family=hit.provider,
        collected_at=hit.collected_at,
        source_published_at=_parse_datetime(hit.provider_timestamp),
        verification_status="unverified",
        source_reliability=0.35,
        extraction_method="search_result_snippet",
        parser_version="1",
        excerpt=(hit.snippet or "")[:300] or None,
        metadata={
            "candidate_id": candidate_id,
            "identity_evidence": True,
            "query_id": hit.query_id,
            "query_text": hit.query_text,
            "template_id": hit.template_id,
            "title": hit.title,
            "rank": hit.rank,
            "provider_status": hit.provider_status,
            "warning": hit.warning,
            "search_snippet_only": True,
            "query_provenance": [
                {
                    "provider": hit.provider,
                    "query_id": hit.query_id,
                    "query_text": hit.query_text,
                    "template_id": hit.template_id,
                    "rank": hit.rank,
                    "collected_at": hit.collected_at.isoformat(),
                    "source_url": hit.url,
                }
            ],
        },
    )


def build_cross_candidate_signals(
    candidates: list[IdentityCandidate],
    evidence_by_candidate: dict[str, list[EvidenceObservation]],
) -> None:
    """Add same-domain and avatar signals shared between verified candidate profiles."""
    verified = [
        candidate
        for candidate in candidates
        if candidate.existence_state == "confirmed"
        and candidate.profile_url
        and candidate.platform
    ]
    domains_by_candidate: dict[str, set[str]] = {}
    avatars_by_candidate: dict[str, str] = {}
    for candidate in verified:
        fields = candidate.profile_fields or {}
        domains: set[str] = set()
        links = candidate.links or []
        for link in links:
            url = link.get("url") if isinstance(link, dict) else None
            if not isinstance(url, str):
                continue
            host = (urlparse(url).hostname or "").lower().rstrip(".")
            if host.startswith("www."):
                host = host[4:]
            if host and host not in {candidate.platform.lower(), "github.com", "gitlab.com", "reddit.com", "dev.to", "stackoverflow.com", "youtube.com", "twitter.com", "x.com"}:
                domains.add(host)
        website = fields.get("website") or fields.get("blog") or fields.get("website_url")
        if isinstance(website, str):
            host = (urlparse(website).hostname or "").lower().rstrip(".")
            if host.startswith("www."):
                host = host[4:]
            if host:
                domains.add(host)
        domains_by_candidate[candidate.candidate_id] = domains
        avatar = fields.get("avatar_url") or fields.get("profile_image") or fields.get("icon_img")
        if isinstance(avatar, str) and avatar.strip():
            lowered = avatar.casefold()
            if "default" not in lowered and "identicon" not in lowered:
                avatars_by_candidate[candidate.candidate_id] = lowered.split("?", 1)[0]

    # Direct cross-links between any two independently verified profiles.
    by_profile_url: dict[str, IdentityCandidate] = {}
    for candidate in verified:
        if candidate.profile_url:
            by_profile_url[canonicalize_url(candidate.profile_url)] = candidate
    for source in verified:
        if not source.profile_url:
            continue
        candidate_urls: list[str] = []
        for link in source.links or []:
            url = link.get("url") if isinstance(link, dict) else None
            if isinstance(url, str) and url.strip():
                candidate_urls.append(url.strip())
        website = (source.profile_fields or {}).get("website")
        if isinstance(website, str) and website.strip():
            candidate_urls.append(website.strip())
        for raw_url in candidate_urls:
            try:
                target_url = canonicalize_url(raw_url)
            except ValueError:
                continue
            target = by_profile_url.get(target_url)
            if target is None or target.candidate_id == source.candidate_id:
                continue
            exists = any(
                item.evidence_type == "direct_cross_link"
                and item.metadata.get("source_candidate_id") == source.candidate_id
                and item.metadata.get("target_candidate_id") == target.candidate_id
                for item in evidence_by_candidate.get(target.candidate_id, [])
            )
            if exists:
                continue
            evidence_by_candidate.setdefault(target.candidate_id, []).append(
                EvidenceObservation(
                    evidence_id=_new_evidence_id(),
                    candidate_id=target.candidate_id,
                    evidence_type="direct_cross_link",
                    observed_value=target.profile_url or raw_url,
                    source_name=source.platform or "public_profile",
                    source_url=source.profile_url,
                    source_family=source.platform or "public_profile",
                    collected_at=datetime.now(timezone.utc),
                    verification_status="observed",
                    source_reliability=0.95,
                    extraction_method="cross_candidate_profile_links",
                    parser_version="1",
                    excerpt=f"Explicit public link from {source.profile_url}",
                    metadata={
                        "candidate_id": target.candidate_id,
                        "identity_evidence": True,
                        "match": "explicit_public_cross_link",
                        "endpoints_verified": True,
                        "source_candidate_id": source.candidate_id,
                        "target_candidate_id": target.candidate_id,
                        "source_profile_url": source.profile_url,
                        "target_profile_url": target.profile_url,
                        "also_observed_in": raw_url,
                    },
                )
            )

    # Domain overlap grouping.
    by_domain: dict[str, list[IdentityCandidate]] = {}
    for candidate in verified:
        for domain in domains_by_candidate.get(candidate.candidate_id, set()):
            by_domain.setdefault(domain, []).append(candidate)
    for domain, owners in by_domain.items():
        if len(owners) < 2:
            continue
        for candidate in owners:
            others = [other for other in owners if other.candidate_id != candidate.candidate_id]
            if not others:
                continue
            item = EvidenceObservation(
                evidence_id=_new_evidence_id(),
                candidate_id=candidate.candidate_id,
                evidence_type="same_public_domain",
                observed_value=domain,
                source_name=candidate.platform or "identity",
                source_url=candidate.profile_url or candidate.source_url or "https://invalid.local",
                source_family=candidate.platform or "identity",
                collected_at=datetime.now(timezone.utc),
                verification_status="observed",
                source_reliability=0.85,
                extraction_method="cross_candidate_profile_links",
                parser_version="1",
                excerpt=f"Linked public domain shared with {', '.join(other.profile_url or other.candidate_value for other in others[:3])}",
                metadata={
                    "candidate_id": candidate.candidate_id,
                    "identity_evidence": True,
                    "match": "shared_user_controlled_domain",
                    "shared_with_candidate_ids": [other.candidate_id for other in others],
                    "domains": [domain],
                },
            )
            evidence_by_candidate.setdefault(candidate.candidate_id, []).append(item)

    # Avatar asset reference grouping.
    by_avatar: dict[str, list[IdentityCandidate]] = {}
    for candidate_id, avatar in avatars_by_candidate.items():
        by_avatar.setdefault(avatar, []).append(
            next(c for c in verified if c.candidate_id == candidate_id)
        )
    for avatar, owners in by_avatar.items():
        if len(owners) < 2:
            continue
        for candidate in owners:
            others = [other for other in owners if other.candidate_id != candidate.candidate_id]
            if not others:
                continue
            item = EvidenceObservation(
                evidence_id=_new_evidence_id(),
                candidate_id=candidate.candidate_id,
                evidence_type="avatar_asset_match",
                observed_value=avatar,
                source_name=candidate.platform or "identity",
                source_url=candidate.profile_url or candidate.source_url or "https://invalid.local",
                source_family=candidate.platform or "identity",
                collected_at=datetime.now(timezone.utc),
                verification_status="observed",
                source_reliability=0.7,
                extraction_method="cross_candidate_avatar_reference",
                parser_version="1",
                excerpt="Same publicly referenced avatar asset URL.",
                metadata={
                    "candidate_id": candidate.candidate_id,
                    "identity_evidence": True,
                    "match": "same_public_avatar_reference",
                    "shared_with_candidate_ids": [other.candidate_id for other in others],
                },
            )
            evidence_by_candidate.setdefault(candidate.candidate_id, []).append(item)


def avatar_hash_reference(url: str) -> str:
    return hashlib.sha256(url.strip().lower().encode("utf-8")).hexdigest()
