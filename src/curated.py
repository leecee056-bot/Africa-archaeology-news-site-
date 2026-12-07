"""Curated feature rotation: On this day and Site of the week (Phase 7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class OnThisDay:
    """A hand-written anniversary note for the home page."""

    month: int
    day: int
    text: str
    url: str
    year: int | None = None

    @property
    def heading(self) -> str:
        if self.year is not None:
            return f"On this day · {self.year}"
        return "On this day"


@dataclass(frozen=True)
class SiteOfTheWeek:
    """A rotating archaeological site spotlight."""

    name: str
    country: str
    description: str
    url: str
    image_credit: str = ""

    @property
    def heading(self) -> str:
        return "Site of the week"


def _as_date(value: date | datetime | None) -> date:
    if value is None:
        return datetime.now(timezone.utc).date()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).date()
    return value


def _clean_str(value: Any) -> str:
    return str(value or "").strip()


def parse_on_this_day(entries: Sequence[Mapping[str, Any]] | None) -> list[OnThisDay]:
    """Parse curated.yaml on_this_day rows into typed objects."""
    parsed: list[OnThisDay] = []
    for raw in entries or []:
        if not isinstance(raw, Mapping):
            continue
        try:
            month = int(raw.get("month"))
            day = int(raw.get("day"))
        except (TypeError, ValueError):
            continue
        if not (1 <= month <= 12 and 1 <= day <= 31):
            continue
        text = _clean_str(raw.get("text"))
        url = _clean_str(raw.get("url"))
        if not text or not url:
            continue
        year_raw = raw.get("year")
        year: int | None
        try:
            year = int(year_raw) if year_raw is not None else None
        except (TypeError, ValueError):
            year = None
        parsed.append(OnThisDay(month=month, day=day, text=text, url=url, year=year))
    return parsed


def parse_site_of_the_week(
    entries: Sequence[Mapping[str, Any]] | None,
) -> list[SiteOfTheWeek]:
    """Parse curated.yaml site_of_the_week rows into typed objects."""
    parsed: list[SiteOfTheWeek] = []
    for raw in entries or []:
        if not isinstance(raw, Mapping):
            continue
        name = _clean_str(raw.get("name"))
        country = _clean_str(raw.get("country"))
        description = _clean_str(raw.get("description"))
        url = _clean_str(raw.get("url"))
        if not name or not description or not url:
            continue
        parsed.append(
            SiteOfTheWeek(
                name=name,
                country=country or "Africa",
                description=description,
                url=url,
                image_credit=_clean_str(raw.get("image_credit")),
            )
        )
    return parsed


def select_on_this_day(
    entries: Sequence[OnThisDay] | Sequence[Mapping[str, Any]] | None,
    when: date | datetime | None = None,
) -> OnThisDay | None:
    """Pick today's On this day entry.

    Prefer an exact month/day match. If several match, rotate among them by
    year-day so quiet calendars still vary. If none match, rotate through the
    full list by day-of-year (0-based, wrapping).
    """
    rows = (
        list(entries)
        if entries and isinstance(entries[0], OnThisDay)
        else parse_on_this_day(entries)  # type: ignore[arg-type]
    )
    if not rows:
        return None

    today = _as_date(when)
    matches = [row for row in rows if row.month == today.month and row.day == today.day]
    if matches:
        return matches[today.toordinal() % len(matches)]

    index = (today.timetuple().tm_yday - 1) % len(rows)
    return rows[index]


def select_site_of_the_week(
    entries: Sequence[SiteOfTheWeek] | Sequence[Mapping[str, Any]] | None,
    when: date | datetime | None = None,
) -> SiteOfTheWeek | None:
    """Pick Site of the week by ISO week number (stable for a given week)."""
    rows = (
        list(entries)
        if entries and isinstance(entries[0], SiteOfTheWeek)
        else parse_site_of_the_week(entries)  # type: ignore[arg-type]
    )
    if not rows:
        return None

    today = _as_date(when)
    iso_week = today.isocalendar()[1]
    return rows[(iso_week - 1) % len(rows)]


def select_curated_features(
    curated_doc: Mapping[str, Any] | None,
    when: date | datetime | None = None,
) -> dict[str, OnThisDay | SiteOfTheWeek | None]:
    """Select both curated home features from a curated.yaml document."""
    doc = curated_doc or {}
    return {
        "on_this_day": select_on_this_day(doc.get("on_this_day"), when=when),
        "site_of_the_week": select_site_of_the_week(
            doc.get("site_of_the_week"), when=when
        ),
    }
