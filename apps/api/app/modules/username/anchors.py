from __future__ import annotations

from typing import Any

from app.modules.username.normalization import (
    InvalidIdentityInput,
    comparison_key,
    normalize_domain,
    normalize_handle,
    normalize_name,
)
from app.modules.username.schemas import IdentityAnchor

ANCHOR_STRENGTHS: dict[str, float] = {
    "direct_cross_link": 1.00,
    "known_profile_url": 0.90,
    "user_profile_url": 0.90,
    "domain": 0.90,
    "known_handle": 0.75,
    "organization": 0.55,
    "school_or_company": 0.55,
    "field_keyword": 0.30,
    "public_location": 0.20,
}


class AnchorManager:
    """Stores user-supplied and verified-public-profile anchors with strength metadata."""

    def __init__(self) -> None:
        self._anchors: list[IdentityAnchor] = []
        self._seen: set[tuple[str, str]] = set()
        self._counter = 0

    def _next_id(self, prefix: str = "anchor") -> str:
        self._counter += 1
        return f"{prefix}_{self._counter}"

    def add(
        self,
        anchor_type: str,
        value: str,
        *,
        source: str = "user",
        source_url: str | None = None,
        strength: float | None = None,
        anchor_id: str | None = None,
        max_handle_length: int = 128,
        max_name_length: int = 256,
    ) -> IdentityAnchor | None:
        cleaned = value.strip()
        if not cleaned:
            return None
        canonical_type = anchor_type.strip().lower().replace(" ", "_")
        try:
            if canonical_type in {"domain"}:
                normalized = normalize_domain(cleaned).normalized
            elif canonical_type in {"known_profile_url", "profile_url", "public_profile_url"}:
                normalized = cleaned.rstrip("/")
            elif canonical_type in {"organization", "school_or_company", "field_keyword", "public_location"}:
                normalized = normalize_name(cleaned, max_length=max_name_length).normalized
            else:
                normalized = normalize_handle(cleaned, max_length=max_handle_length).normalized
        except InvalidIdentityInput:
            return None
        comparison = comparison_key(normalized)
        key = (canonical_type, comparison)
        if key in self._seen:
            return None
        self._seen.add(key)
        anchor = IdentityAnchor(
            anchor_id=anchor_id or self._next_id(),
            anchor_type=canonical_type,
            value=cleaned,
            normalized_value=normalized,
            source=source,  # type: ignore[arg-type]
            source_url=source_url,
            strength=strength if strength is not None else ANCHOR_STRENGTHS.get(canonical_type, 0.30),
        )
        self._anchors.append(anchor)
        return anchor

    def add_options(
        self,
        anchors: dict[str, Any] | None,
        *,
        max_handle_length: int = 128,
        max_name_length: int = 256,
    ) -> None:
        if not isinstance(anchors, dict):
            return
        mapping = {
            "real_name": "real_name",
            "known_handles": "known_handle",
            "profile_urls": "known_profile_url",
            "known_profile_urls": "known_profile_url",
            "organization": "organization",
            "school_or_company": "school_or_company",
            "domain": "domain",
            "public_location_anchor": "public_location",
            "field_keywords": "field_keyword",
        }
        for option_key, anchor_type in mapping.items():
            raw = anchors.get(option_key)
            if raw is None:
                continue
            values = raw if isinstance(raw, list) else [raw]
            for item in values:
                if isinstance(item, dict):
                    value = item.get("value")
                    if isinstance(value, str):
                        self.add(
                            str(item.get("type") or anchor_type),
                            value,
                            source="user",
                            source_url=item.get("source_url"),
                            max_handle_length=max_handle_length,
                            max_name_length=max_name_length,
                        )
                elif isinstance(item, str) and item.strip():
                    self.add(
                        anchor_type,
                        item,
                        source="user",
                        max_handle_length=max_handle_length,
                        max_name_length=max_name_length,
                    )

    def add_verified_cross_link(
        self,
        value: str,
        *,
        source_url: str,
        anchor_type: str = "direct_cross_link",
        excerpt: str | None = None,
    ) -> IdentityAnchor | None:
        anchor = self.add(
            anchor_type,
            value,
            source="verified_public_profile",
            source_url=source_url,
            strength=ANCHOR_STRENGTHS.get(anchor_type, 1.0),
        )
        if anchor and excerpt:
            # Excerpt is retained on the originating evidence record; anchors stay minimal.
            pass
        return anchor

    def all(self) -> list[IdentityAnchor]:
        return list(self._anchors)

    def by_type(self, *anchor_types: str) -> list[IdentityAnchor]:
        wanted = set(anchor_types)
        return [anchor for anchor in self._anchors if anchor.anchor_type in wanted]

    def sorted_strong_first(self) -> list[IdentityAnchor]:
        return sorted(self._anchors, key=lambda anchor: (-anchor.strength, anchor.anchor_id))

    def has_any(self) -> bool:
        return bool(self._anchors)

    def has_useful_anchor(self) -> bool:
        return any(
            anchor.strength >= ANCHOR_STRENGTHS["field_keyword"]
            and anchor.anchor_type not in {"real_name"}
            for anchor in self._anchors
        )
