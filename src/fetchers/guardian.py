"""The Guardian Open Platform fetcher (optional, free API key)."""

from __future__ import annotations

import logging
import os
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

GUARDIAN_SEARCH_URL = "https://content.guardianapis.com/search"
API_KEY_ENV = "GUARDIAN_API_KEY"


class GuardianSkipped(Exception):
    """Raised when the Guardian key is missing so callers can skip cleanly."""


def guardian_api_key() -> str | None:
    """Return the Guardian API key from the environment, if present."""
    value = (os.environ.get(API_KEY_ENV) or "").strip()
    return value or None


def fetch_guardian(
    query: str,
    api_key: str | None = None,
    *,
    source: str = "The Guardian",
    section: str = "news",
    kind: str = "article",
    page_size: int = 25,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[Item]:
    """Fetch archaeology-related articles from The Guardian API.

    If no API key is provided (argument or GUARDIAN_API_KEY env), raises
    GuardianSkipped so the pipeline can skip without failing the run.
    """
    key = (api_key or guardian_api_key() or "").strip()
    if not key:
        raise GuardianSkipped(
            f"{API_KEY_ENV} not set; skipping Guardian source {source!r}"
        )

    fetch_time = datetime.now(timezone.utc)
    params: dict[str, Any] = {
        "q": query,
        "api-key": key,
        "page-size": max(1, min(int(page_size), 50)),
        "order-by": "newest",
        "show-fields": "trailText,thumbnail,bodyText",
    }
    try:
        payload = request_json(GUARDIAN_SEARCH_URL, params=params, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"Guardian fetch failed for {source!r}: {exc}") from exc

    results = []
    if isinstance(payload, dict):
        response = payload.get("response") or {}
        if isinstance(response, dict):
            results = response.get("results") or []
    if not isinstance(results, list):
        logger.warning("Guardian unexpected payload for %s", source)
        return []

    items: list[Item] = []
    for article in results:
        if not isinstance(article, dict):
            continue
        try:
            item = _article_to_item(
                article, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad Guardian article from %s: %s", source, exc)
    return items


def _article_to_item(
    article: dict[str, Any],
    *,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    link = str(article.get("webUrl") or "").strip()
    if not link:
        return None
    title = strip_html(str(article.get("webTitle") or "")).strip() or "(untitled)"
    fields = article.get("fields") if isinstance(article.get("fields"), dict) else {}
    trail = strip_html(str(fields.get("trailText") or fields.get("bodyText") or ""))
    snippet = truncate_snippet(trail or title)
    thumbnail = str(fields.get("thumbnail") or "").strip() or None
    published = parse_datetime(article.get("webPublicationDate"), fetch_time)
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
        thumbnail=thumbnail,
    )
