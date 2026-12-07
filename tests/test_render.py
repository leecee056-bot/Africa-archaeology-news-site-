"""Tests for Phase 3 HTML rendering."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from src.models import Item
from src.render import (
    collect_source_names,
    group_by_section,
    kind_label,
    pick_featured,
    render_site,
    usable_thumbnail,
)
from src.store import load_items


def _item(**overrides) -> Item:
    base = dict(
        id="abc123",
        title="Kerma layers revealed in Sudan dig",
        url="https://example.org/kerma",
        source="Example Archaeology",
        section="news",
        published=datetime(2026, 5, 21, 12, 0, tzinfo=timezone.utc),
        snippet="Excavators uncovered new occupational layers at a Kerma-period site.",
        kind="article",
        thumbnail="https://example.org/thumb.jpg",
    )
    base.update(overrides)
    return Item(**base)


def test_kind_label_uppercases() -> None:
    assert kind_label("paper") == "PAPER"
    assert kind_label("podcast") == "PODCAST"


def test_group_by_section_sorts_newest_first() -> None:
    older = _item(id="1", title="Older", published=datetime(2026, 1, 1, tzinfo=timezone.utc))
    newer = _item(id="2", title="Newer", published=datetime(2026, 6, 1, tzinfo=timezone.utc))
    grouped = group_by_section([older, newer])
    assert [item.id for item in grouped["news"]] == ["2", "1"]


def test_usable_thumbnail_skips_google_news_logo() -> None:
    assert usable_thumbnail("https://i.ytimg.com/vi/abc/hqdefault.jpg")
    assert (
        usable_thumbnail(
            "https://lh3.googleusercontent.com/-DR60l-K8vnyi99NZovm9HlXyZwQ85GMDxiwJWzoasZYCUrPuUM_P_4Rb7ei03j-0nRs0c4F=w256"
        )
        is None
    )


def test_pick_featured_prefers_thumbnail() -> None:
    plain = _item(id="1", thumbnail=None, title="No image")
    pictured = _item(
        id="2",
        thumbnail="https://example.org/a.jpg",
        title="With image",
        published=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    assert pick_featured([plain, pictured]) is pictured


def test_pick_featured_prefers_usable_media_thumbnail() -> None:
    logo = _item(
        id="1",
        title="News with logo thumb",
        thumbnail="https://lh3.googleusercontent.com/logo=w256",
        published=datetime(2026, 6, 1, tzinfo=timezone.utc),
        section="news",
        kind="article",
    )
    video = _item(
        id="2",
        title="Excavation lecture",
        url="https://example.org/video",
        source="YouTube sample",
        section="media",
        kind="video",
        thumbnail="https://i.ytimg.com/vi/abc/hqdefault.jpg",
        published=datetime(2026, 5, 1, tzinfo=timezone.utc),
    )
    assert pick_featured([logo, video]) is video


def test_collect_source_names_merges_sources_and_scholars() -> None:
    names = collect_source_names(
        {"sources": [{"name": "HeritageDaily"}, {"name": "Azania"}]},
        {"scholars": [{"name": "Justin Pargeter"}, {"name": "Azania"}]},
    )
    assert names == ["Azania", "Azania (scholar)", "HeritageDaily", "Justin Pargeter (scholar)"]


def test_render_site_writes_index_and_section(tmp_path: Path) -> None:
    items = [
        _item(),
        _item(
            id="res1",
            title="Open access paper on Aksum",
            url="https://example.org/aksum",
            source="OpenAlex sample",
            section="research",
            kind="paper",
            thumbnail=None,
        ),
    ]
    out = render_site(
        items,
        tmp_path,
        source_names=["HeritageDaily", "Justin Pargeter (scholar)"],
        contact="removal@example.com",
    )
    index = (out / "index.html").read_text(encoding="utf-8")
    news = (out / "news.html").read_text(encoding="utf-8")
    research = (out / "research.html").read_text(encoding="utf-8")
    css = out / "static" / "style.css"
    search_js = out / "static" / "search.js"

    assert "Archaeology News Africa" in index
    assert "Unearthed" not in index
    assert "Kerma layers revealed" in index
    assert "Latest Discoveries" in index
    assert "See all discoveries" in index
    assert "See all Latest News" in index
    assert "removal@example.com" in index
    assert "Last updated" in index
    assert "Link-out aggregator" in index
    assert "HeritageDaily" in index
    assert "Justin Pargeter (scholar)" in index
    assert 'data-site-search' in index
    assert 'data-section-filter' in index
    assert 'data-theme-select' in index
    assert 'id="hero-heading"' in index
    assert "brand-hero" not in index
    assert 'class="hero-image"' in index
    assert 'src="https://example.org/thumb.jpg"' in index
    assert 'data-section="research"' in index
    assert 'href="https://example.org/kerma"' in index
    assert "Example Archaeology" in index
    assert "ARTICLE" in index
    assert "Skip to Latest" in index
    assert "Search needs JavaScript" in index
    assert css.is_file()
    assert search_js.is_file()
    assert "data-site-search" in search_js.read_text(encoding="utf-8")
    assert (out / "feed.xml").is_file()
    feed = (out / "feed.xml").read_text(encoding="utf-8")
    assert "Kerma layers revealed" in feed
    assert "Open access paper on Aksum" in feed
    assert "Kerma layers revealed" in news
    assert 'data-section="news"' in news
    assert "Open access paper on Aksum" in research
    assert "PAPER" in research
    assert 'data-section="research"' in research


def test_render_empty_site(tmp_path: Path) -> None:
    out = render_site([], tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "Archaeology News Africa" in index
    assert "Quiet dig day" in index
    assert not (out / "news.html").exists()
    assert (out / "feed.xml").is_file()
    assert "<channel>" in (out / "feed.xml").read_text(encoding="utf-8")


def test_display_helpers() -> None:
    from src.render import (
        card_snippet,
        coverage_callout,
        display_source,
        display_title,
        place_tag,
    )

    assert display_source("Google News Egypt archaeology") == "Google News · Egypt"
    assert display_title("THIS IS ALL CAPS TITLE") == "This is all caps title"
    assert display_title("Mixed Case Title") == "Mixed Case Title"
    assert card_snippet("Same title", "Same title") is None
    assert card_snippet("A longer unique snippet about Kerma layers in Sudan digs.") is not None
    assert place_tag("Kerma layers in Sudan", "") == "Sudan"

    egypt_heavy = [
        _item(id=f"e{i}", title=f"Egypt tomb find {i}", snippet="Egyptian archaeology")
        for i in range(8)
    ] + [
        _item(id="k1", title="Kenya fossil bed", snippet="Kenyan rift research", section="research", kind="paper"),
        _item(id="m1", title="Mali manuscript", snippet="Timbuktu archive", section="archive", kind="book"),
    ]
    callout = coverage_callout(egypt_heavy)
    assert callout is not None
    assert "Kenya" in callout["also"] or "Mali" in callout["also"]


def test_load_items_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "items.json"
    path.write_text("[]\n", encoding="utf-8")
    assert load_items(path) == []


def test_load_items_roundtrip_fields(tmp_path: Path) -> None:
    path = tmp_path / "items.json"
    path.write_text(
        """
        [
          {
            "id": "x1",
            "title": "Timbuktu manuscript find",
            "url": "https://example.org/timbuktu",
            "source": "Heritage Desk",
            "section": "news",
            "published": "2026-03-01T10:00:00+00:00",
            "snippet": "A short snippet.",
            "kind": "article",
            "thumbnail": null
          }
        ]
        """,
        encoding="utf-8",
    )
    items = load_items(path)
    assert len(items) == 1
    assert items[0].title == "Timbuktu manuscript find"
    assert items[0].section == "news"
