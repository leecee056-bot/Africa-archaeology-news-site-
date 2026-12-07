"""Tests for Phase 7 curated rotation and site RSS feed."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from src.config import load_config
from src.curated import (
    OnThisDay,
    SiteOfTheWeek,
    parse_on_this_day,
    parse_site_of_the_week,
    select_curated_features,
    select_on_this_day,
    select_site_of_the_week,
)
from src.feed import build_feed_xml, select_feed_items, write_feed
from src.models import Item
from src.render import render_site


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
        thumbnail=None,
    )
    base.update(overrides)
    return Item(**base)


def test_seeded_curated_yaml_has_rotatable_entries() -> None:
    curated = load_config("curated")
    on_this_day = parse_on_this_day(curated.get("on_this_day"))
    sites = parse_site_of_the_week(curated.get("site_of_the_week"))
    assert len(on_this_day) >= 12
    assert len(sites) >= 8
    assert all(entry.month and entry.day and entry.text and entry.url for entry in on_this_day)
    assert all(site.name and site.country and site.description and site.url for site in sites)


def test_on_this_day_prefers_exact_month_day() -> None:
    entries = [
        OnThisDay(month=11, day=4, text="Tutankhamun", url="https://example.org/tut", year=1922),
        OnThisDay(month=7, day=17, text="Olduvai", url="https://example.org/olduvai", year=1959),
        OnThisDay(month=11, day=24, text="Lucy", url="https://example.org/lucy", year=1974),
    ]
    picked = select_on_this_day(entries, when=date(2026, 11, 4))
    assert picked is not None
    assert picked.text == "Tutankhamun"
    assert picked.year == 1922


def test_on_this_day_rotates_by_day_of_year_when_no_match() -> None:
    entries = [
        OnThisDay(month=1, day=1, text="A", url="https://example.org/a"),
        OnThisDay(month=2, day=1, text="B", url="https://example.org/b"),
        OnThisDay(month=3, day=1, text="C", url="https://example.org/c"),
    ]
    # 10 Jan is day-of-year 10 → index 9 % 3 = 0 → A
    assert select_on_this_day(entries, when=date(2026, 1, 10)).text == "A"
    # day-of-year 11 → index 10 % 3 = 1 → B
    assert select_on_this_day(entries, when=date(2026, 1, 11)).text == "B"
    # day-of-year 12 → index 11 % 3 = 2 → C
    assert select_on_this_day(entries, when=date(2026, 1, 12)).text == "C"


def test_on_this_day_rotates_among_same_day_matches() -> None:
    entries = [
        OnThisDay(month=11, day=4, text="First", url="https://example.org/1", year=1900),
        OnThisDay(month=11, day=4, text="Second", url="https://example.org/2", year=2000),
        OnThisDay(month=7, day=1, text="Other", url="https://example.org/3"),
    ]
    a = select_on_this_day(entries, when=date(2026, 11, 4))
    b = select_on_this_day(entries, when=date(2027, 11, 4))
    assert a is not None and b is not None
    assert {a.text, b.text} == {"First", "Second"}
    assert a.text != b.text


def test_site_of_the_week_uses_iso_week() -> None:
    entries = [
        SiteOfTheWeek(
            name="Great Zimbabwe",
            country="Zimbabwe",
            description="Stone city",
            url="https://example.org/gz",
        ),
        SiteOfTheWeek(
            name="Olduvai Gorge",
            country="Tanzania",
            description="Hominin gorge",
            url="https://example.org/og",
        ),
        SiteOfTheWeek(
            name="Kerma",
            country="Sudan",
            description="Nile capital",
            url="https://example.org/kerma",
        ),
    ]
    # 2026-01-05 is ISO week 2 → index 1
    picked = select_site_of_the_week(entries, when=date(2026, 1, 5))
    assert picked is not None
    assert picked.name == "Olduvai Gorge"
    # Same ISO week → same site
    same_week = select_site_of_the_week(entries, when=date(2026, 1, 7))
    assert same_week is not None
    assert same_week.name == picked.name
    # Next week → next site
    next_week = select_site_of_the_week(entries, when=date(2026, 1, 12))
    assert next_week is not None
    assert next_week.name == "Kerma"


def test_select_curated_features_from_doc() -> None:
    doc = {
        "on_this_day": [
            {"month": 11, "day": 24, "text": "Lucy found", "url": "https://example.org/lucy", "year": 1974}
        ],
        "site_of_the_week": [
            {
                "name": "Aksum",
                "country": "Ethiopia",
                "description": "Stelae and trade",
                "url": "https://example.org/aksum",
                "image_credit": "Wikimedia Commons / CC BY-SA",
            }
        ],
    }
    features = select_curated_features(doc, when=date(2026, 11, 24))
    assert features["on_this_day"].text == "Lucy found"  # type: ignore[union-attr]
    assert features["site_of_the_week"].name == "Aksum"  # type: ignore[union-attr]


def test_select_curated_features_empty() -> None:
    features = select_curated_features({"on_this_day": [], "site_of_the_week": []})
    assert features["on_this_day"] is None
    assert features["site_of_the_week"] is None


def test_build_feed_xml_contains_latest_items() -> None:
    items = [
        _item(
            id="old",
            title="Older find",
            url="https://example.org/old",
            published=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ),
        _item(
            id="new",
            title="Newer find",
            url="https://example.org/new",
            published=datetime(2026, 6, 1, tzinfo=timezone.utc),
            snippet="A fresh snippet & more.",
        ),
    ]
    xml = build_feed_xml(
        items,
        generated_at=datetime(2026, 6, 2, 12, 0, tzinfo=timezone.utc),
    )
    root = ET.fromstring(xml)
    assert root.tag == "rss"
    channel = root.find("channel")
    assert channel is not None
    assert channel.findtext("title") == "Archaeology News Africa"
    entry_titles = [node.findtext("title") for node in channel.findall("item")]
    assert entry_titles[0] == "Newer find"
    assert entry_titles[1] == "Older find"
    newer = channel.findall("item")[0]
    assert newer.findtext("link") == "https://example.org/new"
    assert "fresh snippet" in (newer.findtext("description") or "")
    assert "&amp;" in xml or "fresh snippet" in xml


def test_select_feed_items_respects_limit() -> None:
    items = [
        _item(id=str(i), title=f"Item {i}", url=f"https://example.org/{i}",
              published=datetime(2026, 1, i + 1, tzinfo=timezone.utc))
        for i in range(5)
    ]
    selected = select_feed_items(items, limit=2)
    assert [item.id for item in selected] == ["4", "3"]


def test_write_feed_and_render_site_include_curated(tmp_path: Path) -> None:
    items = [
        _item(),
        _item(
            id="res1",
            title="Open access paper on Aksum",
            url="https://example.org/aksum-paper",
            source="OpenAlex sample",
            section="research",
            kind="paper",
        ),
    ]
    on_this_day = OnThisDay(
        month=11,
        day=4,
        text="Carter saw wonderful things.",
        url="https://example.org/tut",
        year=1922,
    )
    site = SiteOfTheWeek(
        name="Great Zimbabwe",
        country="Zimbabwe",
        description="Medieval stone city.",
        url="https://example.org/gz",
        image_credit="Wikimedia Commons / CC BY-SA",
    )
    out = render_site(
        items,
        tmp_path,
        on_this_day=on_this_day,
        site_of_the_week=site,
        generated_at=datetime(2026, 11, 4, 15, 0, tzinfo=timezone.utc),
    )
    index = (out / "index.html").read_text(encoding="utf-8")
    feed_path = out / "feed.xml"
    assert feed_path.is_file()
    feed = feed_path.read_text(encoding="utf-8")
    assert "On this day" in index
    assert "Carter saw wonderful things" in index
    assert "Great Zimbabwe" in index
    assert "Site of the week" in index
    assert "Subscribe via RSS" in index
    assert 'type="application/rss+xml"' in index
    assert "Archaeology News Africa" in feed
    assert "Kerma layers revealed" in feed
    assert "Open access paper on Aksum" in feed

    # write_feed standalone path
    alt = write_feed(items, tmp_path / "alt-feed.xml")
    assert alt.is_file()
    assert "Kerma layers revealed" in alt.read_text(encoding="utf-8")
