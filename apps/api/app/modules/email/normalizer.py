from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DOMAIN_LABEL_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class InvalidEmailError(ValueError):
    """Raised when input cannot be normalized as an email address."""


@dataclass(frozen=True)
class EmailAddress:
    original: str
    normalized: str
    local_part: str
    domain: str


def normalize_email(raw: str) -> EmailAddress:
    """Validate and conservatively normalize an email address.

    - Trims surrounding whitespace.
    - Preserves local-part case (local parts are not assumed case-insensitive).
    - Lowercases and IDNA-encodes the domain for lookups.
    - Keeps the original trimmed value for display-only use.
    """
    if not isinstance(raw, str):
        raise InvalidEmailError("Email value must be a string.")
    original = raw.strip()
    if not original or len(original) > 254:
        raise InvalidEmailError("Email value is empty or too long.")
    if original.count("@") != 1 or not EMAIL_RE.match(original):
        raise InvalidEmailError("Email syntax is invalid.")

    local_part, domain_raw = original.rsplit("@", 1)
    if not local_part or len(local_part) > 64 or any(ch.isspace() for ch in local_part):
        raise InvalidEmailError("Email local part is invalid.")
    if not domain_raw or any(ch.isspace() for ch in domain_raw):
        raise InvalidEmailError("Email domain is invalid.")

    try:
        domain_ascii = domain_raw.lower().encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError) as exc:
        raise InvalidEmailError("Email domain cannot be IDNA-encoded.") from exc

    labels = domain_ascii.split(".")
    if len(labels) < 2 or any(not DOMAIN_LABEL_RE.match(label) for label in labels):
        raise InvalidEmailError("Email domain is invalid.")

    normalized = f"{local_part}@{domain_ascii}"
    return EmailAddress(
        original=original,
        normalized=normalized,
        local_part=local_part,
        domain=domain_ascii,
    )


def extract_domain(value: str) -> str:
    """Return the normalized domain, accepting either an email or a bare domain."""
    cleaned = value.strip()
    if "@" in cleaned:
        return normalize_email(cleaned).domain
    try:
        return cleaned.lower().encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        return cleaned.lower()


def cache_key(
    resolver: str,
    normalized_email: str,
    version: str = "1",
    options: dict[str, Any] | None = None,
) -> str:
    """Build a privacy-preserving cache key from normalized email, resolver, version, options."""
    email_digest = hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()
    options_serialized = json.dumps(options or {}, sort_keys=True, default=str)
    options_digest = hashlib.sha256(options_serialized.encode("utf-8")).hexdigest()[:16]
    return f"email:{resolver}:v{version}:{email_digest}:{options_digest}"


def redacted_email_ref(normalized_email: str) -> str:
    """Safe correlation reference for logs (never the raw address)."""
    return "email:" + hashlib.sha256(normalized_email.lower().encode("utf-8")).hexdigest()[:10]
