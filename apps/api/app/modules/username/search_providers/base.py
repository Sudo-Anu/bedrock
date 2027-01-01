from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass
class SearchHit:
    provider: str
    query_id: str
    query_text: str
    template_id: str
    title: str | None
    url: str
    snippet: str | None = None
    rank: int | None = None
    provider_timestamp: str | None = None
    collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    provider_status: str = "ok"
    warning: str | None = None


@dataclass
class SearchResponse:
    provider: str
    status: str
    hits: list[SearchHit] = field(default_factory=list)
    warning: str | None = None
    error_code: str | None = None
    http_status: int | None = None
    retries: int = 0
    cache_hit: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class SearchProvider(Protocol):
    name: str
    supports_operators: bool

    def is_configured(self, settings: Any) -> bool: ...

    async def search(
        self,
        query: str,
        *,
        limit: int,
        language: str | None = None,
        region: str | None = None,
        context: Any | None = None,
    ) -> SearchResponse: ...
