from __future__ import annotations

import re

from app.modules.username.schemas import ExistenceState

EXISTENCE_CONFIDENCE: dict[str, float | None] = {
    "confirmed": 1.00,
    "not_found": 0.00,
    "indeterminate": 0.30,
    "restricted": 0.40,
    "rate_limited": None,
    "unavailable": None,
    "timeout": None,
    "invalid_result": 0.00,
}

SOFT_404_MARKERS = (
    "page not found",
    "user not found",
    "profile not found",
    "account not found",
    "doesn't exist",
    "does not exist",
    "no such user",
    "sorry, nobody on reddit goes by that name",
)

LOGIN_WALL_MARKERS = (
    "sign in to continue",
    "log in to continue",
    "login required",
    "please log in",
    "please sign in",
    "captcha",
    "verify you are human",
    "access denied",
)


def existence_confidence(state: str) -> float | None:
    return EXISTENCE_CONFIDENCE.get(state, None)


def classify_fetch_status(status: str, *, api_target: bool = False) -> ExistenceState:
    mapping: dict[str, ExistenceState] = {
        "ok": "confirmed",
        "not_found": "not_found",
        "indeterminate": "indeterminate",
        "restricted": "restricted",
        "rate_limited": "rate_limited",
        "unavailable": "unavailable",
        "timeout": "timeout",
        "invalid_result": "invalid_result",
        "failed": "invalid_result",
        "skipped": "indeterminate",
    }
    if status == "not_found" and not api_target:
        return "indeterminate"
    return mapping.get(status, "indeterminate")


def detect_soft_404(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.casefold()
    return any(marker in lowered for marker in SOFT_404_MARKERS)


def detect_login_wall(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.casefold()
    return any(marker in lowered for marker in LOGIN_WALL_MARKERS)


def validate_expected_page(
    *,
    status_code: int | None,
    final_url: str | None,
    content_type: str,
    text: str | None,
    expected_markers: tuple[str, ...] = (),
    expected_hosts: set[str] | None = None,
) -> ExistenceState:
    """Classify a generic public-page response without confusing failures with absence."""
    if status_code is None:
        return "unavailable"
    if status_code in (401, 403):
        return "restricted"
    if status_code == 429:
        return "rate_limited"
    if status_code == 404:
        return "not_found" if detect_soft_404(text) or expected_markers else "indeterminate"
    if status_code >= 500:
        return "unavailable"
    if status_code >= 400:
        return "invalid_result"
    if not text:
        return "invalid_result"
    if detect_login_wall(text):
        return "restricted"
    if detect_soft_404(text):
        return "invalid_result"
    if "text/html" not in content_type.lower() and content_type:
        return "invalid_result"
    if final_url and expected_hosts:
        from urllib.parse import urlparse

        host = (urlparse(final_url).hostname or "").lower()
        if host not in expected_hosts:
            return "invalid_result"
    lowered = text.casefold()
    if expected_markers and not any(marker.casefold() in lowered for marker in expected_markers):
        return "invalid_result"
    return "confirmed"


def looks_like_profile_marker(text: str | None) -> bool:
    if not text:
        return False
    return bool(re.search(r"<title[^>]*>.+?</title>", text, re.I | re.S))
