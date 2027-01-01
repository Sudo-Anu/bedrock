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

ALLOWED_HOSTS = {"dev.to"}


class DevToPlatformAdapter:
    name = "devto"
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
            profile_url=f"https://dev.to/{handle}" if handle else None,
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
        url = f"https://dev.to/api/users/by_username?url={quote(handle, safe='')}"
        result = await safe_fetch(
            context,
            source="devto_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"by_username": True},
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
        if not isinstance(payload, dict) or not isinstance(payload.get("username"), str):
            return self._error(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="malformed_profile",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        username = str(payload["username"])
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
        website, links = normalize_profile_links(
            website=payload.get("website_url"),
            platform=self.name,
            handle=username,
        )
        twitter = payload.get("twitter_username")
        if isinstance(twitter, str) and twitter.strip():
            links.append(
                {
                    "url": f"https://twitter.com/{twitter.strip().lstrip('@')}",
                    "kind": "public_link",
                    "label": "Twitter/X profile",
                }
            )
        github = payload.get("github_username")
        if isinstance(github, str) and github.strip():
            links.append(
                {
                    "url": f"https://github.com/{github.strip()}",
                    "kind": "public_link",
                    "label": "GitHub profile",
                }
            )
        profile_url = f"https://dev.to/{username}"
        fields = {
            "id": payload.get("id"),
            "username": username,
            "name": payload.get("name"),
            "summary": payload.get("summary"),
            "location": payload.get("location"),
            "website_url": website,
            "twitter_username": twitter,
            "github_username": github,
            "profile_image": payload.get("profile_image"),
            "joined_at": payload.get("joined_at"),
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=username,
            display_name=payload.get("name") if isinstance(payload.get("name"), str) else None,
            bio=bounded_excerpt(payload.get("summary"), 500),
            profile_url=profile_url,
            account_id=str(payload.get("id")) if payload.get("id") is not None else None,
            avatar_url=payload.get("profile_image")
            if isinstance(payload.get("profile_image"), str)
            else None,
            website=website,
            organization=None,
            location=payload.get("location") if isinstance(payload.get("location"), str) else None,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="devto",
            excerpt=bounded_excerpt(payload.get("summary"), 240),
            cache_hit=result.cache_hit,
            retries=result.retries,
            metadata={"joined_at": payload.get("joined_at")},
        )

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        parsed = urlparse(url)
        if (parsed.hostname or "").lower() not in self.supported_hosts:
            return self._error(handle=None, url=url, status="invalid_result", error_code="unsupported_host")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if not segments:
            return self._error(handle=None, url=url, status="invalid_result", error_code="missing_handle")
        return await self.lookup_handle(segments[0], context=context, config=config)
