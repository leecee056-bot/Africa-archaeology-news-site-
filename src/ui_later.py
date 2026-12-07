"""Later-pack helpers for static UI enhancements."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from src.models import Item


def _place_helpers():
    # Local import avoids circular import with src.render.
    from src.render import COUNTRY_PAGES, country_slug_for_place, place_tag, usable_thumbnail

    return COUNTRY_PAGES, country_slug_for_place, place_tag, usable_thumbnail

# Approximate pins for Research Atlas lite (no geocoder).
ATLAS_PINS: tuple[dict[str, Any], ...] = (
    {"name": "Giza", "country": "Egypt", "lat": 29.9792, "lon": 31.1342},
    {"name": "Kerma", "country": "Sudan", "lat": 19.6006, "lon": 30.4097},
    {"name": "Aksum", "country": "Ethiopia", "lat": 14.1323, "lon": 38.7192},
    {"name": "Olduvai", "country": "Tanzania", "lat": -2.9958, "lon": 35.3500},
    {"name": "Blombos Cave", "country": "South Africa", "lat": -34.4147, "lon": 21.2225},
    {"name": "Timbuktu", "country": "Mali", "lat": 16.7666, "lon": -3.0026},
    {"name": "Great Zimbabwe", "country": "Zimbabwe", "lat": -20.2682, "lon": 30.9335},
    {"name": "Carthage", "country": "Tunisia", "lat": 36.8528, "lon": 10.3233},
    {"name": "Volubilis", "country": "Morocco", "lat": 34.0706, "lon": -5.5550},
    {"name": "Thimlich Ohinga", "country": "Kenya", "lat": -0.8880, "lon": 34.3250},
)

# Simplified country id → path fragment for SVG choropleth lite (subset).
SVG_COUNTRY_IDS: dict[str, str] = {
    "egypt": "eg",
    "sudan": "sd",
    "ethiopia": "et",
    "kenya": "ke",
    "tanzania": "tz",
    "zimbabwe": "zw",
    "mali": "ml",
    "nigeria": "ng",
    "ghana": "gh",
    "morocco": "ma",
    "algeria": "dz",
    "tunisia": "tn",
    "libya": "ly",
    "senegal": "sn",
    "namibia": "na",
    "botswana": "bw",
    "uganda": "ug",
    "south-africa": "za",
}

WEEKDAY_EDITIONS: dict[int, tuple[str, ...]] = {
    # Monday: media first
    0: ("media", "news", "research", "field", "archive"),
    # Friday: research first
    4: ("research", "news", "media", "field", "archive"),
}


def edition_section_order(when: datetime | None = None) -> tuple[str, ...]:
    stamped = when or datetime.now(timezone.utc)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    weekday = stamped.astimezone(timezone.utc).weekday()
    return WEEKDAY_EDITIONS.get(weekday, ("news", "research", "field", "media", "archive"))


def pick_carousel(items: Sequence[Item], *, limit: int = 3) -> list[Item]:
    _COUNTRY_PAGES, _country_slug_for_place, _place_tag, usable_thumbnail = _place_helpers()
    pictured = [item for item in items if usable_thumbnail(item.thumbnail)]
    pictured.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    if len(pictured) >= limit:
        return pictured[:limit]
    rest = [
        item
        for item in sorted(
            items,
            key=lambda row: row.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        if item not in pictured
    ]
    return (pictured + rest)[:limit]


def active_country_slugs(items: Sequence[Item], *, days: int = 14) -> set[str]:
    _COUNTRY_PAGES, country_slug_for_place, place_tag, _usable = _place_helpers()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    active: set[str] = set()
    for item in items:
        published = item.published or datetime.min.replace(tzinfo=timezone.utc)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < cutoff:
            continue
        slug = country_slug_for_place(place_tag(item.title, item.snippet))
        if slug:
            active.add(slug)
    return active


def build_search_index(items: Sequence[Item], *, limit: int = 400) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for item in sorted(
        items,
        key=lambda row: row.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )[:limit]:
        rows.append(
            {
                "id": item.id,
                "title": item.title,
                "source": item.source,
                "kind": item.kind,
                "section": item.section,
                "url": item.url,
            }
        )
    return rows


def week_in_review_items(items: Sequence[Item], *, days: int = 7) -> dict[str, list[Item]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    grouped: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        published = item.published or datetime.min.replace(tzinfo=timezone.utc)
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < cutoff:
            continue
        grouped[(item.section or "news").lower()].append(item)
    for key, rows in grouped.items():
        rows.sort(key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        grouped[key] = rows[:12]
    return dict(grouped)


def atlas_pins_for_items(items: Sequence[Item]) -> list[dict[str, Any]]:
    """Return curated pins, marking those whose country appears in current items."""
    COUNTRY_PAGES, country_slug_for_place, place_tag, _usable = _place_helpers()
    active_countries = {
        COUNTRY_PAGES.get(slug or "", "").casefold()
        for slug in (country_slug_for_place(place_tag(i.title, i.snippet)) for i in items)
        if slug
    }
    pins = []
    for pin in ATLAS_PINS:
        row = dict(pin)
        row["active"] = pin["country"].casefold() in active_countries
        slug = country_slug_for_place(pin["country"])
        row["href"] = f"{slug}.html" if slug else "regions.html"
        pins.append(row)
    return pins
