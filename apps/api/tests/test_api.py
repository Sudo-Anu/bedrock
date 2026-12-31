from __future__ import annotations

import asyncio
import time

import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

PROFILE = {
    "entry": [
        {
            "profileUrl": "https://gravatar.com/analyst_ghost",
            "preferredUsername": "analyst_ghost",
            "displayName": "Analyst Ghost",
            "thumbnailUrl": "https://secure.gravatar.com/avatar/abc",
        }
    ]
}

GITHUB_ITEMS = [
    {
        "sha": "abc123",
        "html_url": "https://github.com/example/repo/commit/abc123",
        "repository": {
            "full_name": "example/repo",
            "html_url": "https://github.com/example/repo",
        },
        "author": {"login": "analyst_ghost", "html_url": "https://github.com/analyst_ghost"},
        "commit": {
            "author": {
                "name": "Analyst Ghost",
                "email": "analyst@example.com",
                "date": "2026-01-01T00:00:00Z",
            }
        },
    }
]

PGP_INDEX = """info:1:1
pub:1234ABCD5678EF90:1:4096:1704067200:0:
fpr:0123456789ABCDEF0123456789ABCDEF01234567:
uid:Analyst Ghost <analyst@example.com>
"""


def make_handler(calls: list[str] | None = None, **responses):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        host = request.url.host
        key = host
        if key in responses:
            response = responses[key]
            if callable(response):
                return response(request)
            return response
        if host == "www.gravatar.com":
            return httpx.Response(200, json=PROFILE)
        if host == "api.github.com":
            return httpx.Response(200, json={"items": GITHUB_ITEMS})
        if host == "keys.openpgp.org":
            return httpx.Response(
                200, text=PGP_INDEX, headers={"content-type": "text/plain"}
            )
        return httpx.Response(404)

    return handler


def make_client(handler=None, **settings_overrides) -> TestClient:
    settings = Settings(
        database_path=":memory:",  # type: ignore[arg-type]
        seed_demo_data=False,
        module_timeout_seconds=5,
        email_http_timeout_seconds=2,
        email_max_retries=0,
        email_retry_base_seconds=0.0,
        email_gravatar_min_interval=0.0,
        email_github_min_interval=0.0,
        email_pgp_min_interval=0.0,
        email_breach_min_interval=0.0,
        **settings_overrides,
    )
    transport = httpx.MockTransport(handler or make_handler())
    return TestClient(create_app(settings, http_transport=transport))


def wait_for_status(client: TestClient, investigation_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/investigations/{investigation_id}")
        data = res.json()
        if data["status"] in {"completed", "partial", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError("Investigation did not finish in time")


EMAIL_MODULES = {
    "gravatar",
    "github_public",
    "pgp",
    "breach_metadata",
    "dns",
    "mx",
    "spf",
    "dmarc",
}


def test_health_and_modules():
    with make_client() as client:
        health = client.get("/api/v1/health").json()
        assert health["status"] == "ok"
        modules = {m["name"]: m for m in client.get("/api/v1/modules").json()["items"]}
        assert {"gravatar", "github_public", "pgp", "breach_metadata", "dns", "public_profile_search"} <= set(modules)
        assert modules["gravatar"]["demo"] is False
        assert modules["gravatar"]["configured"] is True
        assert modules["breach_metadata"]["configured"] is False
        assert modules["breach_metadata"]["health"] == "unconfigured"
        assert modules["dns"]["demo"] is True


def test_email_investigation_flow_persists_evidence_graph_and_sources():
    calls: list[str] = []
    with make_client(make_handler(calls=calls)) as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        assert res.status_code == 201
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert finished["status"] == "completed"
        assert set(finished["selected_modules"]) == EMAIL_MODULES

        runs = {run["module"]: run for run in finished["module_runs"]}
        assert runs["gravatar"]["status"] == "completed"
        assert runs["github_public"]["status"] == "completed"
        assert runs["pgp"]["status"] == "completed"
        assert runs["breach_metadata"]["status"] == "skipped"
        assert runs["breach_metadata"]["error_code"] == "provider_not_configured"
        assert {"dns", "mx", "spf", "dmarc"} <= set(runs)
        assert all(runs[name]["status"] == "completed" for name in ("dns", "mx", "spf", "dmarc"))

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        findings = results["findings"]
        assert findings
        assert results["summary"]["evidence_count"] == len(findings)
        for finding in findings:
            assert finding["source"]
            assert 0.0 <= finding["confidence"] <= 1.0
            assert "confidence_rationale" in finding["metadata"]
            assert finding["observed_at"]

        username_findings = [
            item for item in findings if item["evidence_type"] == "public_username_association"
        ]
        assert len(username_findings) == 1
        username = username_findings[0]
        assert username["value"] == "analyst_ghost"
        assert len(username["metadata"]["sources"]) >= 2
        assert {s["source"] for s in username["metadata"]["sources"]} >= {"gravatar", "github_public"}

        assert any(f["evidence_type"] == "pgp_identity" for f in findings)
        assert any(f["evidence_type"] == "public_profile" for f in findings)

        entities = results["entities"]
        entity_types = {(e["type"], e["value"]) for e in entities}
        assert ("email", "analyst@example.com") in entity_types
        assert ("username", "analyst_ghost") in entity_types
        assert any(e["type"] == "pgp_identity" for e in entities)

        relationships = results["relationships"]
        predicates = {(r["predicate"], r["object_type"]) for r in relationships}
        assert ("has_public_username", "username") in predicates
        assert ("has_pgp_identity", "pgp_identity") in predicates

        repository = client.app.state.orchestrator.repository
        persisted = repository.list_evidence(created["id"])
        assert len(persisted) == len(findings)
        assert persisted[0]["metadata"]

        events = client.get(f"/api/v1/investigations/{created['id']}/events").json()["items"]
        assert any(e["type"] == "completed" for e in events)
        assert not any("provider.example" in url for url in calls)


def test_email_partial_failure_is_isolated():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.gravatar.com":
            return httpx.Response(500)
        if request.url.host == "api.github.com":
            return httpx.Response(429, headers={"Retry-After": "0"})
        if request.url.host == "keys.openpgp.org":
            return httpx.Response(200, text=PGP_INDEX, headers={"content-type": "text/plain"})
        return httpx.Response(404)

    with make_client(handler) as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert finished["status"] == "partial"
        runs = {run["module"]: run for run in finished["module_runs"]}
        assert runs["gravatar"]["status"] == "unavailable"
        assert runs["github_public"]["status"] == "rate_limited"
        assert runs["pgp"]["status"] == "completed"

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        assert any(f["evidence_type"] == "pgp_identity" for f in results["findings"])
        assert not any(f["source"] == "gravatar" for f in results["findings"])
        assert results["summary"]["failed_modules"] >= 2


def test_email_no_results_and_breach_skipped_are_distinct_from_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with make_client(handler) as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert finished["status"] == "completed"
        runs = {run["module"]: run for run in finished["module_runs"]}
        assert runs["gravatar"]["status"] == "no_results"
        assert runs["github_public"]["status"] == "no_results"
        assert runs["pgp"]["status"] == "no_results"
        assert runs["breach_metadata"]["status"] == "skipped"

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        assert results["findings"]
        assert all(f["metadata"].get("demo") is True for f in results["findings"])


def test_email_cache_prevents_repeated_provider_calls():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(404)

    with make_client(handler) as client:
        ids = []
        for _ in range(2):
            res = client.post(
                "/api/v1/investigations",
                json={"input_type": "email", "value": "cached@example.com", "mode": "standard"},
            )
            ids.append(res.json()["id"])
            wait_for_status(client, res.json()["id"])
        assert len(calls) == 3
        assert len(ids) == 2


def test_email_username_followup_is_orchestrator_owned_and_refreshable():
    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={
                "input_type": "email",
                "value": "analyst@example.com",
                "mode": "standard",
                "options": {"follow_usernames": True},
            },
        )
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert finished["status"] == "completed"
        assert "public_profile_search" in finished["selected_modules"]
        runs = {run["module"]: run for run in finished["module_runs"]}
        assert runs["public_profile_search"]["status"] == "completed"

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        followup_findings = [
            f
            for f in results["findings"]
            if f["source"] == "public_profile_search"
        ]
        assert followup_findings
        assert all(f["metadata"]["derived_from_email"] is True for f in followup_findings)
        assert all(f["verification_status"] == "inferred" for f in followup_findings)

        events = client.get(f"/api/v1/investigations/{created['id']}/events").json()["items"]
        assert any(e["type"] == "username_followup_started" for e in events)
        assert any(e["type"] == "username_followup_finished" for e in events)

        refreshed = client.post(
            f"/api/v1/investigations/{created['id']}/refresh", json={}
        )
        assert refreshed.status_code == 200
        again = wait_for_status(client, created["id"])
        assert again["status"] == "completed"
        assert "public_profile_search" in again["selected_modules"]
        assert sum(
            1 for run in again["module_runs"] if run["module"] == "public_profile_search"
        ) == 1

        without_followup = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        ).json()
        plain = wait_for_status(client, without_followup["id"])
        assert "public_profile_search" not in plain["selected_modules"]


def test_disabled_email_resolvers_are_not_scheduled():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(404)

    with make_client(handler, email_gravatar_enabled=False) as client:
        modules = {m["name"]: m for m in client.get("/api/v1/modules").json()["items"]}
        assert modules["gravatar"]["enabled"] is False
        assert modules["gravatar"]["health"] == "disabled"

        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert "gravatar" not in finished["selected_modules"]
        assert all("gravatar.com" not in url for url in calls)


def test_quick_mode_selects_low_cost_modules_and_invalid_input_rejected():
    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "domain", "value": "example.com", "mode": "quick"},
        )
        assert res.status_code == 201
        created = res.json()
        finished = wait_for_status(client, created["id"])
        assert set(finished["selected_modules"]) == {"dns", "mx", "spf", "dmarc"}

        bad = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "not-an-email", "mode": "standard"},
        )
        assert bad.status_code == 422


def test_cancel_and_refresh():
    async def slow_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(404)

    with make_client(slow_handler) as client:
        res = client.post(
            "/api/v1/investigations",
            json={
                "input_type": "email",
                "value": "analyst@example.com",
                "mode": "custom",
                "modules": ["gravatar"],
            },
        )
        investigation_id = res.json()["id"]
        client.post(f"/api/v1/investigations/{investigation_id}/cancel")
        cancelled = wait_for_status(client, investigation_id)
        assert cancelled["status"] == "cancelled"

    with make_client() as client:
        res = client.post(
            "/api/v1/investigations",
            json={"input_type": "email", "value": "analyst@example.com", "mode": "standard"},
        )
        investigation_id = res.json()["id"]
        wait_for_status(client, investigation_id)
        refreshed = client.post(
            f"/api/v1/investigations/{investigation_id}/refresh", json={}
        )
        assert refreshed.status_code == 200
        finished = wait_for_status(client, investigation_id)
        assert finished["status"] == "completed"
        assert set(finished["selected_modules"]) == EMAIL_MODULES
