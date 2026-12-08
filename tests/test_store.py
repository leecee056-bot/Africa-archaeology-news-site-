"""Tests for Phase 4 persistence: merge, retention, and round-trip."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.models import Item
from src.store import (
    RETENTION_DAYS,
    apply_retention,
    load_items,
    merge_items,
    save_items,
    update_store,
)

AFRICA = ["Africa", "African", "Egypt", "Kenya", "Nubia"]
ARCHAEOLOGY = ["archaeology", "archaeological", "excavation", "tomb", "ancient", "heritage"]
EXCLUSIONS = ["football", "election", "stock market", "premier league", "banknote"]


def _item(**overrides) -> Item:
    base = dict(
        id="abc123",
        title="Kerma layers revealed in Sudan dig",
        url="https://example.org/kerma",
        source="Example Archaeology",
        section="news",
        published=datetime(2026, 5, 21, 12, 0, tzinfo=timezone.utc),
        snippet="Excavators uncovered new occupational layers.",
        kind="article",
        thumbnail=None,
    )
    base.update(overrides)
    return Item(**base)


def test_merge_by_id_replaces_stored() -> None:
    stored = [_item(id="same", title="Old title", snippet="old")]
    incoming = [_item(id="same", title="New title", snippet="new")]
    merged = merge_items(stored, incoming)
    assert len(merged) == 1
    assert merged[0].title == "New title"
    assert merged[0].snippet == "new"


def test_merge_by_canonical_url() -> None:
    stored = [
        _item(
            id="old-id",
            url="https://Example.org/story?utm_source=rss",
            title="Stored copy",
        )
    ]
    incoming = [
        _item(
            id="new-id",
            url="https://example.org/story",
            title="Fetched copy",
        )
    ]
    merged = merge_items(stored, incoming)
    assert len(merged) == 1
    assert merged[0].id == "new-id"
    assert merged[0].title == "Fetched copy"


def test_merge_keeps_unmatched_and_adds_new() -> None:
    stored = [_item(id="a", url="https://example.org/a", title="A")]
    incoming = [_item(id="b", url="https://example.org/b", title="B")]
    merged = merge_items(stored, incoming)
    assert {item.id for item in merged} == {"a", "b"}


def test_retention_cutoffs_per_section() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    cases = [
        ("news", RETENTION_DAYS["news"], True),
        ("field", RETENTION_DAYS["field"], True),
        ("media", RETENTION_DAYS["media"], True),
        ("research", RETENTION_DAYS["research"], True),
    ]
    for section, days, _ in cases:
        assert days is not None
        fresh = _item(
            id=f"{section}-fresh",
            section=section,
            url=f"https://example.org/{section}-fresh",
            published=now - timedelta(days=days - 1),
        )
        expired = _item(
            id=f"{section}-old",
            section=section,
            url=f"https://example.org/{section}-old",
            published=now - timedelta(days=days + 1),
        )
        kept = apply_retention([fresh, expired], now=now)
        ids = {item.id for item in kept}
        assert f"{section}-fresh" in ids
        assert f"{section}-old" not in ids


def test_retention_keeps_curated_playlist_videos_indefinitely() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    ancient = now - timedelta(days=2000)
    playlist = _item(
        id="pl-old",
        section="media",
        kind="video",
        source="Playlist · History of Africa with Zeinab Badawi",
        url="https://www.youtube.com/watch?v=oldpl",
        title="Older curated lecture",
        published=ancient,
        thumbnail="https://i.ytimg.com/vi/oldpl/hqdefault.jpg",
    )
    channel = _item(
        id="ch-old",
        section="media",
        kind="video",
        source="Leakey Foundation",
        url="https://www.youtube.com/watch?v=oldch",
        title="Older channel lecture",
        published=ancient,
        thumbnail="https://i.ytimg.com/vi/oldch/hqdefault.jpg",
    )
    kept = apply_retention([playlist, channel], now=now)
    ids = {item.id for item in kept}
    assert "pl-old" in ids
    assert "ch-old" not in ids


def test_retention_archive_indefinite_while_news_expires() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    ancient = now - timedelta(days=2000)
    news = _item(
        id="news-old",
        section="news",
        url="https://example.org/news-old",
        published=ancient,
    )
    archive = _item(
        id="archive-old",
        section="archive",
        url="https://example.org/archive-old",
        title="1906 expedition report",
        kind="book",
        published=ancient,
    )
    kept = apply_retention([news, archive], now=now)
    assert [item.id for item in kept] == ["archive-old"]


def test_save_load_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "items.json"
    items = [
        _item(thumbnail="https://example.org/t.jpg"),
        _item(
            id="r1",
            title="Aksum paper",
            url="https://example.org/aksum",
            section="research",
            kind="paper",
            published=datetime(2026, 4, 1, tzinfo=timezone.utc),
        ),
    ]
    save_items(path, items)
    loaded = load_items(path)
    assert len(loaded) == 2
    by_id = {item.id: item for item in loaded}
    assert by_id["abc123"].thumbnail == "https://example.org/t.jpg"
    assert by_id["r1"].section == "research"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    assert raw[0]["published"].endswith("+00:00") or "T" in raw[0]["published"]


def test_update_store_merges_and_drops_expired(tmp_path: Path) -> None:
    path = tmp_path / "data" / "items.json"
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    # Seed store with an expired news item and a lasting archive item.
    save_items(
        path,
        [
            _item(
                id="stale-news",
                section="news",
                url="https://example.org/stale",
                published=now - timedelta(days=120),
            ),
            _item(
                id="archive-keep",
                section="archive",
                url="https://example.org/archive",
                published=now - timedelta(days=900),
            ),
        ],
    )
    fresh = _item(
        id="fresh-news",
        section="news",
        url="https://example.org/fresh",
        published=now - timedelta(days=2),
    )
    kept = update_store(path, [fresh], now=now)
    ids = {item.id for item in kept}
    assert ids == {"fresh-news", "archive-keep"}
    assert "stale-news" not in ids
    reloaded = load_items(path)
    assert {item.id for item in reloaded} == ids


def test_update_store_drops_stored_unrelated_bbc_item(tmp_path: Path) -> None:
    """Old junk already in items.json must be purged when filters are re-applied."""
    path = tmp_path / "data" / "items.json"
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    save_items(
        path,
        [
            _item(
                id="bbc-junk",
                title="Premier League transfer window: African stars on the move",
                url="https://example.org/bbc-junk",
                source="Google News BBC archaeology Africa",
                section="news",
                published=now - timedelta(days=3),
                snippet="Football transfer gossip from the BBC Africa desk.",
            ),
            _item(
                id="near-east",
                title="Discover Archaeology - The Assyriology Track",
                url="https://example.org/assyriology",
                source="ISAC lectures",
                section="media",
                kind="video",
                published=now - timedelta(days=5),
                snippet="Cambridge webinar on Assyriology and Mesopotamia.",
            ),
            _item(
                id="keep-kenya",
                title="Excavation in Kenya reveals Middle Stone Age tools",
                url="https://example.org/kenya-dig",
                source="Google News Kenya archaeology",
                section="news",
                published=now - timedelta(days=1),
                snippet="Archaeological fieldwork east of Nairobi.",
            ),
        ],
    )
    source_modes = {
        "Google News BBC archaeology Africa": "africa_and_archaeology",
        "Google News Kenya archaeology": "africa_and_archaeology",
        # ISAC removed from config → default africa_and_archaeology
    }
    kept = update_store(
        path,
        [],
        now=now,
        africa_terms=AFRICA,
        archaeology_terms=ARCHAEOLOGY,
        exclusions=EXCLUSIONS,
        source_modes=source_modes,
    )
    ids = {item.id for item in kept}
    assert ids == {"keep-kenya"}
    assert "bbc-junk" not in ids
    assert "near-east" not in ids
    assert {item.id for item in load_items(path)} == {"keep-kenya"}
