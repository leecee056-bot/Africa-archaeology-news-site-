"""Unified item format for Archaeology News Africa."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Item:
    """Normalized content item returned by every fetcher.

    Fields match BRIEF.md section 5.
    """

    id: str
    title: str
    url: str
    source: str
    section: str  # news, research, field, media, or archive
    published: datetime
    snippet: str
    kind: str  # article, paper, post, video, podcast, or book
    thumbnail: Optional[str] = None
