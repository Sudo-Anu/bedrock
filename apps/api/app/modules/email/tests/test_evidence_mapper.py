from __future__ import annotations

from datetime import datetime, timezone

from app.modules.email.mappers.evidence_mapper import (
    Observation,
    map_breach_metadata,
    map_github_commits,
    map_gravatar,
    map_pgp_entries,
    to_evidence,
)


def test_map_gravatar_public_profile():
    payload = {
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
    observations = map_gravatar(payload)
    types = {obs.evidence_type for obs in observations}
    assert {"public_profile", "public_username_association", "display_name", "public_avatar_reference"} <= types
    assert len(observations) == 5
    assert all(obs.source == "gravatar" for obs in observations)
    assert all(obs.verification_status == "observed" for obs in observations)
    assert map_gravatar({"nope": True}) == []


def test_map_github_commits_requires_exact_email():
    items = [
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
                    "email": "ANALYST@example.com",
                    "date": "2026-01-01T00:00:00Z",
                }
            },
        },
        {
            "sha": "def456",
            "html_url": "https://github.com/example/repo/commit/def456",
            "repository": {"full_name": "example/repo"},
            "author": {"login": "other"},
            "commit": {"author": {"email": "other@example.com", "name": "Other"}},
        },
        {
            "sha": "ghi789",
            "html_url": "https://github.com/example/repo/commit/ghi789",
            "repository": {"full_name": "example/repo"},
            "author": {"login": "no_email"},
            "commit": {"author": {"name": "Missing Email"}},
        },
    ]
    observations = map_github_commits(items, "analyst@example.com")
    assert {obs.value for obs in observations} == {
        "analyst_ghost",
        "https://github.com/example/repo",
        "Analyst Ghost",
    }
    username_obs = next(obs for obs in observations if obs.evidence_type == "public_username_association")
    assert username_obs.metadata["commit_sha"] == "abc123"
    assert "may not prove account ownership" in username_obs.metadata["note"]


def test_map_pgp_entries_exact_email_only():
    created = datetime(2026, 1, 1, tzinfo=timezone.utc)
    entries = [
        {
            "uid": "Analyst Ghost <analyst@example.com>",
            "key_id": "1234ABCD",
            "fingerprint": "ABCDEF",
            "created_at": created,
            "keyserver": "https://keys.openpgp.org",
            "source_url": "https://keys.openpgp.org/pks/lookup?op=get&search=0x1234ABCD",
        },
        {
            "uid": "Other <other-analyst@example.com>",
            "key_id": "9999",
            "fingerprint": "FFFF",
            "created_at": created,
            "keyserver": "https://keys.openpgp.org",
            "source_url": "https://keys.openpgp.org/pks/lookup?op=get&search=0x9999",
        },
    ]
    observations = map_pgp_entries(entries, "analyst@example.com")
    assert len(observations) == 1
    obs = observations[0]
    assert obs.value == "Analyst Ghost <analyst@example.com>"
    assert obs.metadata["key_created_at"] == created.isoformat()
    assert obs.metadata["association_type"] == "public_key_user_id"


def test_map_breach_metadata_minimizes_provider_data():
    payload = {
        "exposures": [
            {
                "name": "Example Breach",
                "date": "2024-01-01",
                "data_categories": ["Emails", "Passwords"] + [f"cat{i}" for i in range(20)],
                "reference": "breach-1",
                "url": "https://provider.example/breach-1",
                "password": "do-not-store",
                "raw_credentials": [{"email": "analyst@example.com", "password": "secret"}],
            }
        ]
    }
    observations = map_breach_metadata(payload, "configured_provider")
    assert len(observations) == 1
    obs = observations[0]
    assert obs.evidence_type == "breach_metadata"
    assert obs.verification_status == "reported"
    assert len(obs.metadata["data_categories"]) <= 10
    serialized = str(obs.metadata) + obs.value
    assert "do-not-store" not in serialized
    assert "secret" not in serialized
    assert "raw_credentials" not in obs.metadata


def test_to_evidence_deduplicates_clamps_and_sets_provider():
    observed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    observations = [
        Observation(
            evidence_type="public_profile",
            value=" https://example.com/profile ",
            source="gravatar",
            source_url="https://example.com/profile",
            confidence=1.7,
            verification_status="observed",
        ),
        Observation(
            evidence_type="public_profile",
            value="https://example.com/profile",
            source="gravatar",
            source_url="https://example.com/profile",
            confidence=1.7,
            verification_status="observed",
        ),
        Observation(
            evidence_type="display_name",
            value="   ",
            source="gravatar",
            source_url=None,
            confidence=0.5,
            verification_status="observed",
        ),
    ]
    evidence = to_evidence(observations, observed)
    assert len(evidence) == 1
    item = evidence[0]
    assert item.value == "https://example.com/profile"
    assert item.confidence == 1.0
    assert item.observed_at == observed
    assert item.metadata["provider"] == "gravatar"
