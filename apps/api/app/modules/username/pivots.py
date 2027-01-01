from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from app.modules.username.net import validate_public_url
from app.modules.username.schemas import (
    EvidenceObservation,
    IdentityCandidate,
    PivotCandidate,
)

ALLOWED_PIVOT_TYPES = {"public_handle", "profile_url", "public_domain", "public_display_name"}
DISALLOWED_LINK_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".pdf",
    ".zip",
    ".mp4",
    ".mp3",
}
SENSITIVE_HOSTS = {
    "gravatar.com",
    "secure.gravatar.com",
    "twitter.com",
    "x.com",
}
PLATFORM_HOST_HINTS = {
    "github.com": "github",
    "gitlab.com": "gitlab",
    "reddit.com": "reddit",
    "www.reddit.com": "reddit",
    "dev.to": "devto",
    "stackoverflow.com": "stackoverflow",
    "www.youtube.com": "youtube",
    "youtube.com": "youtube",
}


def _safe_link_target(url: str) -> tuple[bool, str | None]:
    ok, reason = validate_public_url(url)
    if not ok:
        return False, reason or "unsafe_url"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    if any(path.endswith(ext) for ext in DISALLOWED_LINK_EXTENSIONS):
        return False, "unsupported_link_resource"
    if host in SENSITIVE_HOSTS:
        return False, "sensitive_or_unsupported_host"
    return True, None


@dataclass
class PivotQueue:
    items: list[PivotCandidate] = field(default_factory=list)
    seen_keys: set[str] = field(default_factory=set)
    max_pivots: int = 10

    def enqueue(self, pivot: PivotCandidate) -> bool:
        key = f"{pivot.pivot_type}:{pivot.value.strip().casefold()}"
        if key in self.seen_keys or len(self.items) >= self.max_pivots:
            return False
        self.seen_keys.add(key)
        self.items.append(pivot)
        return True

    def ordered(self) -> list[PivotCandidate]:
        return sorted(
            [item for item in self.items if item.status == "queued"],
            key=lambda item: (-item.priority, item.depth, item.pivot_id),
        )


def extract_pivots(
    *,
    source_candidate: IdentityCandidate,
    evidence: list[EvidenceObservation],
    existing_identifiers: set[str],
    depth: int,
    max_depth: int,
    max_pivots: int,
    min_attribution: float,
    source_profile_verified: bool,
) -> list[PivotCandidate]:
    """Extract bounded, evidence-backed pivots from a verified candidate profile."""
    if depth >= max_depth or max_depth <= 0:
        return []
    if not source_profile_verified or source_candidate.existence_state != "confirmed":
        return []
    if source_candidate.attribution_score < min_attribution:
        return []
    if source_candidate.attribution_band in {"weak", "possible"}:
        return []

    source_evidence_id = next(
        (item.evidence_id for item in evidence if item.evidence_type == "public_profile"),
        source_candidate.existence_evidence_ids[0] if source_candidate.existence_evidence_ids else "",
    )
    if not source_evidence_id:
        return []
    pivots: list[PivotCandidate] = []
    seen_local: set[str] = set()

    def add(value: str, pivot_type: str, source_url: str, excerpt: str | None, directness: float) -> None:
        if pivot_type not in ALLOWED_PIVOT_TYPES:
            return
        key = f"{pivot_type}:{value.strip().casefold()}"
        if key in existing_identifiers or key in seen_local:
            return
        seen_local.add(key)
        priority = round(
            source_candidate.attribution_score * 0.45
            + directness * 0.30
            + (1.0 - 0.15 * depth) * 0.15
            + 0.10,
            4,
        )
        pivots.append(
            PivotCandidate(
                pivot_id=f"pv_{len(pivots) + 1}_{abs(hash(key)) % 100000:05d}",
                value=value,
                pivot_type=pivot_type,
                source_candidate_id=source_candidate.candidate_id,
                evidence_id=source_evidence_id,
                depth=depth + 1,
                attribution_score=source_candidate.attribution_score,
                source_url=source_url,
                excerpt=excerpt,
                priority=priority,
                status="queued",
            )
        )

    source_url = source_candidate.profile_url or source_candidate.source_url or ""
    for link in source_candidate.links or []:
        raw_url = link.get("url") if isinstance(link, dict) else None
        if not isinstance(raw_url, str) or not raw_url.strip():
            continue
        url = raw_url.strip()
        safe, _ = _safe_link_target(url)
        if not safe:
            continue
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        platform_hint = PLATFORM_HOST_HINTS.get(host)
        if host in PLATFORM_HOST_HINTS:
            # A direct cross-link to another verified-able public profile.
            add(
                url,
                "profile_url",
                source_url,
                (link.get("label") or "Public profile link")[:240],
                1.0,
            )
            if platform_hint and platform_hint == "github":
                segments = [seg for seg in parsed.path.split("/") if seg]
                if segments:
                    add(segments[0], "public_handle", source_url, "GitHub handle link", 0.95)
            continue
        domain = host[4:] if host.startswith("www.") else host
        if domain and "." in domain:
            add(domain, "public_domain", source_url, "Public personal/portfolio website link", 0.85)

    # Explicitly published display names may be pivoted only when relevant and verified.
    if source_candidate.profile_fields.get("display_name"):
        display_name = str(source_candidate.profile_fields["display_name"]).strip()
        if display_name and len(display_name) <= 120:
            # Keep display-name pivots lower priority than direct profile/domain links.
            add(display_name, "public_display_name", source_url, "Publicly displayed profile name", 0.35)

    return pivots


class BoundedPivotManager:
    def __init__(
        self,
        *,
        max_depth: int = 2,
        max_pivots: int = 10,
        min_attribution: float = 0.70,
    ) -> None:
        self.max_depth = max(0, min(2, max_depth))
        self.queue = PivotQueue(max_pivots=max_pivots)
        self.min_attribution = min_attribution
        self.created: list[PivotCandidate] = []

    def admit(
        self,
        *,
        source_candidate: IdentityCandidate,
        evidence: list[EvidenceObservation],
        existing_identifiers: set[str],
        depth: int,
        source_profile_verified: bool,
    ) -> list[PivotCandidate]:
        candidates = extract_pivots(
            source_candidate=source_candidate,
            evidence=evidence,
            existing_identifiers=existing_identifiers,
            depth=depth,
            max_depth=self.max_depth,
            max_pivots=self.queue.max_pivots,
            min_attribution=self.min_attribution,
            source_profile_verified=source_profile_verified,
        )
        admitted: list[PivotCandidate] = []
        for pivot in candidates:
            if self.queue.enqueue(pivot):
                admitted.append(pivot)
                self.created.append(pivot)
        return admitted

    def pop(self) -> PivotCandidate | None:
        ordered = self.queue.ordered()
        if not ordered:
            return None
        pivot = ordered[0]
        pivot.status = "processed"
        return pivot

    def pending(self) -> list[PivotCandidate]:
        return self.queue.ordered()
