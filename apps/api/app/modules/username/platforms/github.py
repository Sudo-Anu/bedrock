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

API_HOST = "api.github.com"
WEB_HOST = "github.com"
ALLOWED_HOSTS = {API_HOST, WEB_HOST}


class GitHubPlatformAdapter:
    name = "github"
    supported_hosts = {API_HOST, WEB_HOST}
    supports_handle_lookup = True
    parser_version = "1"

    def is_configured(self, settings: Any) -> bool:
        return True

    def _user_url(self, handle: str) -> str:
        return f"https://api.github.com/users/{quote(handle, safe='')}"

    def _error_observation(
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
            "skipped": "indeterminate",
        }.get(status, "indeterminate")
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=handle,
            display_name=None,
            bio=None,
            profile_url=f"https://github.com/{handle}" if handle else None,
            existence_state=state,  # type: ignore[arg-type]
            http_status=http_status,
            source_url=f"https://github.com/{handle}" if handle else url,
            cache_hit=cache_hit,
            retries=retries,
            warning=error_code,
            metadata={"error_code": error_code},
        )

    async def lookup_handle(
        self, handle: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        url = self._user_url(handle)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Bedrock-OSINT/0.1",
        }
        token = str(getattr(context.settings, "github_token", "") or "")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        result = await safe_fetch(
            context,
            source="github_profile",
            cache_key=build_cache_key(
                kind="profile",
                name=self.name,
                key_value=handle.casefold(),
                options={"api": "users"},
                version=self.parser_version,
            ),
            url=url,
            config=config,
            headers=headers,
            expect="json",
            allowed_hosts=ALLOWED_HOSTS,
            timeout=config.request_timeout_seconds,
        )
        if result.status != "ok":
            return self._error_observation(
                handle=handle,
                url=url,
                status=result.status,
                http_status=result.http_status,
                error_code=result.error_code,
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        payload = result.data
        if not isinstance(payload, dict) or not isinstance(payload.get("login"), str):
            return self._error_observation(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="malformed_profile",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        login = str(payload["login"])
        if login.casefold() != handle.casefold():
            return self._error_observation(
                handle=handle,
                url=url,
                status="invalid_result",
                http_status=result.http_status,
                error_code="handle_mismatch",
                cache_hit=result.cache_hit,
                retries=result.retries,
            )
        website, links = normalize_profile_links(
            website=payload.get("blog"),
            platform=self.name,
            handle=login,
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
        profile_url = str(payload.get("html_url") or f"https://github.com/{login}")
        fields = {
            "login": login,
            "name": payload.get("name"),
            "bio": payload.get("bio"),
            "company": payload.get("company"),
            "location": payload.get("location"),
            "blog": website,
            "avatar_url": payload.get("avatar_url"),
            "public_repos": payload.get("public_repos"),
            "followers": payload.get("followers"),
            "created_at": payload.get("created_at"),
            "updated_at": payload.get("updated_at"),
            "twitter_username": twitter,
        }
        return ProfileObservation(
            platform=self.name,
            name=self.name,
            handle=login,
            display_name=payload.get("name") if isinstance(payload.get("name"), str) else None,
            bio=bounded_excerpt(payload.get("bio"), 500),
            profile_url=profile_url,
            account_id=str(payload.get("id")) if payload.get("id") is not None else None,
            avatar_url=payload.get("avatar_url") if isinstance(payload.get("avatar_url"), str) else None,
            website=website,
            organization=payload.get("company")
            if isinstance(payload.get("company"), str)
            else None,
            location=payload.get("location") if isinstance(payload.get("location"), str) else None,
            links=links,
            public_fields=fields,
            existence_state="confirmed",
            existence_confidence=1.0,
            http_status=result.http_status,
            source_url=profile_url,
            source_family="github",
            excerpt=bounded_excerpt(payload.get("bio"), 240),
            cache_hit=result.cache_hit,
            retries=result.retries,
            metadata={
                "account_id": fields.get("id"),
                "created_at": fields.get("created_at"),
                "updated_at": fields.get("updated_at"),
                "repos": fields.get("public_repos"),
            },
        )

    async def resolve_public_profile(
        self, url: str, *, context: Any, config: IdentityDiscoveryConfig
    ) -> ProfileObservation:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host not in self.supported_hosts:
            return self._error_observation(
                handle=None, url=url, status="invalid_result", error_code="unsupported_host"
            )
        segments = [segment for segment in parsed.path.split("/") if segment]
        if not segments:
            return self._error_observation(
                handle=None, url=url, status="invalid_result", error_code="missing_handle"
            )
        handle = segments[0]
        observation = await self.lookup_handle(handle, context=context, config=config)
        if not observation.profile_url:
            observation.profile_url = url
        return observation
