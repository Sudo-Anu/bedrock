from __future__ import annotations

import re
from typing import Any

from app.modules.username.normalization import DOMAIN_RE, InvalidIdentityInput, normalize_domain
from app.modules.username.schemas import IdentifierType

HANDLE_RE = re.compile(r"^@?[A-Za-z0-9][A-Za-z0-9_.-]{1,63}$")
NAME_WORD_RE = re.compile(r"^[^\W\d_][\w'’.-]*$", re.UNICODE)


def classify_identifier(value: str, *, hint_type: str | None = None) -> IdentifierType:
    """Advisory classifier for a supplied seed identifier."""
    cleaned = value.strip()
    if not cleaned:
        return "unknown"
    normalized_hint = (hint_type or "").strip().lower()
    if normalized_hint in {"username", "nickname", "handle"}:
        return "handle"
    if normalized_hint in {"name", "real_name"}:
        return "real_name"
    if normalized_hint == "organization":
        return "organization"
    if normalized_hint == "domain":
        return "domain"
    try:
        normalize_domain(cleaned)
        return "domain"
    except InvalidIdentityInput:
        pass
    if " " in cleaned:
        tokens = [token for token in cleaned.split() if token]
        alpha_tokens = [token for token in tokens if NAME_WORD_RE.match(token)]
        if len(tokens) >= 2 and len(alpha_tokens) >= 1:
            return "real_name"
    stripped = cleaned[1:] if cleaned.startswith("@") else cleaned
    if len(stripped) <= 64 and HANDLE_RE.match(cleaned):
        return "handle"
    if all(NAME_WORD_RE.match(token) for token in cleaned.split()) and len(cleaned) >= 2:
        return "real_name"
    return "unknown"


def seed_specs_from_options(value: str, input_type: str, options: dict[str, Any]) -> list[dict[str, Any]]:
    """Build seed specs from the primary value plus optional additional identifiers."""
    specs: list[dict[str, Any]] = [
        {"value": value, "hint_type": input_type if input_type != "identity" else None}
    ]
    additional = options.get("seeds") or options.get("identifiers") or []
    if isinstance(additional, str):
        additional = [additional]
    if isinstance(additional, list):
        for item in additional:
            if isinstance(item, str) and item.strip():
                specs.append({"value": item, "hint_type": None})
            elif isinstance(item, dict):
                raw_value = item.get("value")
                if isinstance(raw_value, str) and raw_value.strip():
                    hint = item.get("type") or item.get("identifier_type")
                    specs.append(
                        {
                            "value": raw_value,
                            "hint_type": str(hint) if hint else None,
                        }
                    )
    return specs
