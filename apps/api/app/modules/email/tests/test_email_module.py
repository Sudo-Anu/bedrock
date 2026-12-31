from __future__ import annotations

import asyncio
import logging

import httpx

from app.modules.base import ModuleInput
from app.modules.email.providers.breach_metadata import BreachMetadataModule
from app.modules.email.resolvers.gravatar import GravatarModule
from app.modules.email.tests.helpers import TEST_EMAIL, run_module, make_settings
from app.orchestrator.execution_context import ExecutionContext


def test_module_revalidates_invalid_email():
    result, calls, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(200, json={"entry": []}),
            value="not-an-email",
        )
    )
    assert result.status == "failed"
    assert result.error_code == "invalid_email"
    assert calls == []


def test_module_skips_when_investigation_cancelled():
    result, calls, _ = asyncio.run(
        run_module(
            GravatarModule(),
            lambda request: httpx.Response(200, json={"entry": []}),
            value="analyst@example.com",
        )
    )
    assert result.status == "no_results"
    assert calls

    async def run_cancelled():
        settings = make_settings()
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, json={"entry": []})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            context = ExecutionContext(
                investigation_id="cancel-test", settings=settings, http=client
            )
            context.cancel()
            module = GravatarModule()
            result = await module.run(
                ModuleInput(
                    investigation_id="cancel-test",
                    input_type="email",
                    value=TEST_EMAIL,
                    options={},
                ),
                context,
            )
            return result, calls

    result, calls = asyncio.run(run_cancelled())
    assert result.status == "skipped"
    assert calls == []


def test_cancellation_during_retry_backoff_stops_work():
    async def run():
        settings = make_settings(email_max_retries=2, email_retry_base_seconds=0.2)
        calls = []
        context = None

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            context.cancel()
            return httpx.Response(500)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            context = ExecutionContext(
                investigation_id="cancel-retry", settings=settings, http=client
            )
            module = GravatarModule()
            result = await module.run(
                ModuleInput(
                    investigation_id="cancel-retry",
                    input_type="email",
                    value=TEST_EMAIL,
                    options={},
                ),
                context,
            )
            return result, calls

    result, calls = asyncio.run(run())
    assert result.status == "skipped"
    assert result.error_code == "cancelled"
    assert len(calls) == 1


def test_logs_use_redacted_email_reference(caplog):
    with caplog.at_level(logging.INFO):
        result, _, _ = asyncio.run(
            run_module(GravatarModule(), lambda request: httpx.Response(404))
        )
    assert result.status == "no_results"
    assert "email_ref=email:" in caplog.text
    assert "analyst@example.com" not in caplog.text
    assert "resolver=gravatar" in caplog.text
    assert "status=no_results" in caplog.text


def test_breach_adapter_skipped_when_unconfigured():
    result, calls, _ = asyncio.run(
        run_module(
            BreachMetadataModule(),
            lambda request: httpx.Response(200, json={"exposures": []}),
        )
    )
    assert result.status == "skipped"
    assert result.error_code == "provider_not_configured"
    assert result.evidence == []
    assert calls == []


def test_breach_adapter_configured_maps_minimal_metadata():
    payload = {
        "exposures": [
            {
                "name": "Example Breach",
                "date": "2024-01-01",
                "data_categories": ["Email addresses", "Passwords"],
                "reference": "ref-1",
                "url": "https://provider.example/breach/ref-1",
                "password": "never-store",
            }
        ]
    }
    result, calls, _ = asyncio.run(
        run_module(
            BreachMetadataModule(),
            lambda request: httpx.Response(200, json=payload),
            settings_kwargs={
                "email_breach_metadata_enabled": True,
                "breach_provider_api_key": "test-secret-key",
                "breach_provider_url": "https://provider.example/query",
            },
        )
    )
    assert result.status == "completed"
    assert len(calls) == 1
    assert calls[0].headers["authorization"] == "Bearer test-secret-key"
    assert len(result.evidence) == 1
    item = result.evidence[0]
    assert item.evidence_type == "breach_metadata"
    assert item.verification_status == "reported"
    assert "never-store" not in str(item.metadata)
    assert "test-secret-key" not in str(item.metadata)


def test_breach_adapter_requires_credentials_even_when_enabled():
    result, calls, _ = asyncio.run(
        run_module(
            BreachMetadataModule(),
            lambda request: httpx.Response(200, json={"exposures": []}),
            settings_kwargs={"email_breach_metadata_enabled": True},
        )
    )
    assert result.status == "skipped"
    assert result.error_code == "provider_not_configured"
    assert calls == []
