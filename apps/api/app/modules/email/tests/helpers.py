from __future__ import annotations

from typing import Callable

import httpx

from app.core.config import Settings
from app.modules.base import ModuleInput
from app.orchestrator.execution_context import ExecutionContext

TEST_EMAIL = "analyst@example.com"


def make_settings(**overrides) -> Settings:
    defaults = {
        "database_path": ":memory:",
        "seed_demo_data": False,
        "module_timeout_seconds": 5,
        "email_http_timeout_seconds": 2,
        "email_max_retries": 0,
        "email_retry_base_seconds": 0.0,
        "email_cache_ttl_seconds": 3600,
        "email_gravatar_min_interval": 0.0,
        "email_github_min_interval": 0.0,
        "email_pgp_min_interval": 0.0,
        "email_breach_min_interval": 0.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


async def run_module(
    module,
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    value: str = TEST_EMAIL,
    options: dict | None = None,
    settings_kwargs: dict | None = None,
):
    """Run a module against a mocked HTTP transport and return (result, calls, context)."""
    settings = make_settings(**(settings_kwargs or {}))
    calls: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(recording_handler)) as client:
        context = ExecutionContext(
            investigation_id="test-investigation",
            settings=settings,
            http=client,
        )
        result = await module.run(
            ModuleInput(
                investigation_id="test-investigation",
                input_type="email",
                value=value,
                options=options or {},
            ),
            context,
        )
        return result, calls, context
