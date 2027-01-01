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

API_HOST = "gitlab.com"
ALLOWED_HOSTS = {API_HOST}


class GitLabPlatformAdapter:
    name = "gitlab"
    supported_hosts = {API_HOST}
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
            profile_url=f"https://gitlab.com/{handle}" if handle else None,
            existence_state=state,  # type: ignore[arg-type]
            http_status=http_status,
            source_url=f"https://gitlab.com/{handle}" if handle else url,
            cache_hit=cache_hit,
            retries=retries,
            warning=error_code,
            metadata={"error_code": error_code},
        )

    async def lookup_handle(
        self, handle: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        url = "https://gitlab.com/api/v4/users"
        result = await safe_fetch(
            context,
            source="gitlab_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"api": "users"},
                version=self.parser_version,
            ),
            url=url,
            config=config,
            headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
            params={"username": handle},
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
        if not isinstance(payload, list):
            return self._error(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="malformed_profile",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        match = next(
            (
                entry
                for entry in payload
                if isinstance(entry, dict)
                and str(entry.get("username") or "").casefold() == handle.casefold()
            ),
            None,
        )
        if match is None:
            return self._error(
                handle=handle,
                url=url,
                status="not_found",
                http_status=result.http_status,
                error_code="not_found",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        username = str(match.get("username"))
        website, links = normalize_profile_links(
            website=match.get("website_url"),
            platform=self.name,
            handle=username,
        )
        profile_url = str(match.get("web_url") or f"https://gitlab.com/{username}")
        fields = {
            "id": match.get("id"),
            "username": username,
            "name": match.get("name"),
            "bio": match.get("bio"),
            "organization": match.get("organization"),
            "location": match.get("location"),
            "website_url": website,
            "avatar_url": match.get("avatar_url"),
            "created_at": match.get("created_at"),
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=username,
            display_name=match.get("name") if isinstance(match.get("name"), str) else None,
            bio=bounded_excerpt(match.get("bio"), 500),
            profile_url=profile_url,
            account_id=str(match.get("id")) if match.get("id") is not None else None,
            avatar_url=match.get("avatar_url") if isinstance(match.get("avatar_url"), str) else None,
            website=website,
            organization=match.get("organization")
            if isinstance(match.get("organization"), str)
            else None,
            location=match.get("location") if isinstance(match.get("location"), str) else None,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="gitlab",
            excerpt=bounded_excerpt(match.get("bio"), 240),
            cache_hit=result.cache_hit,
            retries=result.retries,
            metadata={"created_at": fields.get("created_at")},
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
        handle = segments[0].lstrip("@")
        return await self.lookup_handle(handle, context=context, config=config)
