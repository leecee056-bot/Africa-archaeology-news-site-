"""Keyword matching filters.

Phase 1 stub — implemented in Phase 2.
"""

from __future__ import annotations

from src.models import Item


def matches_keywords(
    item: Item,
    africa_terms: list[str],
    archaeology_terms: list[str],
    exclusions: list[str],
    mode: str,
) -> bool:
    """Return True if the item passes the configured filter mode.

    Modes: none, archaeology_only, africa_and_archaeology.
    Not implemented in Phase 1.
    """
    raise NotImplementedError("Keyword filtering lands in Phase 2")
