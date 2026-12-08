"""Tests for curated YouTube playlist Watch rail sources."""

from __future__ import annotations

import random
from datetime import datetime, timezone
from pathlib import Path

from src.config import load_config
from src.models import Item
from src.playlists import (
    PLAYLIST_SOURCE_PREFIX,
    expand_playlist_sources,
    is_playlist_source,
    merge_sources_with_playlists,
    parse_playlists,
    playlist_feed_url,
    playlist_source_name,
    playlist_source_names,
)
from src.render import pick_watch_rail, render_site, usable_thumbnail, watch_rail_shuffle_seed


PLAYLIST_IDS = (
    "PLa2XBy3plucnCJ6YdIsUtdk6oC0dM7yL8",
    "PL7iLY3k8RQAM7htMwk6CamSiE4mDAroRY",
    "PLyoTmPKQf7D4Zq13-oBP9i5XjND-3I2Kp",
    "PLsuoE1V7P6zlVIAUo65KS7KZ8a2vqKSOL",
    "PL2f1lcoqzZUfBe2iWajnBSZParhPqyzrQ",
    "PLErXUBzRlv8QHeamGd-OdPu-WvhSlxs8U",
    "PLaxpujmz7Q06BHbvX2OgQ7UZzKAAOGrgg",
    "PLAQJmRWs6m3s8_DvoEBET7ex6n1TOhaV_",
    "PLq0ER3EMJsCEbrCW0lE3COXpQrw3791qH",
    "PLqtM4LUqlzNa_tjA3IZxe8PFgS2BQmach",
)


def _item(**overrides) -> Item:
    base = dict(
        id="vid1",
        title="Lecture on African archaeology",
        url="https://www.youtube.com/watch?v=abc123",
        source=playlist_source_name("History of Africa with Zeinab Badawi"),
        section="media",
        published=datetime(2026, 5, 21, 12, 0, tzinfo=timezone.utc),
        snippet="A curated lecture.",
        kind="video",
        thumbnail="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
    )
    base.update(overrides)
    return Item(**base)


def test_playlist_feed_url() -> None:
    url = playlist_feed_url("PLa2XBy3plucnCJ6YdIsUtdk6oC0dM7yL8")
    assert url == (
        "https://www.youtube.com/feeds/videos.xml?"
        "playlist_id=PLa2XBy3plucnCJ6YdIsUtdk6oC0dM7yL8"
    )


def test_seeded_playlists_yaml_has_lees_ten() -> None:
    doc = load_config("playlists")
    playlists = parse_playlists(doc)
    assert len(playlists) == 10
    ids = {entry["id"] for entry in playlists}
    assert ids == set(PLAYLIST_IDS)

    sources = expand_playlist_sources(doc)
    assert len(sources) == 10
    for entry in sources:
        assert entry["type"] == "rss"
        assert entry["section"] == "media"
        assert entry["kind"] == "video"
        assert entry["filter"] == "none"
        assert entry["name"].startswith(PLAYLIST_SOURCE_PREFIX)
        assert "playlist_id=" in entry["url"]
        assert entry["weight"] >= 10


def test_merge_sources_with_playlists_appends_unique() -> None:
    sources_doc = {
        "sources": [
            {
                "name": "Leakey Foundation",
                "url": "https://www.youtube.com/feeds/videos.xml?channel_id=UCxuQCVnoKzcLqaqkASuBnfQ",
                "type": "rss",
                "section": "media",
                "kind": "video",
            }
        ]
    }
    playlists_doc = {
        "defaults": {"section": "media", "filter": "none", "kind": "video", "weight": 11},
        "playlists": [
            {
                "id": "PLa2XBy3plucnCJ6YdIsUtdk6oC0dM7yL8",
                "name": "History of Africa with Zeinab Badawi",
            }
        ],
    }
    merged = merge_sources_with_playlists(sources_doc, playlists_doc)
    names = [row["name"] for row in merged["sources"]]
    assert "Leakey Foundation" in names
    assert playlist_source_name("History of Africa with Zeinab Badawi") in names
    # Second merge is idempotent.
    again = merge_sources_with_playlists(merged, playlists_doc)
    assert len(again["sources"]) == len(merged["sources"])


def test_is_playlist_source_matches_prefix_and_set() -> None:
    name = playlist_source_name("Benin and West Africa")
    assert is_playlist_source(name, {name})
    assert is_playlist_source(name, set())
    assert not is_playlist_source("Leakey Foundation", {name})


def test_pick_watch_rail_prefers_and_shuffles_playlists() -> None:
    playlist_a = playlist_source_name("History of Africa with Zeinab Badawi")
    playlist_b = playlist_source_name("Benin and West Africa")
    sources = {playlist_a, playlist_b}
    items = [
        _item(
            id=f"pl-{i}",
            title=f"Playlist lecture {i}",
            url=f"https://www.youtube.com/watch?v=pl{i}",
            source=playlist_a if i % 2 == 0 else playlist_b,
            thumbnail=f"https://i.ytimg.com/vi/pl{i}/hqdefault.jpg",
            published=datetime(2026, 5, 10 + i, tzinfo=timezone.utc),
        )
        for i in range(8)
    ] + [
        _item(
            id="channel-1",
            title="Channel-only lecture",
            url="https://www.youtube.com/watch?v=chan1",
            source="Leakey Foundation",
            thumbnail="https://i.ytimg.com/vi/chan1/hqdefault.jpg",
        )
    ]

    first = pick_watch_rail(
        items,
        limit=6,
        playlist_sources=sources,
        rng=random.Random(7),
    )
    second = pick_watch_rail(
        items,
        limit=6,
        playlist_sources=sources,
        rng=random.Random(99),
    )
    assert len(first) == 6
    assert all(is_playlist_source(item.source, sources) for item in first)
    assert "channel-1" not in {item.id for item in first}
    # Different seeds should usually reorder the showcase.
    assert [item.id for item in first] != [item.id for item in second]

    # When playlists are thin, fill from other media.
    thin = pick_watch_rail(
        items[:2] + [items[-1]],
        limit=4,
        playlist_sources=sources,
        rng=random.Random(1),
    )
    assert len(thin) == 3
    assert thin[-1].id == "channel-1"


def test_watch_rail_shuffle_seed_is_hourly() -> None:
    a = datetime(2026, 12, 8, 1, 10, tzinfo=timezone.utc)
    b = datetime(2026, 12, 8, 1, 50, tzinfo=timezone.utc)
    c = datetime(2026, 12, 8, 2, 5, tzinfo=timezone.utc)
    assert watch_rail_shuffle_seed(a) == watch_rail_shuffle_seed(b)
    assert watch_rail_shuffle_seed(a) != watch_rail_shuffle_seed(c)


def test_render_site_watch_rail_uses_playlist_items(tmp_path: Path) -> None:
    playlist = playlist_source_name("Ancient African Kingdoms & Empires")
    items = [
        _item(
            id="news1",
            title="Kerma layers revealed in Sudan dig",
            url="https://example.org/kerma",
            source="Example Archaeology",
            section="news",
            kind="article",
            thumbnail="https://example.org/thumb.jpg",
        ),
        _item(
            id="pl-vid",
            title="Forgotten African Civilizations episode",
            url="https://www.youtube.com/watch?v=play1",
            source=playlist,
            thumbnail="https://i.ytimg.com/vi/play1/hqdefault.jpg",
        ),
        _item(
            id="pl-vid-2",
            title="Kingdoms of the Sahel",
            url="https://www.youtube.com/watch?v=play2",
            source=playlist,
            thumbnail="https://i.ytimg.com/vi/play2/hqdefault.jpg",
            published=datetime(2026, 5, 18, tzinfo=timezone.utc),
        ),
    ]
    out = render_site(
        items,
        tmp_path,
        playlist_sources=playlist_source_names(
            {
                "playlists": [
                    {
                        "id": "PL7iLY3k8RQAM7htMwk6CamSiE4mDAroRY",
                        "name": "Ancient African Kingdoms & Empires",
                    }
                ]
            }
        ),
    )
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="watch-rail"' in index
    assert "Forgotten African Civilizations episode" in index
    assert "swipe sideways" in index
    assert "data-rail-scroller" in index
    assert "maxresdefault.jpg" in index
    assert usable_thumbnail("https://i.ytimg.com/vi/play1/hqdefault.jpg")
