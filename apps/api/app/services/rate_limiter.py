from __future__ import annotations

import asyncio
import time


class SourceRateLimiter:
    """Simple per-source minimum-interval limiter for module requests."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_call: dict[str, float] = {}

    async def acquire(self, source: str, min_interval_seconds: float = 0.0) -> None:
        if min_interval_seconds <= 0:
            return
        lock = self._locks.setdefault(source, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            elapsed = now - self._last_call.get(source, 0.0)
            if elapsed < min_interval_seconds:
                await asyncio.sleep(min_interval_seconds - elapsed)
            self._last_call[source] = time.monotonic()
