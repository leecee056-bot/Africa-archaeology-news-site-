"""Tests for Phase 3 HTML rendering."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from src.models import Item
from src.render import group_by_section, kind_label, pick_featured, render_site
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


def test_pick_featured_prefers_thumbnail() -> None:
    plain = _item(id="1", thumbnail=None, title="No image")
    pictured = _item(
        id="2",
        thumbnail="https://example.org/a.jpg",
        title="With image",
        published=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    assert pick_featured([plain, pictured]) is pictured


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
    out = render_site(items, tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    news = (out / "news.html").read_text(encoding="utf-8")
    research = (out / "research.html").read_text(encoding="utf-8")
    css = out / "static" / "style.css"

    assert "Archaeology News Africa" in index
    assert "Unearthed" not in index
    assert "Kerma layers revealed" in index
    assert "Latest Discoveries" in index
    assert "See all Latest News" in index
    assert "contact@example.com" in index
    assert "Last updated" in index
    assert 'href="https://example.org/kerma"' in index
    assert "Example Archaeology" in index
    assert "ARTICLE" in index
    assert css.is_file()
    assert (out / "feed.xml").is_file()
    feed = (out / "feed.xml").read_text(encoding="utf-8")
    assert "Kerma layers revealed" in feed
    assert "Open access paper on Aksum" in feed
    assert "Kerma layers revealed" in news
    assert "Open access paper on Aksum" in research
    assert "PAPER" in research


def test_render_empty_site(tmp_path: Path) -> None:
    out = render_site([], tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "Archaeology News Africa" in index
    assert "No items yet" in index
    assert not (out / "news.html").exists()
    assert (out / "feed.xml").is_file()
    assert "<channel>" in (out / "feed.xml").read_text(encoding="utf-8")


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
