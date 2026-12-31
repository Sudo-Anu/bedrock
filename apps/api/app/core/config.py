from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _csv(value: str, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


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
            seed_demo_data=os.getenv("SEED_DEMO_DATA", "true").lower() in {"1", "true", "yes"},
        )


settings = Settings.from_env()
