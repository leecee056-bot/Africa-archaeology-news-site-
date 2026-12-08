"""Crossref works API fetcher."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from src.dedupe import canonicalize_url
from src.fetchers.common import (
    DEFAULT_TIMEOUT,
    FetchError,
    contact_email,
    make_item_id,
    parse_datetime,
    request_json,
    strip_html,
    truncate_snippet,
)
from src.models import Item

logger = logging.getLogger(__name__)

CROSSREF_WORKS_URL = "https://api.crossref.org/works"


def fetch_crossref(
    query: str,
    *,
    source: str = "Crossref",
    section: str = "research",
    kind: str = "paper",
    from_pub_date: str | None = None,
    rows: int = 50,
    timeout: int = DEFAULT_TIMEOUT,
    mailto: str | None = None,
) -> list[Item]:
    """Fetch recent works from Crossref.

    Includes a mailto parameter for the polite pool.
    """
    fetch_time = datetime.now(timezone.utc)
    if not from_pub_date:
        # 180d window keeps more quality papers available without loosening filters.
        from_pub_date = (fetch_time - timedelta(days=180)).date().isoformat()

    params: dict[str, Any] = {
        "query": query,
        "filter": f"from-pub-date:{from_pub_date}",
        "sort": "published",
        "order": "desc",
        "rows": max(1, min(int(rows), 1000)),
        "mailto": mailto or contact_email(),
    }
    try:
        payload = request_json(CROSSREF_WORKS_URL, params=params, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"Crossref fetch failed for {source!r}: {exc}") from exc

    message = payload.get("message") if isinstance(payload, dict) else None
    items_raw = []
    if isinstance(message, dict):
        items_raw = message.get("items") or []
    if not isinstance(items_raw, list):
        logger.warning("Crossref unexpected payload for %s", source)
        return []

    items: list[Item] = []
    for work in items_raw:
        if not isinstance(work, dict):
            continue
        try:
            item = _work_to_item(
                work, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad Crossref work from %s: %s", source, exc)
    return items


def _work_to_item(
    work: dict[str, Any],
    *,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    link = _work_url(work)
    if not link:
        return None
    title = _first_title(work)
    abstract = strip_html(str(work.get("abstract") or ""))
    container = ""
    container_titles = work.get("container-title") or []
    if isinstance(container_titles, list) and container_titles:
        container = str(container_titles[0])
    snippet = truncate_snippet(abstract or container or title)
    published = _published_date(work, fetch_time)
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


def _first_title(work: dict[str, Any]) -> str:
    titles = work.get("title") or []
    if isinstance(titles, list) and titles:
        text = strip_html(str(titles[0])).strip()
        if text:
            return text
    if isinstance(titles, str) and titles.strip():
        return strip_html(titles).strip()
    return "(untitled)"


def _work_url(work: dict[str, Any]) -> str:
    doi = str(work.get("DOI") or "").strip()
    if doi:
        return f"https://doi.org/{doi}"
    for link in work.get("link") or []:
        if not isinstance(link, dict):
            continue
        href = str(link.get("URL") or "").strip()
        if href:
            return href
    return str(work.get("URL") or "").strip()


def _published_date(work: dict[str, Any], fetch_time: datetime) -> datetime:
    for key in ("published-print", "published-online", "published", "created"):
        block = work.get(key)
        if not isinstance(block, dict):
            continue
        parts = block.get("date-parts")
        if not isinstance(parts, list) or not parts:
            continue
        first = parts[0]
        if not isinstance(first, list) or not first:
            continue
        try:
            year = int(first[0])
            month = int(first[1]) if len(first) > 1 else 1
            day = int(first[2]) if len(first) > 2 else 1
            return parse_datetime(datetime(year, month, day, tzinfo=timezone.utc), fetch_time)
        except (TypeError, ValueError, OverflowError):
            continue
    return fetch_time
