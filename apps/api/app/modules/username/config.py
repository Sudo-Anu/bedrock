from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _int(value: Any, default: int, minimum: int = 0, maximum: int = 100000) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _float(value: Any, default: float, minimum: float = 0.0, maximum: float = 1000.0) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


@dataclass(frozen=True)
class IdentityDiscoveryConfig:
    enabled: bool = True
    search_engine_enabled: bool = True
    platform_lookup_enabled: bool = True
    variant_mode: str = "auto"
    max_variants_per_seed: int = 12
    max_queries_per_investigation: int = 40
    max_results_per_query: int = 10
    max_profile_fetches: int = 30
    max_pivot_depth: int = 2
    max_pivots_per_investigation: int = 10
    pivot_min_attribution: float = 0.70
    request_timeout_seconds: float = 12.0
    max_response_bytes: int = 2_000_000
    global_concurrency: int = 4
    provider_concurrency: int = 1
    cache_ttl_seconds: int = 86400
    low_uniqueness_min_corrobations: int = 2
    provider_min_interval: float = 0.0
    max_provider_retries: int = 2
    max_redirects: int = 3
    max_handle_length: int = 128
    max_name_length: int = 256
    enabled_platforms: tuple[str, ...] = (
        "github",
        "gitlab",
        "reddit",
        "stackoverflow",
        "devto",
        "youtube",
    )
    search_providers: tuple[str, ...] = ("brave", "google_cse")
    search_language: str | None = None
    search_region: str | None = None
    brave_search_api_key: str = ""
    google_search_api_key: str = ""
    google_search_engine_id: str = ""
    youtube_api_key: str = ""

    @classmethod
    def from_settings(cls, settings: Any) -> "IdentityDiscoveryConfig":
        return cls(
            enabled=bool(getattr(settings, "identity_discovery_enabled", True)),
            search_engine_enabled=bool(getattr(settings, "identity_search_engine_enabled", True)),
            platform_lookup_enabled=bool(getattr(settings, "identity_platform_lookup_enabled", True)),
            variant_mode=str(getattr(settings, "identity_variant_mode", "auto") or "auto").lower(),
            max_variants_per_seed=_int(getattr(settings, "identity_max_variants_per_seed", 12), 12, 0, 100),
            max_queries_per_investigation=_int(
                getattr(settings, "identity_max_queries_per_investigation", 40), 40, 0, 500
            ),
            max_results_per_query=_int(
                getattr(settings, "identity_max_results_per_query", 10), 10, 1, 50
            ),
            max_profile_fetches=_int(getattr(settings, "identity_max_profile_fetches", 30), 30, 0, 200),
            max_pivot_depth=_int(getattr(settings, "identity_max_pivot_depth", 2), 2, 0, 2),
            max_pivots_per_investigation=_int(
                getattr(settings, "identity_max_pivots_per_investigation", 10), 10, 0, 100
            ),
            pivot_min_attribution=_float(
                getattr(settings, "identity_pivot_min_attribution", 0.70), 0.70, 0.0, 1.0
            ),
            request_timeout_seconds=_float(
                getattr(settings, "identity_request_timeout_seconds", 12.0), 12.0, 0.1, 120.0
            ),
            max_response_bytes=_int(
                getattr(settings, "identity_max_response_bytes", 2_000_000), 2_000_000, 1024, 50_000_000
            ),
            global_concurrency=_int(getattr(settings, "identity_global_concurrency", 4), 4, 1, 32),
            provider_concurrency=_int(getattr(settings, "identity_provider_concurrency", 1), 1, 1, 16),
            cache_ttl_seconds=_int(getattr(settings, "identity_cache_ttl_seconds", 86400), 86400, 0, 604800),
            low_uniqueness_min_corrobations=_int(
                getattr(settings, "identity_low_uniqueness_min_corrobations", 2), 2, 1, 10
            ),
            provider_min_interval=_float(
                getattr(settings, "identity_provider_min_interval", 0.0), 0.0, 0.0, 60.0
            ),
            max_provider_retries=_int(getattr(settings, "identity_max_provider_retries", 2), 2, 0, 5),
            max_redirects=_int(getattr(settings, "identity_max_redirects", 3), 3, 0, 5),
            max_handle_length=_int(getattr(settings, "identity_max_handle_length", 128), 128, 2, 512),
            max_name_length=_int(getattr(settings, "identity_max_name_length", 256), 256, 2, 1024),
            enabled_platforms=tuple(
                getattr(
                    settings,
                    "identity_enabled_platforms",
                    ["github", "gitlab", "reddit", "stackoverflow", "devto", "youtube"],
                )
                or []
            ),
            search_providers=tuple(
                getattr(settings, "identity_search_providers", ["brave", "google_cse"]) or []
            ),
            search_language=getattr(settings, "identity_search_language", None) or None,
            search_region=getattr(settings, "identity_search_region", None) or None,
            brave_search_api_key=str(getattr(settings, "identity_brave_search_api_key", "") or ""),
            google_search_api_key=str(getattr(settings, "identity_google_search_api_key", "") or ""),
            google_search_engine_id=str(getattr(settings, "identity_google_search_engine_id", "") or ""),
            youtube_api_key=str(getattr(settings, "identity_youtube_api_key", "") or ""),
        )
