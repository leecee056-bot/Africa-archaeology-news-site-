"""Unit tests for URL canonicalization and deduplication."""

from __future__ import annotations

from datetime import datetime, timezone

from src.dedupe import canonicalize_url, dedupe_items, normalize_title
from src.models import Item


def _item(title: str, url: str, source: str = "A") -> Item:
    return Item(
        id=title,
        title=title,
        url=url,
        source=source,
        section="news",
        published=datetime(2024, 1, 1, tzinfo=timezone.utc),
        snippet="",
        kind="article",
    )


def test_canonicalize_strips_utm_and_fbclid_and_fragment():
    url = "https://Example.COM/Path/Article?utm_source=x&utm_medium=y&fbclid=123&id=9#section"
    assert canonicalize_url(url) == "https://example.com/Path/Article?id=9"


def test_canonicalize_lowercases_host_only():
    assert canonicalize_url("https://WWW.Example.com/Africa") == "https://www.example.com/Africa"


def test_normalize_title():
    assert normalize_title("  Mali's Tomb!!! ") == "mali s tomb"


def test_dedupe_by_canonical_url_keeps_first():
    a = _item("One", "https://example.com/a?utm_source=twitter", source="First")
    b = _item("Different title", "https://example.com/a?fbclid=1", source="Second")
    result = dedupe_items([a, b])
    assert len(result) == 1
    assert result[0].source == "First"


def test_dedupe_by_normalized_title():
    a = _item("Mali Tomb Find!", "https://example.com/1", source="First")
    b = _item("mali tomb find", "https://example.com/2", source="Second")
    result = dedupe_items([a, b])
    assert len(result) == 1
    assert result[0].url == "https://example.com/1"


def test_dedupe_keeps_distinct_items():
    items = [
        _item("Alpha", "https://example.com/a"),
        _item("Beta", "https://example.com/b"),
    ]
    assert len(dedupe_items(items)) == 2


def test_dedupe_prefers_higher_source_weight():
    low = _item("Kenya dig finds tools", "https://news.example/a", source="Aggregator")
    high = _item(
        "Kenya dig finds tools!",
        "https://mirror.example/a",
        source="ScienceDaily Paleontology",
    )
    result = dedupe_items(
        [low, high],
        source_weights={
            "Aggregator": 2,
            "ScienceDaily Paleontology": 11,
        },
    )
    assert len(result) == 1
    assert result[0].source == "ScienceDaily Paleontology"
