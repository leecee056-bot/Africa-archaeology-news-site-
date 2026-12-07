"""Load/save data/items.json and apply retention rules.

Phase 3: lightweight load for render fallback only.
Full merge + retention lands in Phase 4.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from dateutil import parser as date_parser

from src.models import Item

logger = logging.getLogger(__name__)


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


def _item_from_dict(raw: dict) -> Item:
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


def load_items(path: Path) -> list[Item]:
    """Load persisted items from JSON.

    Returns an empty list when the file is missing, empty, or invalid JSON
    that does not contain a list. Full persistence lands in Phase 4.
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
    """Save items to JSON.

    Not implemented in Phase 3 — persistence/retention lands in Phase 4.
    """
    raise NotImplementedError("Persistence lands in Phase 4")
