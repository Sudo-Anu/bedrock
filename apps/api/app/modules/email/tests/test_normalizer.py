from __future__ import annotations

import pytest

from app.modules.email.normalizer import (
    InvalidEmailError,
    cache_key,
    extract_domain,
    normalize_email,
    redacted_email_ref,
)


def test_normalize_email_trims_and_lowercases_domain():
    address = normalize_email("  Analyst@EXAMPLE.COM  ")
    assert address.original == "Analyst@EXAMPLE.COM"
    assert address.normalized == "Analyst@example.com"
    assert address.local_part == "Analyst"
    assert address.domain == "example.com"


def test_normalize_email_idna_domain():
    address = normalize_email("user@bücher.example")
    assert address.domain == "xn--bcher-kva.example"
    assert address.normalized == "user@xn--bcher-kva.example"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "not-an-email",
        "a@b",
        "a@@b.com",
        "a b@example.com",
        "a@example .com",
        "a@-example.com",
        "a@example-.com",
        "@example.com",
        "user@",
        "x" * 65 + "@example.com",
    ],
)
def test_invalid_email_rejected(value: str):
    with pytest.raises(InvalidEmailError):
        normalize_email(value)


def test_extract_domain_accepts_email_or_domain():
    assert extract_domain("Analyst@Example.COM") == "example.com"
    assert extract_domain(" Example.COM ") == "example.com"


def test_cache_key_is_hashed_and_deterministic():
    first = cache_key("gravatar", "Analyst@example.com", "1", {"a": 1, "b": 2})
    second = cache_key("gravatar", "Analyst@example.com", "1", {"b": 2, "a": 1})
    assert first == second
    assert "analyst@example.com" not in first.lower()
    assert first.startswith("email:gravatar:v1:")
    assert first != cache_key("github_public", "Analyst@example.com", "1", {"a": 1, "b": 2})
    assert first != cache_key("gravatar", "Analyst@example.com", "2", {"a": 1, "b": 2})
    assert first != cache_key("gravatar", "Analyst@example.com", "1", {"a": 99})
    assert cache_key("gravatar", "Analyst@example.com") != cache_key(
        "gravatar", "analyst@example.com"
    )


def test_redacted_email_ref_never_contains_address():
    ref = redacted_email_ref("analyst@example.com")
    assert ref.startswith("email:")
    assert "analyst" not in ref
    assert "example.com" not in ref
