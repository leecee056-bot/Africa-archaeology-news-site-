"""Load/save data/items.json, merge by id/URL, and apply retention."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dateutil import parser as date_parser

from src.dedupe import canonicalize_url
from src.filters import filter_stored_items
from src.models import Item
from src.playlists import PLAYLIST_SOURCE_PREFIX

logger = logging.getLogger(__name__)

# Retention windows from BRIEF.md §9. archive is indefinite (None).
RETENTION_DAYS: dict[str, int | None] = {
    "news": 90,
    "field": 90,
    "media": 180,
    "research": 365,
    "archive": None,
}


def _parse_published(value: object) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if value is None or value == "":
        return datetime.now(timezone.utc)
    parsed = date_parser.parse(str(value))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def item_from_dict(raw: dict) -> Item:
    """Build an Item from a persisted JSON object."""
    return Item(
        id=str(raw.get("id") or ""),
        title=str(raw.get("title") or ""),
        url=str(raw.get("url") or ""),
        source=str(raw.get("source") or ""),
        section=str(raw.get("section") or "news"),
        published=_parse_published(raw.get("published")),
        snippet=str(raw.get("snippet") or ""),
        kind=str(raw.get("kind") or "article"),
        thumbnail=(str(raw["thumbnail"]) if raw.get("thumbnail") else None),
    )


# Back-compat alias used by older call sites / tests.
_item_from_dict = item_from_dict


def item_to_dict(item: Item) -> dict:
    """Serialize an Item for JSON persistence."""
    published = item.published
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    else:
        published = published.astimezone(timezone.utc)
    return {
        "id": item.id,
        "title": item.title,
        "url": item.url,
        "source": item.source,
        "section": item.section,
        "published": published.isoformat(),
        "snippet": item.snippet,
        "kind": item.kind,
        "thumbnail": item.thumbnail,
    }


def load_items(path: Path) -> list[Item]:
    """Load persisted items from JSON.

    Returns an empty list when the file is missing, empty, or invalid JSON
    that does not contain a list.
    """
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.warning("Could not read %s: %s", path, exc)
        return []
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("Invalid JSON in %s: %s", path, exc)
        return []
    if not isinstance(data, list) or not data:
        return []
    items: list[Item] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        try:
            items.append(_item_from_dict(row))
        except Exception as exc:  # noqa: BLE001 — skip bad rows
            logger.warning("Skipping malformed item in %s: %s", path, exc)
    return items


def save_items(path: Path, items: list[Item]) -> None:
    """Write items to JSON (newest first), creating parent dirs as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    payload = [item_to_dict(item) for item in ordered]
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    logger.info("Saved %s item(s) to %s", len(ordered), path)


def _item_keys(item: Item) -> tuple[str | None, str | None]:
    """Return (id_key, url_key) used for merge matching."""
    id_key = (item.id or "").strip() or None
    url_key = canonicalize_url(item.url) or (item.url or "").strip().lower() or None
    return id_key, url_key


def merge_items(stored: list[Item], new_items: list[Item]) -> list[Item]:
    """Merge new items into stored ones by id or canonical URL.

    Incoming items replace matching stored rows (fresher fetch wins).
    Unmatched stored items are kept. Result is unsorted — callers may sort.
    """
    by_id: dict[str, int] = {}
    by_url: dict[str, int] = {}
    merged: list[Item] = []

    def _index(item: Item, index: int) -> None:
        id_key, url_key = _item_keys(item)
        if id_key:
            by_id[id_key] = index
        if url_key:
            by_url[url_key] = index

    for item in stored:
        idx = len(merged)
        merged.append(item)
        _index(item, idx)

    for item in new_items:
        id_key, url_key = _item_keys(item)
        match: int | None = None
        if id_key and id_key in by_id:
            match = by_id[id_key]
        elif url_key and url_key in by_url:
            match = by_url[url_key]

        if match is None:
            idx = len(merged)
            merged.append(item)
            _index(item, idx)
            continue

        old = merged[match]
        old_id, old_url = _item_keys(old)
        # Drop stale index entries before replacing.
        if old_id and by_id.get(old_id) == match:
            del by_id[old_id]
        if old_url and by_url.get(old_url) == match:
            del by_url[old_url]
        merged[match] = item
        _index(item, match)

    return merged


def apply_retention(
    items: list[Item],
    *,
    now: datetime | None = None,
) -> list[Item]:
    """Drop section items older than their retention window.

    Archive items and curated Watch playlist videos are kept indefinitely so
    older lectures remain available for the shuffled homepage rail. Unknown
    sections default to the news window (90 days).
    """
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        clock = clock.replace(tzinfo=timezone.utc)
    else:
        clock = clock.astimezone(timezone.utc)

    kept: list[Item] = []
    dropped = 0
    for item in items:
        # Curated playlist Atom items are evergreen showcase material.
        if (item.source or "").startswith(PLAYLIST_SOURCE_PREFIX):
            kept.append(item)
            continue
        section = (item.section or "news").lower()
        days = RETENTION_DAYS.get(section, RETENTION_DAYS["news"])
        if days is None:
            kept.append(item)
            continue
        published = item.published
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        else:
            published = published.astimezone(timezone.utc)
        cutoff = clock - timedelta(days=days)
        if published < cutoff:
            dropped += 1
            continue
        kept.append(item)

    if dropped:
        logger.info("Retention dropped %s expired item(s)", dropped)
    return kept


def update_store(
    path: Path,
    new_items: list[Item],
    *,
    now: datetime | None = None,
    africa_terms: list[str] | None = None,
    archaeology_terms: list[str] | None = None,
    exclusions: list[str] | None = None,
    source_modes: dict[str, str] | None = None,
    exclusion_overlays: dict[str, list[str]] | None = None,
) -> list[Item]:
    """Load store, merge new items, re-filter, apply retention, save, return kept.

    When keyword lists are provided, every merged item (including previously
    stored rows) is re-checked against the current source filter mode so old
    BBC / Near East junk is purged on the next deploy, not only on new fetches.
    """
    stored = load_items(path)
    merged = merge_items(stored, new_items)
    filter_removed = 0
    if africa_terms is not None and archaeology_terms is not None and exclusions is not None:
        merged, filter_removed = filter_stored_items(
            merged,
            africa_terms,
            archaeology_terms,
            exclusions,
            source_modes,
            exclusion_overlays=exclusion_overlays,
        )
        if filter_removed:
            logger.info(
                "Store keyword re-filter dropped %s item(s) that no longer match",
                filter_removed,
            )
    kept = apply_retention(merged, now=now)
    save_items(path, kept)
    logger.info(
        "Store update: stored=%s new=%s merged=%s filter_removed=%s kept=%s → %s",
        len(stored),
        len(new_items),
        len(merged) + filter_removed,
        filter_removed,
        len(kept),
        path,
    )
    return kept
