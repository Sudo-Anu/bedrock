from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class VariantRecord:
    value: str
    transformation_rule: str
    parent_value: str
    generated_by: str = "variant"
    seed: bool = False


def _dedupe(values: list[VariantRecord], max_variants: int, original: str) -> list[VariantRecord]:
    seen = {original.strip().casefold()}
    result: list[VariantRecord] = []
    for item in values:
        key = item.value.strip().casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= max_variants:
            break
    return result


def _has_clear_tokens(handle: str) -> bool:
    if re.search(r"[\s_.\-]", handle):
        return True
    # camelCase / PascalCase boundaries
    return bool(re.search(r"[a-z][A-Z]", handle))


def generate_handle_variants(
    handle: str,
    *,
    mode: str = "auto",
    max_variants: int = 12,
    field_keywords: list[str] | None = None,
    allow_suffixes: bool = False,
    numeric_suffixes: list[str] | None = None,
    visible_source_pattern: bool = False,
) -> list[VariantRecord]:
    """Generate deterministic, bounded, explainable handle variants."""
    cleaned = handle.strip()
    if not cleaned or mode == "off" or max_variants <= 0:
        return []
    expanded: list[VariantRecord] = []

    def add(value: str, rule: str) -> None:
        if value.strip() and value.strip().casefold() != cleaned.casefold():
            expanded.append(VariantRecord(value=value.strip(), transformation_rule=rule, parent_value=cleaned))

    # 1. Low-risk separator substitutions.
    if "_" in cleaned:
        add(cleaned.replace("_", "-"), "replace_underscore_with_hyphen")
        add(cleaned.replace("_", "."), "replace_underscore_with_dot")
    if "-" in cleaned:
        add(cleaned.replace("-", "_"), "replace_hyphen_with_underscore")
        add(cleaned.replace("-", "."), "replace_hyphen_with_dot")
    if "." in cleaned:
        add(cleaned.replace(".", "_"), "replace_dot_with_underscore")
        add(cleaned.replace(".", "-"), "replace_dot_with_hyphen")
    if any(sep in cleaned for sep in ("_", "-", ".")):
        add(re.sub(r"[_.\-]", "", cleaned), "remove_separators")

    # 2. Insert a separator only when the handle has clear word boundaries.
    if _has_clear_tokens(cleaned):
        if re.search(r"[a-z][A-Z]", cleaned):
            camel = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", cleaned).casefold()
            add(camel, "camel_to_snake")
            add(camel.replace("_", ".", 1), "camel_to_dotted")

    # 3. Professional suffix variants only when context or explicit opt-in allows them.
    keywords = {keyword.casefold() for keyword in (field_keywords or [])}
    context_allows_suffix = allow_suffixes or any(
        token in keyword
        for keyword in keywords
        for token in ("dev", "developer", "software", "security", "cyber", "sec", "engineer")
    )
    if context_allows_suffix:
        lowered = cleaned.casefold()
        for suffix in ("dev", "sec"):
            if not lowered.endswith(suffix) and not lowered.startswith(suffix):
                add(f"{cleaned}_{suffix}", f"append_{suffix}_suffix")
        if not lowered.startswith("0x"):
            add(f"0x{cleaned}", "prefix_0x")

    # 4. Numeric suffixes only with explicit opt-in or observed source pattern.
    if numeric_suffixes and (visible_source_pattern or allow_suffixes):
        for suffix in numeric_suffixes[:4]:
            numeric = str(suffix).strip()
            if numeric and not cleaned.endswith(numeric):
                add(f"{cleaned}{numeric}", "append_observed_numeric_suffix")

    return _dedupe(expanded, max_variants, cleaned)


def _name_tokens(name: str) -> tuple[str, str] | None:
    cleaned = re.sub(r"\s+", " ", name.strip())
    if not cleaned:
        return None
    tokens = [token for token in re.split(r"[\s]+", cleaned) if token]
    suffixes = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "phd", "md"}
    core = [token for token in tokens if token.casefold() not in suffixes]
    if not core:
        return None
    first = core[0]
    last = core[-1]
    if len(core) == 1:
        return None
    return first, last


def _ascii_fold_token(token: str) -> str:
    # Keep common Latin accents readable as handles without aggressive transliteration.
    replacements = {
        "á": "a",
        "à": "a",
        "ä": "a",
        "â": "a",
        "ã": "a",
        "å": "a",
        "é": "e",
        "è": "e",
        "ë": "e",
        "ê": "e",
        "í": "i",
        "ì": "i",
        "ï": "i",
        "î": "i",
        "ó": "o",
        "ò": "o",
        "ö": "o",
        "ô": "o",
        "õ": "o",
        "ú": "u",
        "ù": "u",
        "ü": "u",
        "û": "u",
        "ñ": "n",
        "ç": "c",
    }
    lowered = token.casefold()
    result = "".join(replacements.get(ch, ch) for ch in lowered)
    result = re.sub(r"[^\w]", "", result, flags=re.UNICODE)
    return result


def generate_name_variants(
    name: str,
    *,
    has_anchor: bool,
    mode: str = "auto",
    max_variants: int = 12,
    allow_initials: bool = False,
) -> list[VariantRecord]:
    """Generate bounded name-format permutations under anchor/opt-in policy."""
    cleaned = re.sub(r"\s+", " ", name.strip())
    if not cleaned or mode == "off" or max_variants <= 0:
        return []
    # Auto mode is conservative for real names and requires an anchor.
    if mode == "auto" and not has_anchor:
        return []
    if not has_anchor and not allow_initials and mode != "on":
        return []
    tokens = _name_tokens(cleaned)
    if not tokens:
        return []
    first, last = (_ascii_fold_token(token) for token in tokens)
    if not first or not last:
        return []
    candidates = [
        VariantRecord(f"{first}{last}", "name_firstlast", cleaned),
        VariantRecord(f"{first}.{last}", "name_first_dot_last", cleaned),
        VariantRecord(f"{first}_{last}", "name_first_underscore_last", cleaned),
        VariantRecord(f"{last}{first}", "name_lastfirst", cleaned),
        VariantRecord(f"{last}_{first}", "name_last_underscore_first", cleaned),
        VariantRecord(f"{last}.{first}", "name_last_dot_first", cleaned),
        VariantRecord(f"{first[0]}{last}", "name_first_initial_last", cleaned),
    ]
    if allow_initials:
        candidates.append(VariantRecord(f"{first[0]}{last[0]}", "name_initials", cleaned))
    return _dedupe(candidates, max_variants, cleaned)
