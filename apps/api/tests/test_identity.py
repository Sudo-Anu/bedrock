from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.base import ModuleInput
from app.modules.username.anchors import AnchorManager
from app.modules.username.attribution import AttributionEngine
from app.modules.username.config import IdentityDiscoveryConfig
from app.modules.username.entropy import analyze_handle
from app.modules.username.extraction import build_profile_evidence
from app.modules.username.input_classifier import classify_identifier
from app.modules.username.module import IdentityDiscoveryModule
from app.modules.username.net import canonicalize_url, safe_fetch, validate_public_url
from app.modules.username.normalization import (
    InvalidIdentityInput,
    normalize_domain,
    normalize_handle,
    normalize_identifier,
    normalize_name,
)
from app.modules.username.platforms import (
    GitHubPlatformAdapter,
    StackOverflowPlatformAdapter,
    YouTubePlatformAdapter,
)
from app.modules.username.platforms.base import ProfileObservation
from app.modules.username.query_planner import QueryPlanner, quote_query_value
from app.modules.username.schemas import IdentityCandidate, IdentitySeed
from app.modules.username.variants import generate_handle_variants, generate_name_variants
from app.modules.username.verification import (
    classify_fetch_status,
    detect_login_wall,
    detect_soft_404,
    existence_confidence,
    validate_expected_page,
)
from app.orchestrator.execution_context import ExecutionContext


def base_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "database_path": ":memory:",
        "seed_demo_data": False,
        "module_timeout_seconds": 8,
        "email_http_timeout_seconds": 2,
        "email_max_retries": 0,
        "email_retry_base_seconds": 0.0,
        "email_gravatar_min_interval": 0.0,
        "email_github_min_interval": 0.0,
        "email_pgp_min_interval": 0.0,
        "email_breach_min_interval": 0.0,
        "identity_provider_min_interval": 0.0,
        "identity_max_provider_retries": 0,
        "identity_request_timeout_seconds": 1.0,
        "identity_search_providers": ["brave"],
        "identity_enabled_platforms": ["github"],
        "identity_brave_search_api_key": "test-brave-key",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def make_client(handler, **overrides: Any) -> TestClient:
    settings = base_settings(**overrides)
    transport = httpx.MockTransport(handler)
    return TestClient(create_app(settings, http_transport=transport))


def wait_for_done(client: TestClient, investigation_id: str, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/v1/investigations/{investigation_id}").json()
        if data["status"] in {"completed", "partial", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError("Investigation did not finish in time")


async def run_module(
    value: str,
    input_type: str = "username",
    options: dict[str, Any] | None = None,
    settings: Settings | None = None,
    handler=None,
):
    app_settings = settings or base_settings()
    transport = httpx.MockTransport(handler or (lambda request: httpx.Response(404, json={"message": "not found"})))
    async with httpx.AsyncClient(transport=transport) as client:
        context = ExecutionContext(
            investigation_id="identity-test",
            settings=app_settings,
            http=client,
        )
        module = IdentityDiscoveryModule()
        request = ModuleInput(
            investigation_id="identity-test",
            input_type=input_type,
            value=value,
            options=options or {},
        )
        return await module.run(request, context)


def brave_response(urls: list[tuple[str, str, str]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "web": {
                "results": [
                    {"url": url, "title": title, "description": description}
                    for url, title, description in urls
                ]
            }
        },
    )


def github_user(
    login: str,
    *,
    name: str | None = None,
    bio: str | None = None,
    blog: str | None = None,
    company: str | None = None,
    avatar_url: str | None = None,
    user_id: int = 101,
) -> dict[str, Any]:
    return {
        "login": login,
        "id": user_id,
        "html_url": f"https://github.com/{login}",
        "name": name,
        "bio": bio,
        "blog": blog,
        "company": company,
        "location": None,
        "avatar_url": avatar_url,
        "public_repos": 4,
        "followers": 2,
        "created_at": "2020-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }


def devto_user(
    username: str,
    *,
    name: str | None = None,
    summary: str | None = None,
    github_username: str | None = None,
    website_url: str | None = None,
    user_id: int = 202,
) -> dict[str, Any]:
    return {
        "id": user_id,
        "username": username,
        "name": name,
        "summary": summary,
        "location": None,
        "website_url": website_url,
        "twitter_username": None,
        "github_username": github_username,
        "profile_image": "https://dev.to/avatar.png",
        "joined_at": "2021-01-01T00:00:00Z",
    }


# ---------------------------------------------------------------------------
# Unit coverage: normalization, uniqueness, variants, query planning, gates.
# ---------------------------------------------------------------------------


def test_normalization_and_classification_rules():
    handle = normalize_handle("  @Alice_01  ")
    assert handle.original == "@Alice_01"
    assert handle.normalized == "@Alice_01"
    assert handle.comparison == "@alice_01"
    # Punctuation is preserved in canonical/display forms and rejected when empty.
    assert normalize_handle("a_b-c.d").normalized == "a_b-c.d"
    with pytest.raises(InvalidIdentityInput):
        normalize_handle("   ")
    with pytest.raises(InvalidIdentityInput):
        normalize_handle("bad\nname")

    name = normalize_name("  José   María  de la Cruz  ")
    assert name.normalized == "José María de la Cruz"
    assert name.comparison == "josé maría de la cruz"
    assert name.original == "José   María  de la Cruz"
    domain = normalize_domain("https://WWW.Example.com/path")
    assert domain.normalized == "www.example.com"
    with pytest.raises(InvalidIdentityInput):
        normalize_domain("not a domain")

    assert classify_identifier("alex") == "handle"
    assert classify_identifier("John Smith") == "real_name"
    assert classify_identifier("example.com") == "domain"
    assert classify_identifier("John Smith", hint_type="name") == "real_name"
    assert normalize_identifier("alex", "handle").comparison == "alex"


def test_handle_uniqueness_bands_and_generated_variant_penalty():
    common = analyze_handle("alex")
    distinctive = analyze_handle("x9v_cyb3r_88")
    assert common.band == "low"
    assert common.score <= 0.29
    assert distinctive.band in {"distinctive", "high"}
    assert distinctive.score > common.score
    assert analyze_handle("alex", generated_variant=True).score < common.score
    assert analyze_handle("alex", collision_count=4).collision_signal < common.collision_signal


def test_variants_are_bounded_deterministic_and_anchor_gated():
    variants = generate_handle_variants("john_doe", mode="auto")
    values = [item.value for item in variants]
    assert {"john-doe", "john.doe", "johndoe"} <= set(values)
    assert len(values) == len(set(values))
    assert generate_handle_variants("john_doe", mode="off") == []
    # Suffix/numeric expansion requires explicit opt-in/context.
    assert all("dev" not in item.value for item in variants)
    assert any(
        item.value.endswith("_dev")
        for item in generate_handle_variants("john_doe", allow_suffixes=True)
    )
    assert all(
        not item.value.endswith("2027")
        for item in generate_handle_variants("john_doe", numeric_suffixes=["2027"])
    )

    assert generate_name_variants("John Smith", has_anchor=False, mode="auto") == []
    anchored = generate_name_variants("John Smith", has_anchor=True, mode="auto")
    assert {"johnsmith", "john.smith", "smithjohn", "jsmith"} <= {
        item.value for item in anchored
    }
    assert all(item.parent_value == "John Smith" for item in anchored)


def test_query_planner_quotes_dedupes_and_respects_anchor_policy():
    planner = QueryPlanner()
    unanchored_seed = IdentitySeed(
        seed_id="seed_1",
        original_value="John Smith",
        normalized_value="John Smith",
        comparison_value="john smith",
        identifier_type="real_name",
    )
    unanchored = planner.plan_exact(
        seed=unanchored_seed,
        candidate_id="seed_1",
        anchors=[],
        platforms=["github"],
        provider_names=["brave"],
        budget=20,
        enabled_only_platforms=True,
    )
    assert [q.query_text for q in unanchored.queries] == ['"John Smith"']
    assert all(q.query_stage == "exact" for q in unanchored.queries)

    anchors = AnchorManager()
    org = anchors.add("organization", "Acme Corp")
    domain = anchors.add("domain", "johnsmith.dev")
    assert org and domain
    anchored = planner.plan_exact(
        seed=unanchored_seed,
        candidate_id="seed_1",
        anchors=anchors.all(),
        platforms=["github"],
        provider_names=["brave"],
        budget=4,
        enabled_only_platforms=True,
    )
    texts = [q.query_text for q in anchored.queries]
    assert '"John Smith"' in texts
    assert any("Acme Corp" in text for text in texts)
    assert len(texts) == len(set(texts))
    assert len(texts) <= 4
    assert all(q.template_id.startswith("exact") or q.template_id.startswith("page") for q in anchored.queries)
    # Escaping happens before query insertion.
    assert quote_query_value('a"b') == '"a\\"b"'
    with pytest.raises(ValueError):
        quote_query_value("line\nbreak")


def test_verification_states_soft404_and_login_wall():
    assert classify_fetch_status("not_found") == "indeterminate"
    assert classify_fetch_status("not_found", api_target=True) == "not_found"
    assert classify_fetch_status("skipped") == "indeterminate"
    assert existence_confidence("confirmed") == 1.0
    assert existence_confidence("not_found") == 0.0
    assert existence_confidence("rate_limited") is None
    assert existence_confidence("timeout") is None
    assert detect_soft_404("Sorry, nobody on Reddit goes by that name")
    assert detect_login_wall("Please log in to continue")
    assert validate_expected_page(
        status_code=200,
        final_url="https://example.com/u",
        content_type="text/html",
        text="<title>Profile</title><h1>Alice</h1>",
        expected_markers=("Alice",),
    ) == "confirmed"
    assert validate_expected_page(
        status_code=200,
        final_url="https://example.com/login",
        content_type="text/html",
        text="Please sign in to continue",
    ) == "restricted"
    assert validate_expected_page(
        status_code=404,
        final_url="https://example.com/missing",
        content_type="text/html",
        text="page not found",
    ) == "not_found"
    assert validate_expected_page(
        status_code=429,
        final_url="https://example.com/u",
        content_type="application/json",
        text="{}",
    ) == "rate_limited"


def test_ssrf_validation_and_safe_fetch_controls():
    for bad in (
        "http://localhost/u",
        "http://127.0.0.1/u",
        "http://[::1]/u",
        "http://169.254.169.254/latest",
        "http://10.0.0.5/u",
        "file:///etc/passwd",
        "https://user:pass@example.com/u",
    ):
        ok, _ = validate_public_url(bad)
        assert not ok, bad
    ok, reason = validate_public_url("https://api.github.com/users/alice", allowed_hosts={"api.github.com"})
    assert ok, reason
    assert canonicalize_url("HTTPS://GitHub.com/Alice/") == "https://github.com/Alice"

    calls: list[str] = []

    async def scenario():
        settings = base_settings()

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(str(request.url))
            if request.url.path == "/redirect":
                return httpx.Response(302, headers={"location": "http://127.0.0.1/private"})
            return httpx.Response(200, json={"ok": True})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            context = ExecutionContext(
                investigation_id="net-test", settings=settings, http=client
            )
            config = IdentityDiscoveryConfig.from_settings(settings)
            cached = await safe_fetch(
                context,
                source="test",
                cache_key="net-key",
                url="https://api.github.com/users/alice",
                config=config,
                expect="json",
                allowed_hosts={"api.github.com"},
            )
            assert cached.status == "ok"
            cached_again = await safe_fetch(
                context,
                source="test",
                cache_key="net-key",
                url="https://api.github.com/users/alice",
                config=config,
                expect="json",
                allowed_hosts={"api.github.com"},
            )
            assert cached_again.cache_hit is True
            assert len(calls) == 1

            redirect = await safe_fetch(
                context,
                source="test",
                cache_key="redirect-key",
                url="https://api.github.com/redirect",
                config=config,
                expect="json",
                allowed_hosts={"api.github.com"},
            )
            assert redirect.status == "indeterminate"
            assert (redirect.error_code or "").startswith("unsafe_redirect")

    asyncio.run(scenario())


def test_attribution_gates_and_conflict_penalties_are_explainable():
    engine = AttributionEngine()
    seed = IdentitySeed(
        seed_id="seed_1",
        original_value="John Smith",
        normalized_value="John Smith",
        comparison_value="john smith",
        identifier_type="real_name",
    )
    anchors = AnchorManager()
    anchors.add("organization", "Acme Corp")
    candidate = IdentityCandidate(
        candidate_id="cand_1",
        seed_id="seed_1",
        candidate_value="John Smith",
        identifier_type="real_name",
        generated_by="exact",
        existence_state="confirmed",
    )
    # Seed display-name match alone must not satisfy the real-name anchor gate.
    observation = ProfileObservation(
        platform="github",
        name="github",
        handle="johnsmith",
        display_name="John Smith",
        bio="",
        profile_url="https://github.com/johnsmith",
        existence_state="confirmed",
        existence_confidence=1.0,
        public_fields={"display_name": "John Smith"},
    )
    evidence = build_profile_evidence(
        candidate=candidate,
        observation=observation,
        seed=seed,
        anchors=anchors.all(),
    )
    result = engine.score(candidate=candidate, seed=seed, anchors=anchors.all(), evidence=evidence)
    assert result.score <= 0.49
    assert any(
        "Real-name candidate requires an anchor match" in (f.note or "")
        for f in result.scoring_factors
    )

    # Organization + domain anchors satisfy the anchor gate and add besides name.
    observation2 = ProfileObservation(
        platform="github",
        name="github",
        handle="johnsmith",
        display_name="John Smith",
        bio="Security engineer at Acme Corp",
        profile_url="https://github.com/johnsmith",
        website="https://johnsmith.dev",
        organization="Acme Corp",
        links=[{"url": "https://johnsmith.dev", "kind": "website", "label": "site"}],
        existence_state="confirmed",
        existence_confidence=1.0,
        public_fields={"display_name": "John Smith", "organization": "Acme Corp"},
    )
    candidate2 = IdentityCandidate(
        candidate_id="cand_2",
        seed_id="seed_1",
        candidate_value="johnsmith",
        identifier_type="handle",
        generated_by="exact",
        existence_state="confirmed",
    )
    anchors2 = AnchorManager()
    anchors2.add("organization", "Acme Corp")
    anchors2.add("domain", "johnsmith.dev")
    evidence2 = build_profile_evidence(
        candidate=candidate2,
        observation=observation2,
        seed=seed,
        anchors=anchors2.all(),
    )
    result2 = engine.score(candidate=candidate2, seed=seed, anchors=anchors2.all(), evidence=evidence2)
    assert result2.score > result.score
    assert result2.score <= 0.49  # still gated until more independent corroboration
    assert "organization_match" in result2.supporting_signal_families
    assert "display_name_match" in result2.supporting_signal_families

    # Conflicting organization forces review and capped penalty.
    conflicting = ProfileObservation(
        platform="github",
        name="github",
        handle="johnsmith",
        display_name="John Smith",
        bio="",
        profile_url="https://github.com/johnsmith",
        organization="Other Corp",
        existence_state="confirmed",
        existence_confidence=1.0,
        public_fields={"display_name": "John Smith", "organization": "Other Corp"},
    )
    candidate3 = IdentityCandidate(
        candidate_id="cand_3",
        seed_id="seed_1",
        candidate_value="johnsmith",
        identifier_type="handle",
        generated_by="exact",
        existence_state="confirmed",
    )
    anchors3 = AnchorManager()
    anchors3.add("organization", "Acme Corp")
    evidence3 = build_profile_evidence(
        candidate=candidate3,
        observation=conflicting,
        seed=seed,
        anchors=anchors3.all(),
    )
    result3 = engine.score(candidate=candidate3, seed=seed, anchors=anchors3.all(), evidence=evidence3)
    assert result3.requires_review is True
    assert result3.conflict_reasons
    assert any(f.signal == "organization_conflict" and f.contribution < 0 for f in result3.scoring_factors)


# ---------------------------------------------------------------------------
# Platform adapter coverage.
# ---------------------------------------------------------------------------


def test_platform_adapters_parse_profiles_and_map_errors():
    async def scenario():
        settings = base_settings()

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "api.github.com":
                if request.url.path == "/users/octocat":
                    return httpx.Response(200, json=github_user("octocat", name="The Octocat", company="GitHub"))
                if request.url.path == "/users/limited":
                    return httpx.Response(429)
                return httpx.Response(404, json={"message": "Not Found"})
            if request.url.host == "api.stackexchange.com":
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "user_id": 42,
                                "display_name": "so_user",
                                "link": "https://stackoverflow.com/users/42/so_user",
                                "website_url": "https://so-user.dev",
                                "about_me": "Public bio",
                                "profile_image": "https://example.com/a.png",
                            }
                        ]
                    },
                )
            if request.url.host == "www.googleapis.com":
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "id": "UC123",
                                "snippet": {
                                    "title": "YT Channel",
                                    "description": "Channel bio",
                                    "customUrl": "@yt_handle",
                                    "thumbnails": {"default": {"url": "https://example.com/yt.png"}},
                                },
                            }
                        ]
                    },
                )
            return httpx.Response(404, json={"message": "not found"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            context = ExecutionContext(investigation_id="adapter-test", settings=settings, http=client)
            config = IdentityDiscoveryConfig.from_settings(settings)

            github = GitHubPlatformAdapter()
            ok = await github.lookup_handle("octocat", context=context, config=config)
            assert ok.existence_state == "confirmed"
            assert ok.display_name == "The Octocat"
            assert ok.profile_url == "https://github.com/octocat"
            missing = await github.lookup_handle("missing", context=context, config=config)
            assert missing.existence_state == "not_found"
            limited = await github.lookup_handle("limited", context=context, config=config)
            assert limited.existence_state == "rate_limited"
            assert limited.existence_confidence is None

            so = StackOverflowPlatformAdapter()
            so_obs = await so.resolve_public_profile(
                "https://stackoverflow.com/users/42/so_user", context=context, config=config
            )
            assert so_obs.existence_state == "confirmed"
            assert so_obs.website == "https://so-user.dev"
            assert so_obs.profile_url == "https://stackoverflow.com/users/42/so_user"

            yt_settings = base_settings(
                identity_enabled_platforms=["youtube"],
                identity_youtube_api_key="yt-key",
            )
            yt_context = ExecutionContext(investigation_id="yt-test", settings=yt_settings, http=client)
            yt = YouTubePlatformAdapter()
            assert yt.is_configured(yt_settings)
            yt_obs = await yt.lookup_handle("yt_handle", context=yt_context, config=config)
            assert yt_obs.existence_state == "confirmed"
            assert yt_obs.display_name == "YT Channel"
            assert yt_obs.website is None

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# Acceptance scenarios A-F plus API/UI report integration.
# ---------------------------------------------------------------------------


def test_scenario_a_common_handle_stays_quarantined():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.host == "api.search.brave.com":
            q = request.url.params.get("q", "")
            if "alex" in q:
                return brave_response(
                    [
                        ("https://github.com/alex", "Alex on GitHub", "alex public profile"),
                        ("https://dev.to/alex", "Alex on DEV", "alex public profile"),
                    ]
                )
            return brave_response([])
        if request.url.host == "api.github.com":
            if request.url.path == "/users/alex":
                return httpx.Response(200, json=github_user("alex", name="Alex Smith", bio="Generic profile"))
            return httpx.Response(404, json={"message": "Not Found"})
        if request.url.host == "dev.to":
            if request.url.params.get("url") == "alex":
                return httpx.Response(200, json=devto_user("alex", name="Alex Doe", summary="Writer"))
            return httpx.Response(404, json={"message": "Not found"})
        return httpx.Response(404, json={"message": "not found"})

    settings = base_settings(
        identity_enabled_platforms=["github", "devto"],
        identity_brave_search_api_key="key",
    )
    result = asyncio.run(run_module("alex", "username", {}, settings, handler))
    assert result.status == "completed"
    identity = result.metadata["identity"]
    assert identity["counts"]["candidates"] >= 2
    assert identity["uniqueness"]["seed_1"]["band"] == "low"
    candidates = identity["candidates"]
    assert len({c["candidate_id"] for c in candidates}) >= 2
    assert all(c["quarantined"] for c in candidates)
    assert all(c["attribution_score"] <= 0.49 for c in candidates)
    assert any(c["existence_state"] == "confirmed" for c in candidates)
    # Variants were strictly bounded by the query budget.
    assert identity["counts"]["queries"] <= settings.identity_max_queries_per_investigation
    validation = asyncio.run(
        run_module(
            "alex",
            "nickname",
            {"enable_search_engine_queries": False, "enable_platform_lookup": False},
            base_settings(),
            lambda request: httpx.Response(404),
        )
    )
    assert validation.metadata["identity"]["input_type"] == "nickname"


def test_scenario_b_distinctive_handle_searches_variants_but_requires_corroboration():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.host == "api.search.brave.com":
            q = request.url.params.get("q", "")
            if "x9v_cyb3r_88" in q:
                return brave_response(
                    [
                        (
                            "https://github.com/x9v_cyb3r_88",
                            "Distinctive Profile",
                            "Independent public profile",
                        )
                    ]
                )
            return brave_response([])
        if request.url.host == "api.github.com":
            if request.url.path == "/users/x9v_cyb3r_88":
                return httpx.Response(
                    200,
                    json=github_user("x9v_cyb3r_88", name="Rare Handle", bio="Systems tinkerer"),
                )
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404, json={"message": "not found"})

    settings = base_settings(identity_enabled_platforms=["github"])
    result = asyncio.run(run_module("x9v_cyb3r_88", "username", {}, settings, handler))
    identity = result.metadata["identity"]
    candidate = next(
        c for c in identity["candidates"] if c["candidate_value"] == "x9v_cyb3r_88"
    )
    assert candidate["uniqueness"]["band"] in {"distinctive", "high"}
    assert candidate["uniqueness"]["score"] > analyze_handle("alex").score
    assert candidate["requires_review"] is True
    assert candidate["attribution_score"] <= 0.49
    assert candidate["quarantined"] is True
    assert any(q["query_stage"] == "variant" for q in identity["queries"])
    assert any("same_handle" in c["supporting_signal_families"] for c in identity["candidates"])
    assert identity["counts"]["queries"] <= settings.identity_max_queries_per_investigation


def test_scenario_c_and_d_anchored_vs_unanchored_real_name():
    def anchored_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.search.brave.com":
            q = request.url.params.get("q", "")
            if "Acme" in q or "johnsmith.dev" in q:
                return brave_response(
                    [
                        (
                            "https://github.com/johnsmith",
                            "John Smith",
                            "Acme Corp engineer",
                        )
                    ]
                )
            return brave_response([])
        if request.url.host == "api.github.com":
            if request.url.path == "/users/johnsmith":
                return httpx.Response(
                    200,
                    json=github_user(
                        "johnsmith",
                        name="John Smith",
                        bio="Engineer at Acme Corp",
                        blog="https://johnsmith.dev",
                        company="Acme Corp",
                        user_id=301,
                    ),
                )
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404, json={"message": "not found"})

    settings = base_settings(identity_enabled_platforms=["github"])
    anchored = asyncio.run(
        run_module(
            "John Smith",
            "name",
            {
                "anchors": {
                    "organization": "Acme Corp",
                    "domain": "johnsmith.dev",
                }
            },
            settings,
            anchored_handler,
        )
    )
    identity = anchored.metadata["identity"]
    assert identity["ambiguity"] == "standard"
    templates = {q["template_id"] for q in identity["queries"]}
    assert "exact_name" in templates
    assert "exact_name_anchor" in templates or "page_name_org" in templates
    assert any("Acme Corp" in q["query_text"] for q in identity["queries"])
    assert any("johnsmith.dev" in q["query_text"] for q in identity["queries"])
    confirmed = [c for c in identity["candidates"] if c["existence_state"] == "confirmed"]
    assert confirmed
    candidate = confirmed[0]
    assert candidate["attribution_score"] > 0.0
    assert {"organization_match", "display_name_match"} & set(candidate["supporting_signal_families"])

    def unanchored_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.search.brave.com":
            return brave_response(
                [
                    (
                        "https://github.com/johnsmith",
                        "John Smith",
                        "Common name profile",
                    )
                ]
            )
        if request.url.host == "api.github.com":
            if request.url.path == "/users/johnsmith":
                return httpx.Response(
                    200,
                    json=github_user("johnsmith", name="John Smith", user_id=302),
                )
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404, json={"message": "not found"})

    unanchored = asyncio.run(run_module("John Smith", "name", {}, settings, unanchored_handler))
    u_identity = unanchored.metadata["identity"]
    assert u_identity["ambiguity"] == "high"
    assert u_identity["search_mode"] == "unanchored_real_name_exact_only"
    assert all(q["query_stage"] == "exact" for q in u_identity["queries"])
    assert all(q["template_id"] == "exact_name" for q in u_identity["queries"])
    assert not any(q["query_stage"] == "variant" for q in u_identity["queries"])
    variant_stage = next(s for s in u_identity["stage_states"] if s["stage"] == "generate_variants")
    assert variant_stage["status"] == "skipped"
    assert variant_stage["reason"] == "unanchored_real_name_conservative"
    assert any("high ambiguity" in w for w in u_identity["warnings"])
    # Display-name-only match without an anchor cannot exceed possible.
    assert u_identity["candidates"]
    assert all(c["attribution_score"] <= 0.49 for c in u_identity["candidates"])


def test_scenario_e_provider_failure_preserves_other_results_and_partial_status():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.search.brave.com":
            return httpx.Response(429, json={"error": "rate limited"})
        if request.url.host == "www.googleapis.com":
            q = request.url.params.get("q", "")
            if "signal_keeper_42" in q:
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "link": "https://github.com/signal_keeper_42",
                                "title": "Signal Keeper",
                                "snippet": "Public profile",
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={"items": []})
        if request.url.host == "api.github.com":
            if request.url.path == "/users/signal_keeper_42":
                return httpx.Response(
                    200,
                    json=github_user("signal_keeper_42", name="Signal Keeper", user_id=401),
                )
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404, json={"message": "not found"})

    settings = base_settings(
        identity_search_providers=["brave", "google_cse"],
        identity_brave_search_api_key="brave-key",
        identity_google_search_api_key="google-key",
        identity_google_search_engine_id="cx-1",
        identity_enabled_platforms=["github"],
    )
    with make_client(
        handler,
        identity_search_providers=["brave", "google_cse"],
        identity_brave_search_api_key="brave-key",
        identity_google_search_api_key="google-key",
        identity_google_search_engine_id="cx-1",
        identity_enabled_platforms=["github"],
    ) as client:
        created = client.post(
            "/api/v1/investigations",
            json={
                "input_type": "username",
                "value": "signal_keeper_42",
                "mode": "standard",
            },
        ).json()
        finished = wait_for_done(client, created["id"])
        assert finished["status"] == "partial"
        assert finished["selected_modules"] == ["identity_discovery"]
        runs = {run["module"]: run for run in finished["module_runs"]}
        assert runs["identity_discovery"]["status"] == "completed"

        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        identity = results["identity"]
        assert identity["partial"] is True
        statuses = {f"{p['kind']}:{p['name']}": p for p in identity["provider_statuses"]}
        assert statuses["search_provider:brave"]["status"] == "rate_limited"
        assert statuses["search_provider:google_cse"]["status"] == "ok"
        assert identity["counts"]["provider_failures"] >= 1
        assert identity["candidates"]
        assert all(identity["candidates"])
        assert "candidates" in results and "queries" in results and "provider_statuses" in results
        # Report export preserves query provenance.
        assert any(
            q.get("provider_results")
            for q in results["queries"]
            if any(r.get("provider") == "brave" for r in q.get("provider_results", []))
        )
        snippet_findings = [
            f for f in results["findings"] if f["evidence_type"] == "search_snippet_match"
        ]
        assert snippet_findings
        assert any(
            f["metadata"].get("query_provenance")
            and f["metadata"]["query_provenance"][0]["provider"] == "google_cse"
            for f in snippet_findings
        )

    # Direct timeout mapping is also distinct from absence.
    direct = asyncio.run(
        run_module(
            "signal_keeper_42",
            "username",
            {"enable_platform_lookup": False},
            base_settings(
                identity_search_providers=["brave"],
                identity_brave_search_api_key="key",
                identity_max_provider_retries=0,
            ),
            lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("timeout", request=request)),
        )
    )
    assert direct.status == "timeout"
    assert direct.error_code == "provider_timeout"


def test_scenario_f_bounded_pivot_depth_never_schedules_depth_three():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.host == "api.github.com":
            if request.url.path == "/users/l1_user":
                return httpx.Response(
                    200,
                    json=github_user(
                        "l1_user",
                        name="Level One",
                        bio="Security engineer at Acme Labs",
                        company="Acme Labs",
                        blog="https://dev.to/l2_user",
                        user_id=502,
                    ),
                )
            return httpx.Response(404, json={"message": "Not Found"})
        if request.url.host == "dev.to":
            handle = request.url.params.get("url")
            if handle == "z9q_cyb3r_77":
                return httpx.Response(
                    200,
                    json=devto_user(
                        "z9q_cyb3r_77",
                        name="Root Profile",
                        summary="Security engineer at Acme Labs",
                        github_username="l1_user",
                        website_url="https://root.example",
                        user_id=501,
                    ),
                )
            if handle == "l2_user":
                return httpx.Response(
                    200,
                    json=devto_user(
                        "l2_user",
                        name="Level Two",
                        github_username="l3_user",
                        user_id=503,
                    ),
                )
            return httpx.Response(404, json={"message": "Not found"})
        return httpx.Response(404, json={"message": "not found"})

    settings = base_settings(
        identity_enabled_platforms=["devto", "github"],
        identity_search_providers=[],
        identity_brave_search_api_key="",
        identity_pivot_min_attribution=0.10,
    )
    options = {
        "anchors": {
            "real_name": ["Root Profile", "Level One"],
            "organization": "Acme Labs",
            "domain": "root.example",
            "field_keywords": ["security"],
        }
    }
    result = asyncio.run(run_module("z9q_cyb3r_77", "username", options, settings, handler))
    identity = result.metadata["identity"]
    assert result.status == "completed"
    root = next(
        c for c in identity["candidates"] if c["candidate_value"] == "z9q_cyb3r_77"
    )
    assert root["attribution_band"] in {"supported", "strong", "very_strong"}
    pivots = identity["pivots"]
    assert pivots
    assert all(p["depth"] <= 2 for p in pivots)
    assert {p["depth"] for p in pivots if p["status"] == "processed"} == {1, 2}
    assert not any("l3_user" in call for call in calls)
    assert all(c["pivot_depth"] <= 2 for c in identity["candidates"])
    candidate_by_url = {(c.get("profile_url") or ""): c for c in identity["candidates"]}
    l1 = candidate_by_url.get("https://github.com/l1_user")
    l2 = candidate_by_url.get("https://dev.to/l2_user")
    assert l1 and l1["pivot_depth"] == 1
    assert l2 and l2["pivot_depth"] == 2
    # Direct cross-link evidence is attached to verified pivot targets.
    assert any(s["signal"] == "direct_cross_link" for s in l1["scoring_factors"])
    assert any(s["signal"] == "direct_cross_link" for s in l2["scoring_factors"])

def test_api_reports_identity_graph_quarantine_states_and_aliases():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.search.brave.com":
            return brave_response(
                [
                    (
                        "https://github.com/alex",
                        "Alex",
                        "Public profile",
                    )
                ]
            )
        if request.url.host == "api.github.com":
            if request.url.path == "/users/alex":
                return httpx.Response(200, json=github_user("alex", name="Alex", user_id=601))
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404, json={"message": "not found"})

    with make_client(handler) as client:
        modules = {m["name"]: m for m in client.get("/api/v1/modules").json()["items"]}
        assert "identity_discovery" in modules
        assert {"username", "nickname", "name", "identity"} <= set(
            modules["identity_discovery"]["supported_input_types"]
        )
        assert "public_profile_search" in modules

        created = client.post(
            "/api/v1/investigations",
            json={"input_type": "nickname", "value": "alex", "mode": "standard"},
        ).json()
        finished = wait_for_done(client, created["id"])
        assert finished["selected_modules"] == ["identity_discovery"]
        assert finished["status"] in {"completed", "partial"}
        results = client.get(f"/api/v1/investigations/{created['id']}/results").json()
        assert results["summary"]["identity_candidates"] >= 1
        assert results["identity"]["counts"]["candidates"] >= 1
        assert results["candidates"]
        assert results["queries"]
        assert results["provider_statuses"]
        assert "pivots" in results
        findings = results["findings"]
        assert any(f["metadata"].get("identity_evidence") for f in findings)
        assert all(
            f["metadata"].get("identity_not_proof") is True
            for f in findings
            if f["metadata"].get("identity_evidence")
        )
        relationships = results["relationships"]
        assert relationships
        assert all(
            rel.get("metadata", {}).get("relationship_state")
            in {"quarantined_candidate", "needs_review_candidate", "supported_candidate"}
            for rel in relationships
            if rel.get("metadata", {}).get("identity_evidence")
        )
        statuses = {
            rel["verification_status"] for rel in relationships if rel.get("metadata", {}).get("identity_evidence")
        }
        assert statuses <= {"quarantined_candidate", "needs_review_candidate", "supported_candidate"}
        assert "quarantined_candidate" in statuses
        # JSON report object includes identity provenance.
        report = results
        assert report["identity"]["model_versions"]["attribution"]
        assert report["identity"]["model_versions"]["query_templates"]


def test_cancellation_preserves_partial_evidence_and_marks_skipped():
    async def scenario():
        settings = base_settings(identity_enabled_platforms=[], identity_search_providers=[])
        context = ExecutionContext(
            investigation_id="cancel-test",
            settings=settings,
            http=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404))),
        )
        context.cancel()
        module = IdentityDiscoveryModule()
        result = await module.run(
            ModuleInput(investigation_id="cancel-test", input_type="username", value="alex", options={}),
            context,
        )
        await context.http.aclose()  # type: ignore[union-attr]
        return result

    result = asyncio.run(scenario())
    assert result.status == "skipped"
    assert result.error_code == "cancelled"


def test_identity_module_invalid_input_and_feature_disabled_config():
    async def scenario():
        settings = base_settings(identity_enabled_platforms=[], identity_search_providers=[])
        result = await run_module("   ", "username", {}, settings, lambda r: httpx.Response(404))
        assert result.status == "failed"
        assert result.error_code == "invalid_identity_input"

        disabled_settings = base_settings(
            identity_discovery_enabled=False,
            identity_enabled_platforms=["github"],
            identity_search_providers=[],
            identity_brave_search_api_key="",
        )
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(404))
        ) as client:
            ctx = ExecutionContext(
                investigation_id="disabled-test", settings=disabled_settings, http=client
            )
            disabled = await IdentityDiscoveryModule().run(
                ModuleInput(
                    investigation_id="disabled-test",
                    input_type="username",
                    value="alex",
                    options={},
                ),
                ctx,
            )
        return disabled

    disabled = asyncio.run(scenario())
    assert disabled.status == "unavailable"

    with make_client(
        lambda r: httpx.Response(404),
        identity_discovery_enabled=False,
    ) as client:
        modules = {m["name"]: m for m in client.get("/api/v1/modules").json()["items"]}
        assert modules["identity_discovery"]["enabled"] is False
        assert modules["public_profile_search"]["enabled"] is True
