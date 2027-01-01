from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.modules.username.schemas import IdentifierType

DOMAIN_RE = re.compile(r"^(?!-)[a-zA-Z0-9-]{1,63}(?<!-)(\.(?!-)[a-zA-Z0-9-]{1,63}(?<!-))+$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


class InvalidIdentityInput(ValueError):
    """Raised when an identity seed cannot be normalized safely."""


@dataclass(frozen=True)
class NormalizedValue:
    original: str
    normalized: str
    comparison: str


def _strip_validate(raw: str, max_length: int) -> str:
    if not isinstance(raw, str):
        raise InvalidIdentityInput("Identity value must be a string.")
    if CONTROL_RE.search(raw):
        raise InvalidIdentityInput("Identity value contains control characters.")
    cleaned = unicodedata.normalize("NFKC", raw).strip()
    if not cleaned:
        raise InvalidIdentityInput("Identity value is empty.")
    if len(cleaned) > max_length:
        raise InvalidIdentityInput(f"Identity value is too long (max {max_length} characters).")
    return cleaned


def normalize_handle(raw: str, max_length: int = 128) -> NormalizedValue:
    """Normalize a handle for comparison while preserving display spelling and punctuation."""
    original = raw.strip() if isinstance(raw, str) else raw
    cleaned = _strip_validate(raw, max_length)
    # Preserve punctuation and casing in the display/normalized form; only NFKC + trim.
    return NormalizedValue(
        original=original,
        normalized=cleaned,
        comparison=cleaned.casefold(),
    )


def normalize_name(raw: str, max_length: int = 256) -> NormalizedValue:
    """Normalize Unicode/whitespace in a real name without dropping words or accents."""
    original = raw.strip() if isinstance(raw, str) else raw
    cleaned = _strip_validate(raw, max_length)
    collapsed = re.sub(r"\s+", " ", cleaned)
    return NormalizedValue(
        original=original,
        normalized=collapsed,
        comparison=collapsed.casefold(),
    )


def normalize_domain(raw: str, max_length: int = 253) -> NormalizedValue:
    original = raw.strip() if isinstance(raw, str) else raw
    cleaned = _strip_validate(raw, max_length)
    candidate = cleaned
    if "://" in candidate:
        candidate = candidate.split("://", 1)[1]
    candidate = candidate.split("/", 1)[0].split("@")[-1].split(":", 1)[0]
    try:
        ascii_domain = candidate.lower().encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        ascii_domain = candidate.casefold()
    if not DOMAIN_RE.match(ascii_domain):
        raise InvalidIdentityInput("Domain anchor is not valid.")
    return NormalizedValue(
        original=original,
        normalized=ascii_domain,
        comparison=ascii_domain,
    )


def normalize_identifier(
    raw: str,
    identifier_type: IdentifierType,
    *,
    max_handle_length: int = 128,
    max_name_length: int = 256,
) -> NormalizedValue:
    if identifier_type in {"handle", "unknown"}:
        return normalize_handle(raw, max_length=max_handle_length)
    if identifier_type == "real_name":
        return normalize_name(raw, max_length=max_name_length)
    if identifier_type == "domain":
        return normalize_domain(raw)
    return normalize_handle(raw, max_length=max_handle_length)


def comparison_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()
