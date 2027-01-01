from __future__ import annotations

import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DOMAIN_RE = re.compile(r"^(?!-)[a-zA-Z0-9-]{1,63}(?<!-)(\.(?!-)[a-zA-Z0-9-]{1,63}(?<!-))+$")
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{2,64}$")
HANDLE_INPUT_RE = re.compile(r"^[^\s\x00-\x1f\x7f]{2,128}$", re.UNICODE)
TEXT_INPUT_RE = re.compile(r"^[^\x00-\x1f\x7f]{2,256}$", re.UNICODE)
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
PHONE_RE = re.compile(r"^\+?[0-9\s().-]{6,24}$")


def validate_input(input_type: str, value: str) -> tuple[bool, str | None]:
    """Basic input validation before orchestration. Keeps validation conservative."""
    cleaned = value.strip()
    if not cleaned:
        return False, "Value is required."
    if len(cleaned) > 512:
        return False, "Value is too long (max 512 characters)."

    if input_type == "email":
        if not EMAIL_RE.match(cleaned):
            return False, "Enter a valid email address, for example analyst@example.com."
        return True, None
    if input_type == "domain":
        if not DOMAIN_RE.match(cleaned):
            return False, "Enter a valid domain, for example example.com."
        return True, None
    if input_type == "username":
        if CONTROL_RE.search(cleaned) or not HANDLE_INPUT_RE.match(cleaned):
            return False, "Usernames may contain letters, numbers and punctuation (2-128 chars, no spaces)."
        return True, None
    if input_type == "nickname":
        if CONTROL_RE.search(cleaned) or not TEXT_INPUT_RE.match(cleaned):
            return False, "Nicknames must be 2-128 characters without control characters."
        return True, None
    if input_type == "name":
        if CONTROL_RE.search(cleaned) or not TEXT_INPUT_RE.match(cleaned):
            return False, "Names must be 2-256 characters without control characters."
        return True, None
    if input_type == "identity":
        if CONTROL_RE.search(cleaned) or not TEXT_INPUT_RE.match(cleaned):
            return False, "Identity values must be 2-256 characters without control characters."
        return True, None
    if input_type == "phone":
        digits = [c for c in cleaned if c.isdigit()]
        if not PHONE_RE.match(cleaned) or len(digits) < 7:
            return False, "Enter a phone number in international format, for example +14155550123."
        return True, None
    if input_type == "image":
        if len(cleaned) < 3:
            return False, "Provide an image filename or reference."
        return True, None
    return False, f"Unsupported input type '{input_type}'."
