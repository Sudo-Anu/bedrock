from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _csv(value: str, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    app_name: str = "Automated OSINT API"
    api_prefix: str = "/api/v1"
    database_path: Path = field(default_factory=lambda: Path("data/osint.db"))
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    module_timeout_seconds: float = 15.0
    max_concurrent_modules: int = 4
    max_concurrent_investigations: int = 2
    seed_demo_data: bool = True

    # Email Intelligence Module configuration (email.md §10)
    email_module_enabled: bool = True
    email_gravatar_enabled: bool = True
    email_github_enabled: bool = True
    email_pgp_enabled: bool = True
    email_breach_metadata_enabled: bool = False
    github_token: str = ""
    breach_provider_api_key: str = ""
    breach_provider_url: str = ""
    email_http_timeout_seconds: float = 8.0
    email_max_retries: int = 2
    email_retry_base_seconds: float = 0.5
    email_cache_ttl_seconds: int = 3600
    email_max_response_bytes: int = 1_000_000
    email_gravatar_min_interval: float = 0.5
    email_github_min_interval: float = 1.0
    email_pgp_min_interval: float = 0.5
    email_breach_min_interval: float = 1.0
    email_gravatar_base_url: str = "https://www.gravatar.com"
    email_github_api_base_url: str = "https://api.github.com"
    email_pgp_keyserver_url: str = "https://keys.openpgp.org"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", "Automated OSINT API"),
            api_prefix=os.getenv("API_PREFIX", "/api/v1"),
            database_path=Path(os.getenv("DATABASE_PATH", "data/osint.db")),
            cors_origins=_csv(
                os.getenv("CORS_ORIGINS", ""),
                ["http://localhost:5173", "http://127.0.0.1:5173"],
            ),
            module_timeout_seconds=float(os.getenv("MODULE_TIMEOUT_SECONDS", "15")),
            max_concurrent_modules=int(os.getenv("MAX_CONCURRENT_MODULES", "4")),
            max_concurrent_investigations=int(os.getenv("MAX_CONCURRENT_INVESTIGATIONS", "2")),
            seed_demo_data=_bool(os.getenv("SEED_DEMO_DATA"), True),
            email_module_enabled=_bool(os.getenv("EMAIL_MODULE_ENABLED"), True),
            email_gravatar_enabled=_bool(os.getenv("EMAIL_GRAVATAR_ENABLED"), True),
            email_github_enabled=_bool(os.getenv("EMAIL_GITHUB_ENABLED"), True),
            email_pgp_enabled=_bool(os.getenv("EMAIL_PGP_ENABLED"), True),
            email_breach_metadata_enabled=_bool(os.getenv("EMAIL_BREACH_METADATA_ENABLED"), False),
            github_token=os.getenv("GITHUB_TOKEN", ""),
            breach_provider_api_key=os.getenv("BREACH_PROVIDER_API_KEY", ""),
            breach_provider_url=os.getenv("BREACH_PROVIDER_URL", ""),
            email_http_timeout_seconds=float(os.getenv("EMAIL_HTTP_TIMEOUT_SECONDS", "8")),
            email_max_retries=int(os.getenv("EMAIL_MAX_RETRIES", "2")),
            email_retry_base_seconds=float(os.getenv("EMAIL_RETRY_BASE_SECONDS", "0.5")),
            email_cache_ttl_seconds=int(os.getenv("EMAIL_CACHE_TTL_SECONDS", "3600")),
            email_max_response_bytes=int(os.getenv("EMAIL_MAX_RESPONSE_BYTES", "1000000")),
            email_gravatar_min_interval=float(os.getenv("EMAIL_GRAVATAR_MIN_INTERVAL", "0.5")),
            email_github_min_interval=float(os.getenv("EMAIL_GITHUB_MIN_INTERVAL", "1.0")),
            email_pgp_min_interval=float(os.getenv("EMAIL_PGP_MIN_INTERVAL", "0.5")),
            email_breach_min_interval=float(os.getenv("EMAIL_BREACH_MIN_INTERVAL", "1.0")),
            email_gravatar_base_url=os.getenv("EMAIL_GRAVATAR_BASE_URL", "https://www.gravatar.com"),
            email_github_api_base_url=os.getenv("EMAIL_GITHUB_API_BASE_URL", "https://api.github.com"),
            email_pgp_keyserver_url=os.getenv("EMAIL_PGP_KEYSERVER_URL", "https://keys.openpgp.org"),
        )


settings = Settings.from_env()
