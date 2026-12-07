"""The Guardian Open Platform fetcher (optional, free API key).

Phase 1 stub — implemented in a later phase if enabled.
"""

from __future__ import annotations

from src.models import Item


def fetch_guardian(query: str, api_key: str, section: str = "news") -> list[Item]:
    """Fetch archaeology-related articles from The Guardian API.

    Not implemented in Phase 1. Requires a free API key via GitHub Actions secret.
    """
    raise NotImplementedError("Guardian fetching is optional and not part of Phase 1")
