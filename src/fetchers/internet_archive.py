"""Internet Archive advanced search fetcher."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import requests

from src.dedupe import canonicalize_url
from src.fetchers.common import (
    BACKOFF_SECONDS,
    DEFAULT_TIMEOUT,
    MAX_ATTEMPTS,
    USER_AGENT,
    FetchError,
    make_item_id,
    parse_datetime,
    strip_html,
    truncate_snippet,
)
from src.models import Item

logger = logging.getLogger(__name__)

IA_SEARCH_URL = "https://archive.org/advancedsearch.php"
DEFAULT_FIELDS = (
    "identifier",
    "title",
    "description",
    "publicdate",
    "creator",
    "mediatype",
)


def fetch_internet_archive(
    query: str,
    *,
    source: str = "Internet Archive",
    section: str = "archive",
    kind: str = "book",
    rows: int = 25,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[Item]:
    """Fetch archive books and expedition reports via advancedsearch.php."""
    fetch_time = datetime.now(timezone.utc)
    try:
        payload = _download_ia(query=query, rows=rows, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(
            f"Internet Archive fetch failed for {source!r}: {exc}"
        ) from exc

    docs = []
    if isinstance(payload, dict):
        response = payload.get("response") or {}
        if isinstance(response, dict):
            docs = response.get("docs") or []
    if not isinstance(docs, list):
        logger.warning("Internet Archive unexpected payload for %s", source)
        return []

    items: list[Item] = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        try:
            item = _doc_to_item(
                doc, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad IA doc from %s: %s", source, exc)
    return items


def _download_ia(*, query: str, rows: int, timeout: int) -> Any:
    """GET advancedsearch with repeated fl[] query keys."""
    params: list[tuple[str, Any]] = [
        ("q", query),
        ("output", "json"),
        ("rows", max(1, min(int(rows), 100))),
        ("page", 1),
        ("sort[]", "publicdate desc"),
    ]
    for field in DEFAULT_FIELDS:
        params.append(("fl[]", field))

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.get(
                IA_SEARCH_URL, params=params, headers=headers, timeout=timeout
            )
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < len(BACKOFF_SECONDS):
                delay = BACKOFF_SECONDS[attempt]
                logger.warning(
                    "IA fetch attempt %s/%s failed: %s; retrying in %ss",
                    attempt + 1,
                    MAX_ATTEMPTS,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                logger.warning(
                    "IA fetch failed after %s attempts: %s", MAX_ATTEMPTS, exc
                )
    raise FetchError(f"Failed to fetch {IA_SEARCH_URL}: {last_error}") from last_error


def _doc_to_item(
    doc: dict[str, Any],
    *,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    identifier = str(doc.get("identifier") or "").strip()
    if not identifier:
        return None
    link = f"https://archive.org/details/{identifier}"
    title = strip_html(str(_first(doc.get("title")) or "")).strip() or "(untitled)"
    description = strip_html(str(_first(doc.get("description")) or ""))
    creator = strip_html(str(_first(doc.get("creator")) or ""))
    snippet = truncate_snippet(description or creator or title)
    published = parse_datetime(doc.get("publicdate"), fetch_time)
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


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else ""
    return value
