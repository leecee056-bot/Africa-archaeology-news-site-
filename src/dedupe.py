"""URL and title deduplication.

Phase 1 stub — implemented in Phase 2.
"""

from __future__ import annotations

from src.models import Item


def dedupe_items(items: list[Item]) -> list[Item]:
    """Deduplicate items by canonical URL, then normalized title.

    Not implemented in Phase 1.
    """
    raise NotImplementedError("Deduplication lands in Phase 2")
