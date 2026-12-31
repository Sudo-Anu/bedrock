from __future__ import annotations

import asyncio
import hashlib

import httpx

from app.core.config import Settings
from app.modules.base import ModuleInput
from app.modules.email.resolvers.gravatar import GravatarModule
from app.modules.email.tests.helpers import TEST_EMAIL, run_module, make_settings
from app.orchestrator.execution_context import ExecutionContext

PROFILE = {
    "entry": [
        {
            "profileUrl": "https://gravatar.com/analyst_ghost",
            "preferredUsername": "analyst_ghost",
            "displayName": "Analyst Ghost",
            "thumbnailUrl": "https://secure.gravatar.com/avatar/abc",
            "accounts": [
                {
                    "shortname": "github",
                    "url": "https://github.com/analyst_ghost",
                    "username": "analyst_ghost",
                }
            ],
        }
    ]
}


def test_gravatar_completed_uses_md5_profile_endpoint():
    result, calls, _ = asyncio.run(
        run_module(GravatarModule(), lambda request: httpx.Response(200, json=PROFILE))
    )
    assert result.status == "completed"
    assert result.module == "gravatar"
    assert result.error_code is None
    assert len(calls) == 1
    expected_hash = hashlib.md5(TEST_EMAIL.encode()).hexdigest()
    assert calls[0].url.path == f"/{expected_hash}.json"
    types = {item.evidence_type for item in result.evidence}
    assert {"public_profile", "public_username_association", "display_name"} <= types
    assert all(item.source == "gravatar" for item in result.evidence)
    assert all(0.0 <= item.confidence <= 1.0 for item in result.evidence)


def test_gravatar_no_profile_returns_no_results():
    result, _, _ = asyncio.run(
        run_module(GravatarModule(), lambda request: httpx.Response(404))
    )
    assert result.status == "no_results"
    assert result.evidence == []


def test_gravatar_malformed_response_fails():
    result, _, _ = asyncio.run(
        run_module(GravatarModule(), lambda request: httpx.Response(200, json={"nope": True}))
    )
    assert result.status == "failed"
    assert result.error_code == "malformed_response"


def test_gravatar_rate_limited_retries_then_reports():
    result, calls, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(429, headers={"Retry-After": "0"}),
            settings_kwargs={"email_max_retries": 1},
        )
    )
    assert result.status == "rate_limited"
    assert result.error_code == "http_429"
    assert len(calls) == 2


def test_gravatar_timeout_reports_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    result, calls, _ = asyncio.run(
        run_module(GravatarModule(), handler, settings_kwargs={"email_max_retries": 1})
    )
    assert result.status == "timeout"
    assert result.error_code == "request_timeout"
    assert len(calls) == 2


def test_gravatar_server_error_is_unavailable():
    result, calls, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(503),
            settings_kwargs={"email_max_retries": 1},
        )
    )
    assert result.status == "unavailable"
    assert result.error_code == "http_503"
    assert len(calls) == 2


def test_gravatar_invalid_content_type_and_large_response():
    result, _, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(
                200, text="<html>not json</html>", headers={"content-type": "text/html"}
            ),
        )
    )
    assert result.status == "failed"
    assert result.error_code == "invalid_content_type"

    result, _, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(200, json=PROFILE),
            settings_kwargs={"email_max_response_bytes": 10},
        )
    )
    assert result.status == "failed"
    assert result.error_code == "response_too_large"


def test_gravatar_disabled_is_skipped_without_http_call():
    result, calls, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(200, json=PROFILE),
            settings_kwargs={"email_gravatar_enabled": False},
        )
    )
    assert result.status == "skipped"
    assert result.error_code == "resolver_disabled"
    assert calls == []


def test_gravatar_cache_prevents_repeat_request():
    async def run():
        settings = make_settings()
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, json=PROFILE)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            context = ExecutionContext(
                investigation_id="cache-test", settings=settings, http=client
            )
            module = GravatarModule()
            request = ModuleInput(
                investigation_id="cache-test",
                input_type="email",
                value=TEST_EMAIL,
                options={},
            )
            first = await module.run(request, context)
            second = await module.run(request, context)
        return first, second, calls

    first, second, calls = asyncio.run(run())
    assert first.status == "completed"
    assert second.status == "completed"
    assert len(calls) == 1
    assert [item.value for item in first.evidence] == [item.value for item in second.evidence]
