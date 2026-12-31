from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.modules.base import Evidence


@dataclass
class Observation:
    evidence_type: str
    value: str
    source: str
    source_url: str | None
    confidence: float
    verification_status: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResolverOutcome:
    status: str
    observations: list[Observation] = field(default_factory=list)
    error_code: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def _clamp(value: float) -> float:
    return round(min(max(float(value), 0.0), 1.0), 2)


def to_evidence(observations: list[Observation], observed_at: datetime) -> list[Evidence]:
    """Convert mapper observations into the shared platform Evidence schema."""
    items: list[Evidence] = []
    seen: set[tuple[str, str, str | None]] = set()
    for obs in observations:
        if not obs.value or not obs.value.strip():
            continue
        key = (obs.evidence_type, obs.value.strip().lower(), obs.source_url)
        if key in seen:
            continue
        seen.add(key)
        metadata = dict(obs.metadata)
        metadata.setdefault("provider", obs.source)
        items.append(
            Evidence(
                value=obs.value.strip(),
                evidence_type=obs.evidence_type,
                source=obs.source,
                source_url=obs.source_url,
                observed_at=observed_at,
                confidence=_clamp(obs.confidence),
                verification_status=obs.verification_status,
                metadata=metadata,
            )
        )
    return items


def map_gravatar(payload: Any) -> list[Observation]:
    """Map a Gravatar public profile response to observations."""
    if not isinstance(payload, dict):
        return []
    entries = payload.get("entry")
    if not isinstance(entries, list):
        return []
    observations: list[Observation] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        profile_url = entry.get("profileUrl") or entry.get("profile_url") or entry.get("url")
        username = entry.get("preferredUsername") or entry.get("username")
        display_name = entry.get("displayName") or entry.get("name")
        avatar_url = entry.get("thumbnailUrl")
        if not avatar_url:
            photos = entry.get("photos")
            if isinstance(photos, list):
                for photo in photos:
                    if isinstance(photo, dict) and isinstance(photo.get("value"), str):
                        avatar_url = photo["value"]
                        break
        if profile_url:
            observations.append(
                Observation(
                    evidence_type="public_profile",
                    value=str(profile_url),
                    source="gravatar",
                    source_url=str(profile_url),
                    confidence=0.85,
                    verification_status="observed",
                    metadata={
                        "provider": "gravatar",
                        "username": username,
                        "display_name": display_name,
                        "association": "public_profile_lookup_by_email_hash",
                    },
                )
            )
        if username:
            observations.append(
                Observation(
                    evidence_type="public_username_association",
                    value=str(username),
                    source="gravatar",
                    source_url=str(profile_url) if profile_url else None,
                    confidence=0.85,
                    verification_status="observed",
                    metadata={
                        "provider": "gravatar",
                        "platform": "gravatar",
                        "profile_url": profile_url,
                        "display_name": display_name,
                        "association_type": "public_profile_username",
                    },
                )
            )
        if display_name:
            observations.append(
                Observation(
                    evidence_type="display_name",
                    value=str(display_name),
                    source="gravatar",
                    source_url=str(profile_url) if profile_url else None,
                    confidence=0.7,
                    verification_status="observed",
                    metadata={"provider": "gravatar", "profile_url": profile_url},
                )
            )
        if avatar_url:
            observations.append(
                Observation(
                    evidence_type="public_avatar_reference",
                    value=str(avatar_url),
                    source="gravatar",
                    source_url=str(profile_url) if profile_url else None,
                    confidence=0.8,
                    verification_status="observed",
                    metadata={"provider": "gravatar"},
                )
            )
        accounts = entry.get("accounts")
        if isinstance(accounts, list):
            for account in accounts:
                if not isinstance(account, dict):
                    continue
                account_url = account.get("url")
                if not account_url:
                    continue
                observations.append(
                    Observation(
                        evidence_type="public_profile",
                        value=str(account_url),
                        source="gravatar",
                        source_url=str(account_url),
                        confidence=0.75,
                        verification_status="observed",
                        metadata={
                            "provider": "gravatar",
                            "shortname": account.get("shortname"),
                            "username": account.get("username"),
                            "display": account.get("display"),
                            "association_type": "public_linked_account",
                        },
                    )
                )
    return observations


def map_github_commits(items: Any, email: str) -> list[Observation]:
    """Map GitHub public commit search results to associations with the exact email."""
    if not isinstance(items, list):
        return []
    target = email.strip().lower()
    observations: list[Observation] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        sha = item.get("sha")
        commit_url = item.get("html_url")
        repository = item.get("repository") if isinstance(item.get("repository"), dict) else {}
        repo_url = repository.get("html_url") if isinstance(repository.get("html_url"), str) else None
        repo_name = repository.get("full_name")
        author = item.get("author") if isinstance(item.get("author"), dict) else {}
        commit = item.get("commit") if isinstance(item.get("commit"), dict) else {}
        commit_author = commit.get("author") if isinstance(commit.get("author"), dict) else {}

        commit_email = commit_author.get("email")
        if not isinstance(commit_email, str) or commit_email.strip().lower() != target:
            continue

        commit_date = commit_author.get("date")
        author_login = author.get("login")
        author_name = commit_author.get("name")
        author_url = author.get("html_url")
        if not commit_url and repo_name and sha:
            commit_url = f"https://github.com/{repo_name}/commit/{sha}"
        if not commit_url:
            continue

        common_meta = {
            "provider": "github",
            "association_type": "commit_author_email",
            "repository": repo_name,
            "repository_url": repo_url,
            "commit_url": commit_url,
            "commit_sha": sha,
            "commit_date": commit_date,
            "note": "Commit author metadata is user-supplied and may not prove account ownership.",
        }
        if author_login:
            observations.append(
                Observation(
                    evidence_type="public_username_association",
                    value=str(author_login),
                    source="github_public",
                    source_url=str(author_url) if author_url else str(commit_url),
                    confidence=0.85,
                    verification_status="observed",
                    metadata={
                        **common_meta,
                        "platform": "github",
                        "author_display_name": author_name,
                        "author_url": author_url,
                    },
                )
            )
        if repo_url:
            observations.append(
                Observation(
                    evidence_type="public_repository_reference",
                    value=repo_url,
                    source="github_public",
                    source_url=str(commit_url),
                    confidence=0.8,
                    verification_status="observed",
                    metadata={
                        **common_meta,
                        "author_username": author_login,
                        "author_display_name": author_name,
                    },
                )
            )
        if author_name:
            observations.append(
                Observation(
                    evidence_type="display_name",
                    value=str(author_name),
                    source="github_public",
                    source_url=str(commit_url),
                    confidence=0.65,
                    verification_status="observed",
                    metadata={
                        "provider": "github",
                        "association_type": "commit_author_name",
                        "commit_url": commit_url,
                        "repository": repo_name,
                        "note": "Commit author name is self-reported metadata.",
                    },
                )
            )
    return observations


def _uid_matches_email(uid: str, target: str) -> bool:
    """Match only the exact email address embedded in a user ID, never a substring."""
    cleaned = uid.strip().lower()
    if cleaned == target:
        return True
    bracketed = re.findall(r"<([^<>\s]+)>", cleaned)
    return any(address.strip() == target for address in bracketed)


def map_pgp_entries(entries: Any, email: str) -> list[Observation]:
    """Map parsed keyserver user-ID records matching the exact email."""
    if not isinstance(entries, list):
        return []
    target = email.strip().lower()
    observations: list[Observation] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        uid = entry.get("uid")
        if not isinstance(uid, str) or not uid.strip():
            continue
        if not _uid_matches_email(uid, target):
            continue
        created_at = entry.get("created_at")
        observations.append(
            Observation(
                evidence_type="pgp_identity",
                value=uid.strip(),
                source="pgp",
                source_url=entry.get("source_url"),
                confidence=0.9,
                verification_status="observed",
                metadata={
                    "provider": "pgp",
                    "keyserver": entry.get("keyserver"),
                    "key_id": entry.get("key_id"),
                    "fingerprint": entry.get("fingerprint"),
                    "key_created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
                    "association_type": "public_key_user_id",
                    "note": "Public key user ID is a public record association, not proof of current identity.",
                },
            )
        )
    return observations


def map_breach_metadata(payload: Any, provider: str) -> list[Observation]:
    """Map minimal provider-reported exposure metadata (never raw credentials)."""
    if not isinstance(payload, dict):
        return []
    exposures = payload.get("exposures")
    if exposures is None:
        exposures = payload.get("breaches")
    if not isinstance(exposures, list):
        return []
    observations: list[Observation] = []
    for exposure in exposures[:25]:
        if not isinstance(exposure, dict):
            continue
        name = exposure.get("name") or exposure.get("title") or exposure.get("breach_name")
        if not name:
            continue
        categories = exposure.get("data_categories") or exposure.get("categories") or []
        if isinstance(categories, list):
            categories = [str(item)[:80] for item in categories[:10]]
        else:
            categories = []
        reference = exposure.get("reference") or exposure.get("id") or name
        source_url = exposure.get("url") if isinstance(exposure.get("url"), str) else None
        observations.append(
            Observation(
                evidence_type="breach_metadata",
                value=f"{provider}: {name}",
                source="breach_metadata",
                source_url=source_url,
                confidence=0.6,
                verification_status="reported",
                metadata={
                    "provider": provider,
                    "exposure": str(name),
                    "exposure_date": exposure.get("date") or exposure.get("exposure_date"),
                    "data_categories": categories,
                    "provider_reference": str(reference),
                    "note": "Provider-reported exposure metadata; not independently verified. Raw credentials are never collected.",
                },
            )
        )
    return observations
