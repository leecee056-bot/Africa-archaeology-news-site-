"""Tests for browse-by-day calendar log starting 2026-12-07."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from src.calendar_log import (
    CALENDAR_START,
    day_html_name,
    items_for_calendar_day,
    list_calendar_days,
    load_all_day_logs,
    merge_day_items,
    seed_day_one_if_needed,
    upsert_today_log,
)
from src.models import Item
from src.render import render_site


def _item(
    *,
    id: str,
    title: str = "Story",
    published: datetime | None = None,
    section: str = "news",
) -> Item:
    return Item(
        id=id,
        title=title,
        url=f"https://example.org/{id}",
        source="Example",
        section=section,
        published=published or datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc),
        snippet="Dig notes",
        kind="article",
        thumbnail=None,
    )


def test_calendar_start_is_day_one() -> None:
    assert CALENDAR_START == date(2026, 12, 7)
    assert day_html_name(CALENDAR_START) == "day-2026-12-07.html"


def test_merge_day_items_grows_and_dedupes() -> None:
    a = _item(id="a", title="A")
    b = _item(id="b", title="B")
    a2 = _item(id="a", title="A updated")
    merged = merge_day_items([a], [a2, b])
    assert [item.id for item in merged] == ["a", "b"]
    assert merged[0].title == "A updated"


def test_upsert_today_log_writes_snapshot(tmp_path: Path) -> None:
    days = tmp_path / "days"
    stamped = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
    items = [
        _item(id="1", title="Morning dig", published=stamped),
        _item(
            id="2",
            title="Earlier Kenya find",
            published=datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc),
        ),
    ]
    path = upsert_today_log(items, days_dir=days, generated_at=stamped)
    assert path is not None
    assert path.name == "2026-12-07.json"
    logs = load_all_day_logs(days_dir=days, through=date(2026, 12, 7))
    assert logs
    assert logs[0]["iso"] == "2026-12-07"
    assert logs[0]["count"] >= 1
    # Second run grows/merges rather than wiping.
    more = items + [_item(id="3", title="Evening note", published=stamped)]
    upsert_today_log(more, days_dir=days, generated_at=stamped)
    again = load_all_day_logs(days_dir=days, through=date(2026, 12, 7))
    assert again[0]["count"] >= 2


def test_seed_day_one_if_needed(tmp_path: Path) -> None:
    days = tmp_path / "days"
    stamped = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
    items = [
        _item(
            id="d1",
            title="Day one story",
            published=datetime(2026, 12, 7, 11, 0, tzinfo=timezone.utc),
        )
    ]
    path = seed_day_one_if_needed(items, days_dir=days, generated_at=stamped)
    assert path is not None
    assert path.exists()
    # Idempotent.
    assert seed_day_one_if_needed(items, days_dir=days, generated_at=stamped) == path


def test_list_calendar_days_ranges_from_start(tmp_path: Path) -> None:
    days = list_calendar_days(days_dir=tmp_path, through=date(2026, 12, 9))
    assert days[0] == CALENDAR_START
    assert days[-1] == date(2026, 12, 9)
    assert len(days) == 3


def test_items_for_calendar_day_prefers_published_date() -> None:
    day = date(2026, 12, 7)
    items = [
        _item(id="on", published=datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc)),
        _item(id="off", published=datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc)),
    ]
    picked = items_for_calendar_day(
        items,
        day,
        generated_at=datetime(2026, 12, 9, tzinfo=timezone.utc),
    )
    assert [item.id for item in picked] == ["on"]


def test_render_site_writes_calendar_pages(tmp_path: Path, monkeypatch) -> None:
    days_dir = tmp_path / "days"
    monkeypatch.setattr("src.calendar_log.DEFAULT_DAYS_DIR", days_dir)
    monkeypatch.setattr("src.render.DEFAULT_OUTPUT_DIR", tmp_path / "out")
    stamped = datetime(2026, 12, 7, 18, 30, tzinfo=timezone.utc)
    items = [
        Item(
            id="yt1",
            title="Djenné lecture",
            url="https://www.youtube.com/watch?v=abc123",
            source="Example",
            section="media",
            published=stamped,
            snippet="Dig notes",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
        ),
        _item(
            id="n1",
            title="Kenya excavation",
            published=stamped,
        ),
    ]

    out = render_site(items, tmp_path / "site", generated_at=stamped)
    calendar = (out / "calendar.html").read_text(encoding="utf-8")
    day_page = (out / "day-2026-12-07.html").read_text(encoding="utf-8")
    assert "Browse by day" in calendar
    assert "2026-12-07" in calendar or "07 Dec 2026" in calendar
    assert "Kenya excavation" in day_page or "Djenné" in day_page
    assert "calendar.html" in day_page
    assert (days_dir / "2026-12-07.json").exists()
