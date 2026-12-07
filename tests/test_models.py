"""Tests for the unified Item model."""

from __future__ import annotations

from datetime import datetime, timezone

from src.models import Item


def test_item_construction():
    published = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    item = Item(
        id="abc123",
        title="Example discovery in Egypt",
        url="https://example.com/story",
        source="Example Source",
        section="news",
        published=published,
        snippet="A short plain-text excerpt from the source.",
        kind="article",
        thumbnail=None,
    )
    assert item.id == "abc123"
    assert item.section == "news"
    assert item.kind == "article"
    assert item.thumbnail is None
    assert item.published == published
