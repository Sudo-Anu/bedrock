from __future__ import annotations

import time
from typing import Any


class InMemoryCache:
    """Small TTL cache interface; MVP default is process-local."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._entries.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if expires_at < time.time():
            self._entries.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        self._entries[key] = (time.time() + ttl_seconds, value)
