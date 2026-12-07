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

# Soft archaeology/culture terms that appear in keywords.yaml but are not enough
# alone (tourism, lifestyle, business, and generic "ancient X" noise). An item
# must also match at least one stronger dig/fossil/site/tech term.
WEAK_ARCHAEOLOGY_TERMS = frozenset(
    {
        "ancient",
        "prehistoric",
        "prehistory",
        "medieval",
        "mediaeval",
        "middle ages",
        "early modern",
        "antiquity",
        "classical antiquity",
        "late antiquity",
        "heritage site",
        "heritage sites",
        "ruin",
        "ruins",
        "temple",
        "temples",
        "anthropology",
        "anthropological",
        "anthropologist",
        "anthropologists",
        "ethnography",
        "ethnographic",
        "ethnographer",
        "oral history",
        "oral histories",
        "oral tradition",
        "cultural anthropology",
        "social anthropology",
        "indigenous knowledge",
        "traditional knowledge",
        "museum repatriation",
        "artefact repatriation",
        "artifact repatriation",
        "historical archaeology",
        "colonial archaeology",
        "post-medieval",
    }
)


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


def _matched_terms(text: str, terms: list[str]) -> list[str]:
    return [term for term in terms if _contains_term(text, term)]


def has_strong_archaeology_signal(text: str, archaeology_terms: list[str]) -> bool:
    """True when at least one non-weak archaeology keyword matches."""
    matched = _matched_terms(text, archaeology_terms)
    if not matched:
        return False
    return any(term.strip().casefold() not in WEAK_ARCHAEOLOGY_TERMS for term in matched)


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


def build_source_filter_modes(
    sources_doc: dict | None = None,
    scholars_doc: dict | None = None,
) -> dict[str, str]:
    """Map source/scholar display names to their configured filter modes."""
    modes: dict[str, str] = {}
    for entry in (sources_doc or {}).get("sources") or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        mode = str(entry.get("filter") or "africa_and_archaeology")
        modes[name] = mode if mode in VALID_MODES else "africa_and_archaeology"
    for entry in (scholars_doc or {}).get("scholars") or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        mode = str(entry.get("filter") or "archaeology_only")
        modes[name] = mode if mode in VALID_MODES else "africa_and_archaeology"
    return modes


def build_source_exclusion_overlays(
    sources_doc: dict | None = None,
    scholars_doc: dict | None = None,
) -> dict[str, list[str]]:
    """Map source/scholar names to optional per-source exclusion overlays."""
    overlays: dict[str, list[str]] = {}
    for bucket, key in (
        ((sources_doc or {}).get("sources") or [], "name"),
        ((scholars_doc or {}).get("scholars") or [], "name"),
    ):
        for entry in bucket:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get(key) or "").strip()
            raw = entry.get("exclusions") or []
            if not name or not isinstance(raw, list):
                continue
            terms = [str(term).strip() for term in raw if str(term).strip()]
            if terms:
                overlays[name] = terms
    return overlays


def build_source_weights(
    sources_doc: dict | None = None,
    scholars_doc: dict | None = None,
) -> dict[str, int]:
    """Map source/scholar names to optional priority weights (higher wins ties)."""
    weights: dict[str, int] = {}
    for bucket in (
        (sources_doc or {}).get("sources") or [],
        (scholars_doc or {}).get("scholars") or [],
    ):
        for entry in bucket:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            raw = entry.get("weight", entry.get("priority", 0))
            try:
                weights[name] = int(raw)
            except (TypeError, ValueError):
                weights[name] = 0
    return weights


def merged_exclusions(
    global_exclusions: list[str],
    source_name: str | None = None,
    overlays: dict[str, list[str]] | None = None,
) -> list[str]:
    """Combine global exclusions with an optional per-source overlay."""
    combined = list(global_exclusions or [])
    if source_name and overlays:
        combined.extend(overlays.get(source_name.strip(), []) or [])
    return combined


def filter_stored_items(
    items: list[Item],
    africa_terms: list[str],
    archaeology_terms: list[str],
    exclusions: list[str],
    source_modes: dict[str, str] | None = None,
    *,
    exclusion_overlays: dict[str, list[str]] | None = None,
    default_mode: str = "africa_and_archaeology",
) -> tuple[list[Item], int]:
    """Re-apply keyword filters to persisted items.

    Unknown / removed sources (e.g. dropped Near East channels) fall back to
    ``default_mode`` so stale junk is purged on the next run. Returns
    ``(kept_items, removed_count)``. Resilient: a single bad row is skipped.
    """
    modes = source_modes or {}
    overlays = exclusion_overlays or {}
    fallback = default_mode if default_mode in VALID_MODES else "africa_and_archaeology"
    kept: list[Item] = []
    removed = 0
    for item in items:
        try:
            source_name = (item.source or "").strip()
            mode = modes.get(source_name, fallback)
            if mode not in VALID_MODES:
                mode = fallback
            effective = merged_exclusions(exclusions, source_name, overlays)
            if matches_keywords(
                item, africa_terms, archaeology_terms, effective, mode
            ):
                kept.append(item)
            else:
                removed += 1
        except Exception:  # noqa: BLE001 — never abort a store update on one row
            removed += 1
    return kept, removed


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

    # Bare soft terms (ancient / anthropology / heritage site / …) are not enough.
    has_archaeology = has_strong_archaeology_signal(text, archaeology_terms)

    if mode == "archaeology_only":
        return has_archaeology

    # africa_and_archaeology
    if not has_archaeology:
        return False
    return _africa_term_matches(text, africa_terms, has_archaeology=True)
