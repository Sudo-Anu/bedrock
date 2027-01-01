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

ALLOWED_HOSTS = {"www.reddit.com", "reddit.com"}


class RedditPlatformAdapter:
    name = "reddit"
    supported_hosts = ALLOWED_HOSTS
    supports_handle_lookup = True
    parser_version = "1"

    def is_configured(self, settings: Any) -> bool:
        return True

    def _error(
        self,
        *,
        handle: str | None,
        url: str,
        status: str,
        http_status: int | None = None,
        error_code: str | None = None,
        cache_hit: bool = False,
        retries: int = 0,
    ) -> ProfileObservation:
        state = {
            "not_found": "not_found",
            "restricted": "restricted",
            "rate_limited": "rate_limited",
            "timeout": "timeout",
            "unavailable": "unavailable",
            "invalid_result": "invalid_result",
            "failed": "invalid_result",
        }.get(status, "indeterminate")
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=handle,
            display_name=None,
            bio=None,
            profile_url=f"https://www.reddit.com/user/{handle}" if handle else None,
            existence_state=state,  # type: ignore[arg-type]
            http_status=http_status,
            source_url=url,
            cache_hit=cache_hit,
            retries=retries,
            warning=error_code,
            metadata={"error_code": error_code},
        )

    async def lookup_handle(
        self, handle: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        url = f"https://www.reddit.com/user/{quote(handle, safe='')}/about.json"
        result = await safe_fetch(
            context,
            source="reddit_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"about": True},
                version=self.parser_version,
            ),
            url=url,
            config=config,
            headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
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
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        payload = result.data
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get("name"), str):
            return self._error(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="malformed_profile",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        username = str(data["name"])
        if username.casefold() != handle.casefold():
            return self._error(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="handle_mismatch",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        profile_url = f"https://www.reddit.com/user/{username}"
        bio = data.get("public_description") or data.get("description")
        links: list[dict[str, Any]] = []
        if isinstance(data.get("url"), str) and data.get("url").strip():
            normalized, links = normalize_profile_links(
                website=data.get("url"), platform=self.name, handle=username
            )
        else:
            normalized = None
        fields = {
            "name": username,
            "id": data.get("id"),
            "title": data.get("title") or data.get("subreddit", {}).get("title")
            if isinstance(data.get("subreddit"), dict)
            else data.get("title"),
            "bio": bio,
            "icon_img": data.get("icon_img"),
            "created_utc": data.get("created_utc"),
            "link_karma": data.get("link_karma"),
            "comment_karma": data.get("comment_karma"),
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=username,
            display_name=(
                str(data.get("subreddit", {}).get("title"))
                if isinstance(data.get("subreddit"), dict) and data.get("subreddit", {}).get("title")
                else username
            ),
            bio=bounded_excerpt(bio, 500),
            profile_url=profile_url,
            account_id=str(data.get("id")) if data.get("id") else None,
            avatar_url=data.get("icon_img") if isinstance(data.get("icon_img"), str) else None,
            website=normalized,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="reddit",
            excerpt=bounded_excerpt(bio, 240),
            cache_hit=result.cache_hit,
            retries=result.retries,
            metadata={"created_utc": data.get("created_utc")},
        )

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        parsed = urlparse(url)
        if (parsed.hostname or "").lower() not in self.supported_hosts:
            return self._error(handle=None, url=url, status="invalid_result", error_code="unsupported_host")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if len(segments) >= 2 and segments[0].lower() == "user":
            handle = segments[1]
        elif len(segments) >= 1 and segments[0].lower() not in {"r", "u"}:
            handle = segments[0]
        elif len(segments) >= 2 and segments[0].lower() == "u":
            handle = segments[1]
        else:
            return self._error(handle=None, url=url, status="invalid_result", error_code="missing_handle")
        return await self.lookup_handle(handle, context=context, config=config)
