"""Later-pack helpers for static UI enhancements."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from src.models import Item


def _place_helpers():
    # Local import avoids circular import with src.render.
    from src.render import (
        COUNTRY_PAGES,
        country_slug_for_place,
        is_egypt_heavy,
        place_tag,
        thumbnail_quality,
        usable_thumbnail,
    )

    return (
        COUNTRY_PAGES,
        country_slug_for_place,
        place_tag,
        usable_thumbnail,
        thumbnail_quality,
        is_egypt_heavy,
    )


# Approximate pins for Research Atlas lite (no geocoder).
ATLAS_PINS: tuple[dict[str, Any], ...] = (
    {"name": "Giza", "country": "Egypt", "lat": 29.9792, "lon": 31.1342},
    {"name": "Kerma", "country": "Sudan", "lat": 19.6006, "lon": 30.4097},
    {"name": "Meroë", "country": "Sudan", "lat": 16.9360, "lon": 33.7490},
    {"name": "Aksum", "country": "Ethiopia", "lat": 14.1323, "lon": 38.7192},
    {"name": "Lalibela", "country": "Ethiopia", "lat": 12.0310, "lon": 39.0470},
    {"name": "Olduvai", "country": "Tanzania", "lat": -2.9958, "lon": 35.3500},
    {"name": "Kilwa Kisiwani", "country": "Tanzania", "lat": -8.9578, "lon": 39.5128},
    {"name": "Blombos Cave", "country": "South Africa", "lat": -34.4147, "lon": 21.2225},
    {"name": "Mapungubwe", "country": "South Africa", "lat": -22.2117, "lon": 29.3889},
    {"name": "Timbuktu", "country": "Mali", "lat": 16.7666, "lon": -3.0026},
    {"name": "Djenné", "country": "Mali", "lat": 13.9061, "lon": -4.5533},
    {"name": "Great Zimbabwe", "country": "Zimbabwe", "lat": -20.2682, "lon": 30.9335},
    {"name": "Khami", "country": "Zimbabwe", "lat": -20.1580, "lon": 28.4230},
    {"name": "Carthage", "country": "Tunisia", "lat": 36.8528, "lon": 10.3233},
    {"name": "Volubilis", "country": "Morocco", "lat": 34.0706, "lon": -5.5550},
    {"name": "Jebel Irhoud", "country": "Morocco", "lat": 31.8540, "lon": -8.8730},
    {"name": "Thimlich Ohinga", "country": "Kenya", "lat": -0.8880, "lon": 34.3250},
    {"name": "Gedi", "country": "Kenya", "lat": -3.3097, "lon": 40.0172},
    {"name": "Leptis Magna", "country": "Libya", "lat": 32.6394, "lon": 14.2903},
    {"name": "Igbo-Ukwu", "country": "Nigeria", "lat": 6.0186, "lon": 7.0200},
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

# Hero carousel auto-advance (progressive enhancement). First slide still shows
# without JS via a checked radio input.
HERO_CAROUSEL_INTERVAL_MS = 180_000  # 3 minutes
HERO_CAROUSEL_LIMIT = 5


def edition_section_order(when: datetime | None = None) -> tuple[str, ...]:
    stamped = when or datetime.now(timezone.utc)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    weekday = stamped.astimezone(timezone.utc).weekday()
    return WEEKDAY_EDITIONS.get(weekday, ("news", "research", "media", "field", "archive"))


def pick_carousel(items: Sequence[Item], *, limit: int = HERO_CAROUSEL_LIMIT) -> list[Item]:
    """Diverse featured slides from the whole pipeline (news + video, all regions).

    Prefer high-quality usable thumbnails. Soft-cap Egypt and any single country
    (~1/3), soft-cap a period/topic (~40%), prefer distinct macro-regions, at most
    one item per source, and round-robin sections so Home Team History (or any
    single channel) never monopolises the hero. CSS shows slide 1 without JS;
    light JS advances every few minutes.
    """
    from src.render import (
        COUNTRY_HOME_SHARE,
        EGYPT_HOME_SHARE,
        TOPIC_HOME_SHARE,
        region_tag_for_item,
        topic_tag_for_item,
    )

    (
        _COUNTRY_PAGES,
        _country_slug_for_place,
        place_tag,
        usable_thumbnail,
        thumbnail_quality,
        is_egypt_heavy,
    ) = _place_helpers()
    if not items or limit <= 0:
        return []

    sorted_items = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    def _rank(item: Item) -> tuple[int, int, float]:
        quality = thumbnail_quality(item.thumbnail)
        # Prefer pictured hero candidates; higher quality first.
        no_thumb = 0 if quality > 0 else 1
        published = item.published or datetime.min.replace(tzinfo=timezone.utc)
        return (no_thumb, -quality, -published.timestamp())

    # Hero plane: news/research/field/media videos — skip podcasts and bare papers
    # without images when pictured alternatives exist.
    by_section: dict[str, list[Item]] = defaultdict(list)
    for item in sorted_items:
        kind = (item.kind or "").lower()
        section = (item.section or "news").lower()
        if kind == "podcast":
            continue
        by_section[section].append(item)

    for key, rows in by_section.items():
        non_egypt = [item for item in rows if not is_egypt_heavy(item)]
        egypt = [item for item in rows if is_egypt_heavy(item)]
        # Within each pool, pictured/high-res first.
        by_section[key] = sorted(non_egypt, key=_rank) + sorted(egypt, key=_rank)

    order = [
        key
        for key in ("news", "media", "research", "field", "archive")
        if by_section.get(key)
    ]
    for key in by_section:
        if key not in order:
            order.append(key)

    egypt_limit = max(1, int(limit * EGYPT_HOME_SHARE))
    topic_limit = max(1, int(limit * TOPIC_HOME_SHARE))
    country_limit = max(1, int(limit * COUNTRY_HOME_SHARE))
    picked: list[Item] = []
    seen: set[str] = set()
    seen_sources: set[str] = set()
    seen_places: set[str] = set()
    seen_regions: set[str] = set()
    topic_counts: dict[str, int] = defaultdict(int)
    country_counts: dict[str, int] = defaultdict(int)
    egypt_count = 0
    queues = {key: list(rows) for key, rows in by_section.items()}

    def _source_key(item: Item) -> str:
        return (item.source or "").strip().casefold()

    def _country_key(item: Item) -> str:
        place = (place_tag(item.title, item.snippet) or "").casefold()
        if place:
            return place
        if is_egypt_heavy(item):
            return "egypt"
        return ""

    def _has_alt_place(queues_map: dict[str, list[Item]]) -> bool:
        for pool in queues_map.values():
            for item in pool:
                place = (place_tag(item.title, item.snippet) or "").casefold()
                if place and place not in seen_places:
                    return True
                if not place and _source_key(item) not in seen_sources:
                    return True
        return False

    def _has_alt_region(queues_map: dict[str, list[Item]]) -> bool:
        for pool in queues_map.values():
            for item in pool:
                if item.id in seen:
                    continue
                region = region_tag_for_item(item)
                if region and region not in seen_regions:
                    return True
        return False

    def _has_alt_topic(queues_map: dict[str, list[Item]]) -> bool:
        for pool in queues_map.values():
            for item in pool:
                if item.id in seen:
                    continue
                topic = topic_tag_for_item(item)
                if topic == "general":
                    continue
                if topic_counts[topic] < topic_limit:
                    return True
        return False

    while len(picked) < limit and any(queues.values()):
        progressed = False
        for key in order:
            rows = queues.get(key) or []
            deferred: list[Item] = []
            chosen: Item | None = None
            while rows:
                candidate = rows.pop(0)
                if candidate.id in seen:
                    continue
                source = _source_key(candidate)
                if source and source in seen_sources:
                    deferred.append(candidate)
                    continue
                if is_egypt_heavy(candidate) and egypt_count >= egypt_limit:
                    deferred.append(candidate)
                    continue
                country = _country_key(candidate)
                if (
                    country
                    and country_counts[country] >= country_limit
                    and len(picked) < limit - 1
                    and _has_alt_place(queues)
                ):
                    deferred.append(candidate)
                    continue
                topic = topic_tag_for_item(candidate)
                if (
                    topic != "general"
                    and topic_counts[topic] >= topic_limit
                    and len(picked) < limit - 1
                    and _has_alt_topic(queues)
                ):
                    deferred.append(candidate)
                    continue
                # Prefer ≥720p-class images for the hero: defer low/no-thumb when
                # better pictured candidates remain in any queue.
                quality = thumbnail_quality(candidate.thumbnail)
                if quality < 72:
                    better_exists = any(
                        thumbnail_quality(item.thumbnail) >= 72
                        for pool in queues.values()
                        for item in pool
                        if item.id not in seen and _source_key(item) not in seen_sources
                    )
                    if better_exists:
                        deferred.append(candidate)
                        continue
                place = (place_tag(candidate.title, candidate.snippet) or "").casefold()
                if (
                    place
                    and place in seen_places
                    and len(picked) < limit - 1
                    and _has_alt_place(queues)
                ):
                    deferred.append(candidate)
                    continue
                region = region_tag_for_item(candidate)
                if (
                    region
                    and region in seen_regions
                    and len(picked) < limit - 1
                    and _has_alt_region(queues)
                ):
                    deferred.append(candidate)
                    continue
                chosen = candidate
                break
            if deferred:
                rows.extend(deferred)
            if chosen is None:
                continue
            seen.add(chosen.id)
            picked.append(chosen)
            source = _source_key(chosen)
            if source:
                seen_sources.add(source)
            place = place_tag(chosen.title, chosen.snippet)
            if place:
                seen_places.add(place.casefold())
            country = _country_key(chosen)
            if country:
                country_counts[country] += 1
            region = region_tag_for_item(chosen)
            if region:
                seen_regions.add(region)
            topic_counts[topic_tag_for_item(chosen)] += 1
            if is_egypt_heavy(chosen):
                egypt_count += 1
            progressed = True
            if len(picked) >= limit:
                break
        if not progressed:
            break

    if len(picked) < limit:
        for item in sorted(sorted_items, key=_rank):
            if item.id in seen:
                continue
            if (item.kind or "").lower() == "podcast":
                continue
            source = _source_key(item)
            if source and source in seen_sources and len(picked) < limit:
                # Allow same source only as last-resort fill.
                continue
            picked.append(item)
            seen.add(item.id)
            if source:
                seen_sources.add(source)
            if len(picked) >= limit:
                break
    # Last-resort fill ignoring source uniqueness.
    if len(picked) < limit:
        for item in sorted(sorted_items, key=_rank):
            if item.id in seen:
                continue
            if (item.kind or "").lower() == "podcast":
                continue
            picked.append(item)
            if len(picked) >= limit:
                break
    return picked


def active_country_slugs(items: Sequence[Item], *, days: int = 14) -> set[str]:
    (
        _COUNTRY_PAGES,
        country_slug_for_place,
        place_tag,
        _usable,
        _quality,
        _egypt,
    ) = _place_helpers()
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
        rows.sort(
            key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        grouped[key] = rows[:12]
    return dict(grouped)


def atlas_pins_for_items(items: Sequence[Item]) -> list[dict[str, Any]]:
    """Return curated pins, marking those whose country appears in current items."""
    (
        COUNTRY_PAGES,
        country_slug_for_place,
        place_tag,
        _usable,
        _quality,
        _egypt,
    ) = _place_helpers()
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
