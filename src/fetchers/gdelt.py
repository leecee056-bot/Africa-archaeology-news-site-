"""GDELT DOC 2.0 fetcher (ArtList JSON)."""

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

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_MIN_INTERVAL = 5.0  # BRIEF: one request every 5 seconds
_rate_state: dict[str, float] = {"last_request": 0.0}


def fetch_gdelt(
    query: str,
    *,
    source: str = "GDELT",
    section: str = "news",
    kind: str = "article",
    timespan: str = "1d",
    maxrecords: int = 75,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[Item]:
    """Fetch recent articles from the GDELT DOC 2.0 ArtList endpoint.

    Respects the documented 5-second spacing between requests.
    """
    fetch_time = datetime.now(timezone.utc)
    params = {
        "query": query,
        "mode": "artlist",
        "format": "json",
        "timespan": timespan,
        "maxrecords": max(1, min(int(maxrecords), 250)),
        "sort": "DateDesc",
    }
    try:
        payload = request_json(
            GDELT_DOC_URL,
            params=params,
            timeout=timeout,
            min_interval=GDELT_MIN_INTERVAL,
            rate_state=_rate_state,
        )
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"GDELT fetch failed for {source!r}: {exc}") from exc

    articles = []
    if isinstance(payload, dict):
        articles = payload.get("articles") or []
    if not isinstance(articles, list):
        logger.warning("GDELT unexpected payload for %s: %r", source, type(payload))
        return []

    items: list[Item] = []
    for article in articles:
        if not isinstance(article, dict):
            continue
        try:
            item = _article_to_item(
                article, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad GDELT article from %s: %s", source, exc)
    return items


def _article_to_item(
    article: dict[str, Any],
    *,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    link = str(article.get("url") or "").strip()
    if not link:
        return None
    title = strip_html(str(article.get("title") or "")).strip() or "(untitled)"
    domain = str(article.get("domain") or "").strip()
    language = str(article.get("language") or "").strip()
    country = str(article.get("sourcecountry") or "").strip()
    meta_bits = [bit for bit in (domain, language, country) if bit]
    snippet = truncate_snippet("; ".join(meta_bits) if meta_bits else title)
    thumbnail = str(article.get("socialimage") or "").strip() or None
    canonical = canonicalize_url(link) or link
    return Item(
        id=make_item_id(canonical),
        title=title,
        url=canonical,
        source=source,
        section=section,
        published=parse_datetime(article.get("seendate"), fetch_time),
        snippet=snippet,
        kind=kind,
        thumbnail=thumbnail,
    )
