from __future__ import annotations

import asyncio

import httpx

from app.modules.email.resolvers.github_public import GitHubPublicModule
from app.modules.email.tests.helpers import run_module

ITEMS = [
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


def test_github_public_association_completed():
    result, calls, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(200, json={"items": ITEMS}),
            settings_kwargs={"github_token": "test-token"},
        )
    )
    assert result.status == "completed"
    assert result.module == "github_public"
    assert len(calls) == 1
    assert calls[0].url.path == "/search/commits"
    assert "author-email" in calls[0].url.params["q"]
    assert calls[0].headers["authorization"] == "Bearer test-token"
    types = {item.evidence_type for item in result.evidence}
    assert {"public_username_association", "public_repository_reference", "display_name"} <= types
    username = next(item for item in result.evidence if item.evidence_type == "public_username_association")
    assert username.value == "analyst_ghost"
    assert username.source_url == "https://github.com/analyst_ghost"
    assert username.metadata["commit_url"] == "https://github.com/example/repo/commit/abc123"


def test_github_public_no_results():
    result, _, _ = asyncio.run(
        run_module(GitHubPublicModule(), lambda request: httpx.Response(200, json={"items": []}))
    )
    assert result.status == "no_results"
    assert result.evidence == []


def test_github_public_duplicate_records_deduplicated():
    duplicate = dict(ITEMS[0])
    result, _, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(200, json={"items": [ITEMS[0], duplicate]}),
        )
    )
    assert result.status == "completed"
    assert len(result.evidence) == 3


def test_github_public_incomplete_author_metadata_ignored():
    incomplete = {
        "sha": "abc123",
        "html_url": "https://github.com/example/repo/commit/abc123",
        "repository": {"full_name": "example/repo"},
        "author": {"login": "someone"},
        "commit": {"author": {"name": "Someone"}},
    }
    wrong = {
        **ITEMS[0],
        "commit": {"author": {"name": "Other", "email": "other@example.com"}},
    }
    result, _, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(200, json={"items": [incomplete, wrong]}),
        )
    )
    assert result.status == "no_results"
    assert result.evidence == []


def test_github_public_malformed_and_invalid_json_fail():
    result, _, _ = asyncio.run(
        run_module(GitHubPublicModule(), lambda request: httpx.Response(200, json={"nope": []}))
    )
    assert result.status == "failed"
    assert result.error_code == "malformed_response"

    result, _, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(
                200, text="not-json", headers={"content-type": "application/json"}
            ),
        )
    )
    assert result.status == "failed"
    assert result.error_code == "invalid_json"


def test_github_public_rate_limit_timeout_and_server_failure():
    result, calls, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(429, headers={"Retry-After": "0"}),
            settings_kwargs={"email_max_retries": 1},
        )
    )
    assert result.status == "rate_limited"
    assert len(calls) == 2

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    result, _, _ = asyncio.run(run_module(GitHubPublicModule(), timeout_handler))
    assert result.status == "timeout"

    result, _, _ = asyncio.run(
        run_module(GitHubPublicModule(), lambda request: httpx.Response(502))
    )
    assert result.status == "unavailable"
    assert result.error_code == "http_502"


def test_github_public_unauthorized_without_retry():
    result, calls, _ = asyncio.run(
        run_module(
            GitHubPublicModule(),
            lambda request: httpx.Response(401),
            settings_kwargs={"email_max_retries": 2},
        )
    )
    assert result.status == "unavailable"
    assert result.error_code == "http_401"
    assert len(calls) == 1
