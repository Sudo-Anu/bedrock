from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.services.cache import InMemoryCache
from app.services.rate_limiter import SourceRateLimiter


@dataclass
class ExecutionContext:
    investigation_id: str
    settings: Settings
    http: httpx.AsyncClient | None = None
    cache: InMemoryCache = field(default_factory=InMemoryCache)
    rate_limiter: SourceRateLimiter = field(default_factory=SourceRateLimiter)
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def cancel(self) -> None:
        self.cancel_event.set()

    async def wait_cancelled(self) -> None:
        await self.cancel_event.wait()

    @property
    def logger(self):
        return get_logger(f"orchestrator.{self.investigation_id[:8]}")
