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

API_HOST = "api.stackexchange.com"
ALLOWED_HOSTS = {API_HOST}


class StackOverflowPlatformAdapter:
    name = "stackoverflow"
    supported_hosts = {
        API_HOST,
        "stackoverflow.com",
        "www.stackoverflow.com",
    }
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
            profile_url=None,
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
        url = "https://api.stackexchange.com/2.3/users"
        result = await safe_fetch(
            context,
            source="stackoverflow_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"site": "stackoverflow"},
                version=self.parser_version,
            ),
            url=url,
            config=config,
            headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
            params={"inname": handle, "site": "stackoverflow", "filter": "default"},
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
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return self._error(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="malformed_profile",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        match = None
        for item in items:
            if not isinstance(item, dict):
                continue
            display_name = str(item.get("display_name") or "").casefold()
            link = str(item.get("link") or "")
            slug_match = f"/users/{item.get('user_id')}/" in link and handle.casefold() in link.casefold()
            if display_name == handle.casefold() or slug_match:
                match = item
                break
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
        display_name = str(match.get("display_name") or handle)
        website, links = normalize_profile_links(
            website=match.get("website_url"),
            platform=self.name,
            handle=display_name,
        )
        profile_url = str(match.get("link") or f"https://stackoverflow.com/users/{match.get('user_id')}")
        fields = {
            "user_id": match.get("user_id"),
            "display_name": display_name,
            "link": profile_url,
            "location": match.get("location"),
            "website_url": website,
            "profile_image": match.get("profile_image"),
            "reputation": match.get("reputation"),
            "creation_date": match.get("creation_date"),
            "last_access_date": match.get("last_access_date"),
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=display_name,
            display_name=display_name,
            bio=bounded_excerpt(match.get("about_me"), 500),
            profile_url=profile_url,
            account_id=str(match.get("user_id")) if match.get("user_id") is not None else None,
            avatar_url=match.get("profile_image")
            if isinstance(match.get("profile_image"), str)
            else None,
            website=website,
            organization=None,
            location=match.get("location") if isinstance(match.get("location"), str) else None,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="stackoverflow",
            excerpt=bounded_excerpt(match.get("about_me"), 240),
            cache_hit=result.cache_hit,
            retries=result.retries,
            metadata={"creation_date": match.get("creation_date")},
        )

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host not in {"stackoverflow.com", "www.stackoverflow.com"}:
            return self._error(handle=None, url=url, status="invalid_result", error_code="unsupported_host")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if len(segments) >= 3 and segments[0] == "users":
            # Stack Overflow profile URLs contain /users/{id}/{slug}; resolve via API by id.
            user_id = segments[1]
            api_url = f"https://api.stackexchange.com/2.3/users/{quote(user_id, safe='')}"
            result = await safe_fetch(
                context,
                source="stackoverflow_profile",
                cache_key=build_cache_key(
                    kind="profile",
                    name=self.name,
                    key_value=f"id:{user_id}",
                    options={"site": "stackoverflow"},
                    version=self.parser_version,
                ),
                url=api_url,
                config=config,
                headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
                params={"site": "stackoverflow", "filter": "default"},
                expect="json",
                allowed_hosts=ALLOWED_HOSTS,
                timeout=config.request_timeout_seconds,
            )
            if result.status != "ok":
                return self._error(
                    handle=None,
                    url=url,
                    status=result.status,
                    http_status=result.http_status,
                    error_code=result.error_code,
                    cache_hit=result.cache_hit,
                    retries=result.retries,
                )
            payload = result.data
            items = payload.get("items") if isinstance(payload, dict) else None
            if not isinstance(items, list) or not items:
                return self._error(
                    handle=None,
                    url=url,
                    status="not_found",
                    http_status=result.http_status,
                    error_code="not_found",
                )
            match = items[0] if isinstance(items[0], dict) else {}
            display_name = str(match.get("display_name") or segments[-1])
            profile_url = str(match.get("link") or url)
            website, links = normalize_profile_links(
                website=match.get("website_url"), platform=self.name, handle=display_name
            )
            fields = {
                "user_id": match.get("user_id"),
                "display_name": display_name,
                "link": profile_url,
                "location": match.get("location"),
                "website_url": website,
                "profile_image": match.get("profile_image"),
                "reputation": match.get("reputation"),
                "creation_date": match.get("creation_date"),
            }
            return ProfileObservation(
                platform=self.name,
                name=self.name,
                handle=display_name,
                display_name=display_name,
                bio=bounded_excerpt(match.get("about_me"), 500),
                profile_url=profile_url,
                account_id=str(match.get("user_id")) if match.get("user_id") is not None else None,
                avatar_url=match.get("profile_image")
                if isinstance(match.get("profile_image"), str)
                else None,
                website=website,
                location=match.get("location") if isinstance(match.get("location"), str) else None,
                links=links,
                public_fields=fields,
                existence_state="confirmed",
                existence_confidence=1.0,
                http_status=result.http_status,
                source_url=profile_url,
                source_family="stackoverflow",
                excerpt=bounded_excerpt(match.get("about_me"), 240),
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        # /users/{id}/{slug} only supported; plain username URL not reliable for Stack Overflow.
        return self._error(
            handle=None, url=url, status="invalid_result", error_code="unsupported_profile_url"
        )
