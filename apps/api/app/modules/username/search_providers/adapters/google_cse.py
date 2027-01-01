from __future__ import annotations

from typing import Any

from app.modules.username.config import IdentityDiscoveryConfig
from app.modules.username.net import build_cache_key, safe_fetch
from app.modules.username.search_providers.base import SearchHit, SearchResponse

GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"
GOOGLE_ALLOWED_HOSTS = {"www.googleapis.com"}


class GoogleCseSearchProvider:
    """Google Programmable Search (Custom Search JSON API) adapter."""

    name = "google_cse"
    supports_operators = True
    version = "1"

    def __init__(
        self,
        api_key: str | None = None,
        engine_id: str | None = None,
    ) -> None:
        self._api_key_override = api_key
        self._engine_id_override = engine_id

    def _api_key(self, settings: Any) -> str:
        if self._api_key_override is not None:
            return self._api_key_override
        return str(getattr(settings, "identity_google_search_api_key", "") or "")

    def _engine_id(self, settings: Any) -> str:
        if self._engine_id_override is not None:
            return self._engine_id_override
        return str(getattr(settings, "identity_google_search_engine_id", "") or "")

    def is_configured(self, settings: Any) -> bool:
        return bool(self._api_key(settings) and self._engine_id(settings))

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
        engine_id = self._engine_id(context.settings)
        if not api_key or not engine_id:
            return SearchResponse(
                provider=self.name, status="unconfigured", error_code="missing_credentials"
            )
        if context.is_cancelled:
            return SearchResponse(provider=self.name, status="skipped", error_code="cancelled")
        params: dict[str, Any] = {
            "key": api_key,
            "cx": engine_id,
            "q": query,
            "num": max(1, min(10, limit)),
        }
        if language:
            params["hl"] = language
        if region:
            params["gl"] = region
        result = await safe_fetch(
            context,
            source="google_cse",
            cache_key=build_cache_key(
                kind="search",
                name=self.name,
                key_value=query,
                options={"limit": limit, "language": language, "region": region},
                version=self.version,
            ),
            url=GOOGLE_CSE_URL,
            config=config,
            headers={"Accept": "application/json", "User-Agent": "Bedrock-OSINT/0.1"},
            params=params,
            expect="json",
            allowed_hosts=GOOGLE_ALLOWED_HOSTS,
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
        entries = payload.get("items") if isinstance(payload.get("items"), list) else []
        hits: list[SearchHit] = []
        for index, entry in enumerate(entries[:limit]):
            if not isinstance(entry, dict):
                continue
            url = entry.get("link")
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
                    snippet=entry.get("snippet")
                    if isinstance(entry.get("snippet"), str)
                    else None,
                    rank=index + 1,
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
