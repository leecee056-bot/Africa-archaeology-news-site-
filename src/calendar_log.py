"""Day calendar log: browse-by-day archive starting 2026-12-07.

Each scheduled pipeline run upserts that UTC day's snapshot under data/days/
so prior days stay revisitable as the hub grows.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

from src.models import Item
from src.store import item_to_dict

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DAYS_DIR = REPO_ROOT / "data" / "days"
CALENDAR_START = date(2026, 12, 7)


def _utc_date(value: datetime | date | None = None) -> date:
    if value is None:
        return datetime.now(timezone.utc).date()
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    stamped = value
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    else:
        stamped = stamped.astimezone(timezone.utc)
    return stamped.date()


def day_slug(day: date) -> str:
    return day.isoformat()


def day_filename(day: date) -> str:
    return f"{day_slug(day)}.json"


def day_html_name(day: date) -> str:
    return f"day-{day_slug(day)}.html"


def ensure_days_dir(days_dir: Path | None = None) -> Path:
    path = Path(days_dir) if days_dir is not None else DEFAULT_DAYS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _item_identity(item: Item) -> str:
    return (item.id or "").strip() or (item.url or "").strip().casefold()


def items_for_calendar_day(
    items: Sequence[Item],
    day: date,
    *,
    generated_at: datetime | None = None,
    edition_limit: int = 60,
) -> list[Item]:
    """Items belonging to a calendar day.

    Always include items published on that UTC day. When the day is "today"
    (the live edition being rendered), also soft-merge the freshest hub items
    so scheduled updates grow a revisitable day log even on quiet publish days.
    """
    stamped = generated_at or datetime.now(timezone.utc)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    today = stamped.date()

    published_that_day: list[Item] = []
    for item in items:
        published = item.published
        if published is None:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        else:
            published = published.astimezone(timezone.utc)
        if published.date() == day:
            published_that_day.append(item)

    published_that_day.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    if day != today:
        return published_that_day

    seen = {_item_identity(item) for item in published_that_day if _item_identity(item)}
    extras: list[Item] = []
    for item in sorted(
        items,
        key=lambda row: row.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    ):
        key = _item_identity(item)
        if not key or key in seen:
            continue
        extras.append(item)
        seen.add(key)
        if len(published_that_day) + len(extras) >= edition_limit:
            break
    return published_that_day + extras


def merge_day_items(existing: Sequence[Item], incoming: Sequence[Item]) -> list[Item]:
    """Union day snapshots by id/URL so re-runs grow the day's log."""
    merged: list[Item] = []
    index: dict[str, int] = {}
    for item in list(existing) + list(incoming):
        key = _item_identity(item)
        if not key:
            continue
        if key in index:
            merged[index[key]] = item
            continue
        index[key] = len(merged)
        merged.append(item)
    merged.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return merged


def load_day_snapshot(path: Path) -> list[Item]:
    if not path.exists():
        return []
    return load_items(path)


def save_day_snapshot(path: Path, items: Sequence[Item], *, day: date) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "date": day.isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "items": [item_to_dict(item) for item in items],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_day_items_from_file(path: Path) -> list[Item]:
    """Load either a bare item list or a {items:[...]} day snapshot."""
    from src.store import item_from_dict

    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read day log %s: %s", path, exc)
        return []
    if isinstance(data, list):
        rows: list[Item] = []
        for raw in data:
            if not isinstance(raw, dict):
                continue
            try:
                rows.append(item_from_dict(raw))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Skipping bad day-log row in %s: %s", path, exc)
        return rows
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        rows = []
        for raw in data["items"]:
            if not isinstance(raw, dict):
                continue
            try:
                rows.append(item_from_dict(raw))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Skipping bad day-log row in %s: %s", path, exc)
        return rows
    return []


def upsert_today_log(
    items: Sequence[Item],
    *,
    days_dir: Path | None = None,
    generated_at: datetime | None = None,
) -> Path | None:
    """Write/merge today's calendar day snapshot. Returns path or None if before start."""
    stamped = generated_at or datetime.now(timezone.utc)
    day = _utc_date(stamped)
    if day < CALENDAR_START:
        return None
    directory = ensure_days_dir(days_dir)
    path = directory / day_filename(day)
    incoming = items_for_calendar_day(items, day, generated_at=stamped)
    existing = load_day_items_from_file(path)
    merged = merge_day_items(existing, incoming)
    save_day_snapshot(path, merged, day=day)
    logger.info("Calendar day log %s → %s item(s)", day.isoformat(), len(merged))
    return path


def list_calendar_days(
    *,
    days_dir: Path | None = None,
    through: date | None = None,
) -> list[date]:
    """Return calendar days from CALENDAR_START through `through` that have logs,
    plus empty placeholders for missing days so the index can show the range.
    """
    end = through or datetime.now(timezone.utc).date()
    if end < CALENDAR_START:
        return []
    directory = ensure_days_dir(days_dir)
    discovered: set[date] = set()
    for path in directory.glob("????-??-??.json"):
        try:
            discovered.add(date.fromisoformat(path.stem))
        except ValueError:
            continue
    days: list[date] = []
    cursor = CALENDAR_START
    while cursor <= end:
        days.append(cursor)
        cursor += timedelta(days=1)
    # Also surface any future-dated snapshots if present.
    for day in sorted(discovered):
        if day > end and day not in days:
            days.append(day)
    return days


def load_all_day_logs(
    *,
    days_dir: Path | None = None,
    through: date | None = None,
) -> list[dict]:
    """Return [{date, href, count, items}] newest-first for rendering."""
    directory = ensure_days_dir(days_dir)
    rows: list[dict] = []
    for day in list_calendar_days(days_dir=directory, through=through):
        path = directory / day_filename(day)
        items = load_day_items_from_file(path)
        rows.append(
            {
                "date": day,
                "iso": day.isoformat(),
                "label": day.strftime("%d %b %Y"),
                "href": day_html_name(day),
                "count": len(items),
                "items": items,
                "has_log": path.exists(),
            }
        )
    rows.sort(key=lambda row: row["date"], reverse=True)
    return rows


def seed_day_one_if_needed(
    items: Sequence[Item],
    *,
    days_dir: Path | None = None,
    generated_at: datetime | None = None,
) -> Path | None:
    """Ensure 2026-12-07 exists once the hub is live on/after that date."""
    stamped = generated_at or datetime.now(timezone.utc)
    today = _utc_date(stamped)
    if today < CALENDAR_START:
        return None
    directory = ensure_days_dir(days_dir)
    path = directory / day_filename(CALENDAR_START)
    if path.exists():
        return path
    # Bootstrap day one from published-that-day items, else current edition mix.
    seed_items = items_for_calendar_day(items, CALENDAR_START, generated_at=stamped)
    if not seed_items and today == CALENDAR_START:
        seed_items = list(items)[:24]
    if not seed_items:
        return None
    save_day_snapshot(path, seed_items, day=CALENDAR_START)
    logger.info("Seeded calendar day one %s with %s item(s)", CALENDAR_START, len(seed_items))
    return path
