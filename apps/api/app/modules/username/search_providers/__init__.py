from __future__ import annotations

from app.modules.username.search_providers.adapters.brave import BraveSearchProvider
from app.modules.username.search_providers.adapters.google_cse import GoogleCseSearchProvider
from app.modules.username.search_providers.base import SearchHit, SearchProvider, SearchResponse


class SearchProviderRegistry:
    def __init__(self, providers: list[SearchProvider] | None = None) -> None:
        self._providers = list(providers) if providers is not None else []

    def register(self, provider: SearchProvider) -> None:
        self._providers.append(provider)

    def all(self) -> list[SearchProvider]:
        return list(self._providers)

    def configured(self, settings) -> list[SearchProvider]:
        return [provider for provider in self._providers if provider.is_configured(settings)]

    def unconfigured(self, settings) -> list[SearchProvider]:
        return [provider for provider in self._providers if not provider.is_configured(settings)]

    def get(self, name: str) -> SearchProvider | None:
        return next((provider for provider in self._providers if provider.name == name), None)


def build_default_search_providers(settings) -> SearchProviderRegistry:
    enabled = list(getattr(settings, "identity_search_providers", ["brave", "google_cse"]) or [])
    registry = SearchProviderRegistry()
    available = {
        "brave": BraveSearchProvider(),
        "google_cse": GoogleCseSearchProvider(),
    }
    for name in enabled:
        provider = available.get(name)
        if provider is not None:
            registry.register(provider)
    return registry


__all__ = [
    "BraveSearchProvider",
    "GoogleCseSearchProvider",
    "SearchHit",
    "SearchProvider",
    "SearchProviderRegistry",
    "SearchResponse",
    "build_default_search_providers",
]
