from __future__ import annotations

from typing import Any

from app.modules.username.config import IdentityDiscoveryConfig
from app.modules.username.net import build_cache_key, safe_fetch
from app.modules.username.search_providers.base import SearchHit, SearchResponse

BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
BRAVE_ALLOWED_HOSTS = {"api.search.brave.com"}


class BraveSearchProvider:
    """Brave Search API adapter using the documented web-search endpoint."""

    name = "brave"
    supports_operators = False
    version = "1"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key_override = api_key

    def _api_key(self, settings: Any) -> str:
        if self._api_key_override is not None:
            return self._api_key_override
        return str(getattr(settings, "identity_brave_search_api_key", "") or "")

    def is_configured(self, settings: Any) -> bool:
        return bool(self._api_key(settings))

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        language: str | None = None,
        region: str | None = None,
        context: Any | None = None,
    ) -> SearchResponse:
        if context is None:
            return SearchResponse(
                provider=self.name, status="unavailable", error_code="execution_context_missing"
            )
        config = IdentityDiscoveryConfig.from_settings(context.settings)
        api_key = self._api_key(context.settings)
        if not api_key:
            return SearchResponse(
                provider=self.name, status="unconfigured", error_code="missing_api_key"
            )
        if context.is_cancelled:
            return SearchResponse(provider=self.name, status="skipped", error_code="cancelled")
        params: dict[str, Any] = {"q": query, "count": max(1, min(20, limit))}
        if language:
            params["search_lang"] = language
        if region:
            params["country"] = region
        result = await safe_fetch(
            context,
            source="brave_search",
            cache_key=build_cache_key(
                kind="search",
                name=self.name,
                key_value=query,
                options={"limit": limit, "language": language, "region": region},
                version=self.version,
            ),
            url=BRAVE_SEARCH_URL,
            config=config,
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": api_key,
                "User-Agent": "Bedrock-OSINT/0.1",
            },
            params=params,
            expect="json",
            allowed_hosts=BRAVE_ALLOWED_HOSTS,
            timeout=config.request_timeout_seconds,
        )
        if result.status != "ok":
            return SearchResponse(
                provider=self.name,
                status=result.status,
                warning=result.error_code,
                error_code=result.error_code,
                http_status=result.http_status,
                retries=result.retries,
                cache_hit=result.cache_hit,
            )
        payload = result.data
        if not isinstance(payload, dict):
            return SearchResponse(
                provider=self.name,
                status="invalid_result",
                error_code="malformed_provider_response",
                http_status=result.http_status,
                cache_hit=result.cache_hit,
            )
        web = payload.get("web") if isinstance(payload.get("web"), dict) else {}
        entries = web.get("results") if isinstance(web.get("results"), list) else []
        hits: list[SearchHit] = []
        for index, entry in enumerate(entries[:limit]):
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            hits.append(
                SearchHit(
                    provider=self.name,
                    query_id="",
                    query_text=query,
                    template_id="",
                    title=entry.get("title") if isinstance(entry.get("title"), str) else None,
                    url=url.strip(),
                    snippet=entry.get("description")
                    if isinstance(entry.get("description"), str)
                    else None,
                    rank=index + 1,
                    provider_timestamp=entry.get("age") if isinstance(entry.get("age"), str) else None,
                )
            )
        return SearchResponse(
            provider=self.name,
            status="ok" if hits else "no_results",
            hits=hits,
            http_status=result.http_status,
            retries=result.retries,
            cache_hit=result.cache_hit,
        )
