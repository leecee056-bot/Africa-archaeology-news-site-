"""Keyword matching filters (whole-word, case-insensitive)."""

from __future__ import annotations

import re
from functools import lru_cache

from src.models import Item

VALID_MODES = frozenset({"none", "archaeology_only", "africa_and_archaeology"})

# Ambiguous Africa terms: only count when archaeology context is also present.
# Georgia is intentionally absent from keywords.yaml (left out per BRIEF §7).
AMBIGUOUS_AFRICA_TERMS = frozenset({"chad", "guinea", "niger"})

# Phrases that should block an otherwise-matching ambiguous term.
_AMBIGUOUS_BLOCKING_PHRASES: dict[str, tuple[str, ...]] = {
    "guinea": ("guinea pig",),
}


@lru_cache(maxsize=512)
def _term_regex(term: str) -> re.Pattern[str]:
    """Compile a whole-word / whole-phrase pattern for one keyword."""
    parts = [re.escape(part) for part in term.strip().split() if part]
    if not parts:
        # Never matches.
        return re.compile(r"(?!x)x")
    body = r"\s+".join(parts)
    # Use lookarounds instead of \b so apostrophes in terms like
    # Côte d'Ivoire still behave predictably at edges.
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def _contains_term(text: str, term: str) -> bool:
    return _term_regex(term).search(text) is not None


def _matches_any(text: str, terms: list[str]) -> bool:
    return any(_contains_term(text, term) for term in terms)


def _africa_term_matches(text: str, africa_terms: list[str], has_archaeology: bool) -> bool:
    """Return True if text matches an Africa term under ambiguity rules."""
    for term in africa_terms:
        if not _contains_term(text, term):
            continue
        key = term.strip().lower()
        if key in AMBIGUOUS_AFRICA_TERMS:
            blocked = False
            for phrase in _AMBIGUOUS_BLOCKING_PHRASES.get(key, ()):
                if _contains_term(text, phrase):
                    blocked = True
                    break
            if blocked:
                continue
            # Require archaeology context for ambiguous country/name terms.
            if not has_archaeology:
                continue
        return True
    return False


def matches_keywords(
    item: Item,
    africa_terms: list[str],
    archaeology_terms: list[str],
    exclusions: list[str],
    mode: str,
) -> bool:
    """Return True if the item passes the configured filter mode.

    Modes:
      - none: keep everything (still apply exclusions)
      - archaeology_only: must match an archaeology term
      - africa_and_archaeology: must match at least one term from each list

    Matching is whole-word / whole-phrase and case-insensitive against
    title + snippet. Exclusion hits always drop the item.
    """
    if mode not in VALID_MODES:
        raise ValueError(
            f"Unknown filter mode: {mode!r}. Valid: {', '.join(sorted(VALID_MODES))}"
        )

    text = f"{item.title or ''} {item.snippet or ''}"

    if exclusions and _matches_any(text, exclusions):
        return False

    if mode == "none":
        return True

    has_archaeology = _matches_any(text, archaeology_terms)

    if mode == "archaeology_only":
        return has_archaeology

    # africa_and_archaeology
    if not has_archaeology:
        return False
    return _africa_term_matches(text, africa_terms, has_archaeology=True)
