from __future__ import annotations

from app.modules.username.platforms.base import PlatformAdapter, ProfileObservation
from app.modules.username.platforms.devto import DevToPlatformAdapter
from app.modules.username.platforms.github import GitHubPlatformAdapter
from app.modules.username.platforms.gitlab import GitLabPlatformAdapter
from app.modules.username.platforms.reddit import RedditPlatformAdapter
from app.modules.username.platforms.stackoverflow import StackOverflowPlatformAdapter
from app.modules.username.platforms.youtube import YouTubePlatformAdapter


class PlatformRegistry:
    def __init__(self, adapters: list[PlatformAdapter] | None = None) -> None:
        self._adapters = list(adapters) if adapters is not None else []

    def register(self, adapter: PlatformAdapter) -> None:
        self._adapters.append(adapter)

    def all(self) -> list[PlatformAdapter]:
        return list(self._adapters)

    def enabled(self, settings) -> list[PlatformAdapter]:
        configured_names = set(getattr(settings, "identity_enabled_platforms", []) or [])
        return [
            adapter
            for adapter in self._adapters
            if adapter.name in configured_names and adapter.is_configured(settings)
        ]

    def for_url(self, url: str, adapters: list[PlatformAdapter]) -> PlatformAdapter | None:
        from urllib.parse import urlparse

        try:
            host = (urlparse(url).hostname or "").lower()
        except ValueError:
            return None
        return next((adapter for adapter in adapters if host in adapter.supported_hosts), None)

    def get(self, name: str) -> PlatformAdapter | None:
        return next((adapter for adapter in self._adapters if adapter.name == name), None)


def build_default_platform_registry(settings) -> PlatformRegistry:
    enabled_names = list(
        getattr(
            settings,
            "identity_enabled_platforms",
            ["github", "gitlab", "reddit", "stackoverflow", "devto", "youtube"],
        )
        or []
    )
    available = {
        "github": GitHubPlatformAdapter(),
        "gitlab": GitLabPlatformAdapter(),
        "reddit": RedditPlatformAdapter(),
        "stackoverflow": StackOverflowPlatformAdapter(),
        "devto": DevToPlatformAdapter(),
        "youtube": YouTubePlatformAdapter(),
    }
    registry = PlatformRegistry()
    for name in enabled_names:
        adapter = available.get(name)
        if adapter is not None:
            registry.register(adapter)
    return registry


__all__ = [
    "DevToPlatformAdapter",
    "GitHubPlatformAdapter",
    "GitLabPlatformAdapter",
    "PlatformAdapter",
    "PlatformRegistry",
    "ProfileObservation",
    "RedditPlatformAdapter",
    "StackOverflowPlatformAdapter",
    "YouTubePlatformAdapter",
    "build_default_platform_registry",
]
