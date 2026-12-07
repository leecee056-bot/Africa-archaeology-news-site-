"""Zenodo records API fetcher."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from src.dedupe import canonicalize_url
from src.fetchers.common import (
    DEFAULT_TIMEOUT,
    FetchError,
    make_item_id,
    parse_datetime,
    request_json,
    strip_html,
    truncate_snippet,
)
from src.models import Item

logger = logging.getLogger(__name__)

ZENODO_RECORDS_URL = "https://zenodo.org/api/records"


def fetch_zenodo(
    query: str,
    *,
    source: str = "Zenodo",
    section: str = "research",
    kind: str = "paper",
    size: int = 25,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[Item]:
    """Fetch recent Zenodo records sorted by most recent."""
    fetch_time = datetime.now(timezone.utc)
    params: dict[str, Any] = {
        "q": query,
        "sort": "mostrecent",
        "size": max(1, min(int(size), 100)),
        "allversions": 0,
    }
    try:
        payload = request_json(ZENODO_RECORDS_URL, params=params, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"Zenodo fetch failed for {source!r}: {exc}") from exc

    hits = []
    if isinstance(payload, dict):
        hits_block = payload.get("hits") or {}
        if isinstance(hits_block, dict):
            hits = hits_block.get("hits") or []
    if not isinstance(hits, list):
        logger.warning("Zenodo unexpected payload for %s", source)
        return []

    items: list[Item] = []
    for record in hits:
        if not isinstance(record, dict):
            continue
        try:
            item = _record_to_item(
                record, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad Zenodo record from %s: %s", source, exc)
    return items


def _record_to_item(
    record: dict[str, Any],
    *,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
    links = record.get("links") if isinstance(record.get("links"), dict) else {}
    link = (
        str(links.get("html") or "").strip()
        or str(links.get("self_html") or "").strip()
        or _doi_url(metadata.get("doi") or record.get("doi"))
        or str(record.get("id") or "")
    )
    if link and not link.startswith("http"):
        link = f"https://zenodo.org/records/{link}"
    if not link:
        return None

    title = strip_html(str(metadata.get("title") or "")).strip() or "(untitled)"
    description = strip_html(str(metadata.get("description") or ""))
    snippet = truncate_snippet(description or title)
    published = parse_datetime(
        metadata.get("publication_date")
        or record.get("created")
        or record.get("updated"),
        fetch_time,
    )
    canonical = canonicalize_url(link) or link
    return Item(
        id=make_item_id(canonical),
        title=title,
        url=canonical,
        source=source,
        section=section,
        published=published,
        snippet=snippet,
        kind=kind,
        thumbnail=None,
    )


def _doi_url(doi: Any) -> str:
    text = str(doi or "").strip()
    if not text:
        return ""
    if text.startswith("http"):
        return text
    return f"https://doi.org/{text}"
