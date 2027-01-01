from __future__ import annotations

import re
from dataclasses import dataclass

from app.modules.username.schemas import HandleUniqueness, UniquenessBand

MODEL_VERSION = "identity-uniqueness-v1"
LEXICON_VERSION = "local-common-lexicon-2027-01"

# A small, versioned local wordlist used only to avoid rewarding common handles.
COMMON_HANDLES = {
    "alex",
    "admin",
    "alice",
    "anna",
    "bob",
    "charlie",
    "david",
    "emma",
    "ghost",
    "ghost_analyst",
    "guest",
    "john",
    "jordan",
    "james",
    "jane",
    "jessica",
    "kate",
    "kevin",
    "lisa",
    "maria",
    "michael",
    "mike",
    "paul",
    "sarah",
    "sam",
    "test",
    "user",
}

COMMON_WORDS = {
    "admin",
    "analyst",
    "art",
    "blog",
    "code",
    "coder",
    "dev",
    "developer",
    "digital",
    "gaming",
    "ghost",
    "info",
    "john",
    "jane",
    "james",
    "michael",
    "mike",
    "music",
    "news",
    "official",
    "photo",
    "real",
    "sam",
    "security",
    "sec",
    "tech",
    "the",
    "user",
    "web",
}

SEPARATORS = {"_", "-", "."}
COMMON_SUFFIXES = ("dev", "sec", "0x")


@dataclass(frozen=True)
class Lexicon:
    common_handles: frozenset[str]
    common_words: frozenset[str]
    version: str = LEXICON_VERSION


DEFAULT_LEXICON = Lexicon(frozenset(COMMON_HANDLES), frozenset(COMMON_WORDS))


def _band(score: float) -> UniquenessBand:
    if score <= 0.29:
        return "low"
    if score <= 0.59:
        return "moderate"
    if score <= 0.79:
        return "distinctive"
    return "high"


def _tokens(handle: str) -> list[str]:
    parts = re.split(r"[\s_.\-]+", handle.casefold())
    return [part for part in parts if part]


def _length_signal(length: int) -> float:
    # Grow gradually with length, but cap so long random strings are not automatic gold.
    return round(min(1.0, max(0.0, length / 14.0)), 4)


def _character_pattern_signal(handle: str) -> float:
    if not handle:
        return 0.0
    letters = sum(1 for ch in handle if ch.isalpha())
    digits = sum(1 for ch in handle if ch.isdigit())
    separators = sum(1 for ch in handle if ch in SEPARATORS)
    other = len(handle) - letters - digits - separators
    classes = sum(1 for count in (letters, digits, separators, other) if count > 0)
    signal = 0.12
    if classes >= 2:
        signal += 0.20
    if classes >= 3:
        signal += 0.18
    if letters and digits:
        signal += 0.14
    if separators:
        signal += 0.08
    unique_ratio = len(set(handle.casefold())) / len(handle)
    signal += 0.12 * unique_ratio
    # Highly repetitive patterns remain less distinctive.
    if len(set(handle.casefold())) <= 2 and len(handle) > 3:
        signal = min(signal, 0.25)
    return round(min(0.80, max(0.0, signal)), 4)


def _rarity_signal(handle: str, lexicon: Lexicon) -> float:
    folded = handle.casefold()
    if folded in lexicon.common_handles:
        return 0.0
    tokens = _tokens(folded)
    if not tokens:
        return 0.0
    letters = sum(1 for ch in folded if ch.isalpha())
    digits = sum(1 for ch in folded if ch.isdigit())
    symbols = len(folded) - letters - digits
    # Numeric/symbol-heavy strings are common patterns, not inherently rare.
    if letters == 0:
        return 0.10
    if digits + symbols > letters:
        return 0.15
    common_token_count = sum(1 for token in tokens if token in lexicon.common_words)
    if common_token_count == len(tokens):
        return 0.10
    if common_token_count > 0:
        # A common word plus digits/symbols is still a common pattern, not rare.
        return 0.25
    if len(folded) <= 3:
        return 0.15
    has_digits = any(token.isdigit() for token in tokens)
    has_mixed_token = any(
        any(ch.isalpha() for ch in token) and any(ch.isdigit() for ch in token)
        for token in tokens
    )
    if has_mixed_token or (has_digits and any(len(token) >= 4 for token in tokens)):
        return 0.65
    if any(len(token) >= 6 for token in tokens):
        return 0.50
    return 0.35


def _collision_signal(collision_count: int) -> float:
    if collision_count <= 1:
        return 0.70
    return round(max(0.0, 0.70 - 0.22 * (collision_count - 1)), 4)


def analyze_handle(
    handle: str,
    *,
    collision_count: int = 0,
    generated_variant: bool = False,
    lexicon: Lexicon = DEFAULT_LEXICON,
) -> HandleUniqueness:
    cleaned = handle.strip()
    length_signal = _length_signal(len(cleaned))
    char_signal = _character_pattern_signal(cleaned)
    rarity_signal = _rarity_signal(cleaned, lexicon)
    collision_signal = _collision_signal(collision_count)
    score = (
        0.25 * length_signal
        + 0.20 * char_signal
        + 0.35 * rarity_signal
        + 0.20 * collision_signal
    )
    if generated_variant:
        score *= 0.85
    score = round(max(0.0, min(1.0, score)), 4)
    return HandleUniqueness(
        score=score,
        band=_band(score),
        length_signal=length_signal,
        character_pattern_signal=char_signal,
        rarity_signal=rarity_signal,
        collision_signal=collision_signal,
        collision_count=collision_count,
        model_version=MODEL_VERSION,
    )


def uniqueness_band(score_or_band: HandleUniqueness | str | None) -> str:
    if isinstance(score_or_band, HandleUniqueness):
        return score_or_band.band
    if isinstance(score_or_band, str) and score_or_band in {
        "low",
        "moderate",
        "distinctive",
        "high",
    }:
        return score_or_band
    return "moderate"
