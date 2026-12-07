"""Generic RSS/Atom fetcher (feedparser).

Phase 1 stub — implemented in Phase 2.
"""

from __future__ import annotations

from src.models import Item


def fetch_rss(url: str, source: str, section: str, kind: str = "article") -> list[Item]:
    """Fetch and normalize entries from an RSS or Atom feed.

    Not implemented in Phase 1.
    """
    raise NotImplementedError("RSS fetching lands in Phase 2")
