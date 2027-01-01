from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlparse

from app.modules.username.config import IdentityDiscoveryConfig
from app.modules.username.net import build_cache_key, safe_fetch
from app.modules.username.platforms.base import (
    ProfileObservation,
    bounded_excerpt,
    normalize_profile_links,
)

ALLOWED_HOSTS = {"www.googleapis.com"}


class YouTubePlatformAdapter:
    """YouTube Data API adapter. Requires an API key; otherwise unconfigured."""

    name = "youtube"
    supported_hosts = ALLOWED_HOSTS
    supports_handle_lookup = True
    parser_version = "1"

    def _api_key(self, settings: Any) -> str:
        return str(getattr(settings, "identity_youtube_api_key", "") or "")

    def is_configured(self, settings: Any) -> bool:
        return bool(self._api_key(settings))

    def _error(
        self,
        *,
        handle: str | None,
        url: str,
        status: str,
        http_status: int | None = None,
        error_code: str | None = None,
    ) -> ProfileObservation:
        state = {
            "not_found": "not_found",
            "restricted": "restricted",
            "rate_limited": "rate_limited",
            "timeout": "timeout",
            "unavailable": "unavailable",
            "invalid_result": "invalid_result",
        }.get(status, "indeterminate")
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=handle,
            display_name=None,
            bio=None,
            profile_url=f"https://www.youtube.com/@{handle}" if handle else None,
            existence_state=state,  # type: ignore[arg-type]
            http_status=http_status,
            source_url=url,
            warning=error_code,
            metadata={"error_code": error_code},
        )

    async def lookup_handle(
        self, handle: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        api_key = self._api_key(context.settings)
        url = "https://www.googleapis.com/youtube/v3/channels"
        if not api_key:
            return self._error(
                handle=handle, url=url, status="unavailable", error_code="missing_api_key"
            )
        result = await safe_fetch(
            context,
            source="youtube_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"part": "snippet"},
                version=self.parser_version,
            ),
            url=url,
            config=config,
            headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
            params={"part": "snippet", "forHandle": f"@{handle.lstrip('@')}", "key": api_key},
            expect="json",
            allowed_hosts=ALLOWED_HOSTS,
            timeout=config.request_timeout_seconds,
        )
        if result.status != "ok":
            return self._error(
                handle=handle,
                url=url,
                status=result.status,
                http_status=result.http_status,
                error_code=result.error_code,
            )
        payload = result.data
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return self._error(
                handle=handle, url=url, status="invalid_result", error_code="malformed_profile"
            )
        if not items:
            return self._error(
                handle=handle,
                url=url,
                status="not_found",
                http_status=result.http_status,
                error_code="not_found",
            )
        item = items[0] if isinstance(items[0], dict) else {}
        snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
        channel_id = item.get("id")
        title = snippet.get("title") if isinstance(snippet.get("title"), str) else handle
        profile_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else None
        # A YouTube custom URL is a platform handle, not an external personal website.
        website = None
        links: list[dict[str, Any]] = []
        fields = {
            "channel_id": channel_id,
            "title": title,
            "description": snippet.get("description"),
            "custom_url": snippet.get("customUrl"),
            "country": snippet.get("country"),
            "published_at": snippet.get("publishedAt"),
            "thumbnail": (snippet.get("thumbnails") or {}).get("default", {}).get("url")
            if isinstance(snippet.get("thumbnails"), dict)
            else None,
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=snippet.get("customUrl", handle).lstrip("@") if isinstance(snippet.get("customUrl"), str) else handle,
            display_name=title,
            bio=bounded_excerpt(snippet.get("description"), 500),
            profile_url=profile_url,
            account_id=str(channel_id) if channel_id else None,
            avatar_url=fields.get("thumbnail"),
            website=website,
            organization=None,
            location=snippet.get("country") if isinstance(snippet.get("country"), str) else None,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="youtube",
            excerpt=bounded_excerpt(snippet.get("description"), 240),
        )

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host not in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            return self._error(handle=None, url=url, status="invalid_result", error_code="unsupported_host")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if segments and segments[0].startswith("@"):
            return await self.lookup_handle(segments[0].lstrip("@"), context=context, config=config)
        return self._error(handle=None, url=url, status="invalid_result", error_code="unsupported_profile_url")
