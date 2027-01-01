from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol
from urllib.parse import urlparse

from app.modules.username.schemas import ExistenceState
from app.modules.username.verification import existence_confidence

PARSER_VERSION = "1"


@dataclass
class ProfileObservation:
    platform: str
    name: str
    handle: str | None
    display_name: str | None
    bio: str | None
    profile_url: str | None
    account_id: str | None = None
    avatar_url: str | None = None
    website: str | None = None
    organization: str | None = None
    location: str | None = None
    links: list[dict[str, Any]] = field(default_factory=list)
    public_fields: dict[str, Any] = field(default_factory=dict)
    existence_state: ExistenceState = "indeterminate"
    existence_confidence: float | None = None
    http_status: int | None = None
    source_url: str | None = None
    source_family: str | None = None
    collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    parser_version: str = PARSER_VERSION
    extraction_method: str = "platform_api"
    excerpt: str | None = None
    cache_hit: bool = False
    retries: int = 0
    warning: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source_family is None:
            self.source_family = self.platform
        if self.source_url is None:
            self.source_url = self.profile_url
        if self.existence_confidence is None and self.existence_state in {
            "confirmed",
            "not_found",
            "indeterminate",
            "restricted",
            "invalid_result",
        }:
            self.existence_confidence = existence_confidence(self.existence_state)


class PlatformAdapter(Protocol):
    name: str
    supported_hosts: set[str]
    supports_handle_lookup: bool

    def is_configured(self, settings: Any) -> bool: ...

    async def lookup_handle(
        self, handle: str, *, context: Any, config: Any
    ) -> ProfileObservation: ...

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: Any
    ) -> ProfileObservation: ...


def safe_public_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        try:
            parsed = urlparse(cleaned)
        except ValueError:
            return None
        if parsed.hostname and parsed.username is None and parsed.password is None:
            return cleaned
        return None
    if "." in cleaned and " " not in cleaned:
        candidate = f"https://{cleaned}"
        try:
            parsed = urlparse(candidate)
        except ValueError:
            return None
        if parsed.hostname:
            return candidate
    return None


def normalize_profile_links(
    *,
    website: Any = None,
    extra: list[Any] | None = None,
    platform: str | None = None,
    handle: str | None = None,
) -> tuple[str | None, list[dict[str, Any]]]:
    links: list[dict[str, Any]] = []
    seen: set[str] = set()
    site = safe_public_url(website)
    if site:
        links.append({"url": site, "kind": "website", "label": "Public website"})
        seen.add(site.lower())
    for item in extra or []:
        if isinstance(item, str):
            url = safe_public_url(item)
            label = None
        elif isinstance(item, dict):
            url = safe_public_url(item.get("url"))
            label = item.get("label")
        else:
            continue
        if not url or url.lower() in seen:
            continue
        seen.add(url.lower())
        # Do not treat a link back to the same profile as a cross-link.
        if platform and handle and platform.lower() in url.lower() and handle.lower() in url.lower():
            continue
        links.append({"url": url, "kind": "public_link", "label": label})
    return site, links


def bounded_excerpt(value: Any, limit: int = 240) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    if not cleaned:
        return None
    return cleaned[:limit]
