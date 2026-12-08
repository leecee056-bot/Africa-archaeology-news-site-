"""OpenAlex works API fetcher."""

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

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def fetch_openalex(
    query: str,
    *,
    source: str = "OpenAlex",
    section: str = "research",
    kind: str = "paper",
    from_publication_date: str | None = None,
    per_page: int = 50,
    timeout: int = DEFAULT_TIMEOUT,
    mailto: str | None = None,
) -> list[Item]:
    """Fetch recent works from OpenAlex.

    Includes a mailto parameter (polite pool) from CONTACT_EMAIL or a placeholder.
    """
    fetch_time = datetime.now(timezone.utc)
    if not from_publication_date:
        # 180d window keeps more quality papers available without loosening filters.
        from_publication_date = (fetch_time - timedelta(days=180)).date().isoformat()

    params: dict[str, Any] = {
        "search": query,
        "filter": f"from_publication_date:{from_publication_date}",
        "sort": "publication_date:desc",
        "per_page": max(1, min(int(per_page), 200)),
        "mailto": mailto or contact_email(),
    }
    try:
        payload = request_json(OPENALEX_WORKS_URL, params=params, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"OpenAlex fetch failed for {source!r}: {exc}") from exc

    results = []
    if isinstance(payload, dict):
        results = payload.get("results") or []
    if not isinstance(results, list):
        logger.warning("OpenAlex unexpected payload for %s", source)
        return []

    items: list[Item] = []
    for work in results:
        if not isinstance(work, dict):
            continue
        try:
            item = _work_to_item(
                work, source=source, section=section, kind=kind, fetch_time=fetch_time
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad OpenAlex work from %s: %s", source, exc)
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
    title = strip_html(str(work.get("display_name") or work.get("title") or "")).strip()
    if not title:
        title = "(untitled)"
    abstract = _reconstruct_abstract(work.get("abstract_inverted_index"))
    snippet_source = abstract or str(work.get("display_name") or "")
    snippet = truncate_snippet(strip_html(snippet_source))
    published = parse_datetime(
        work.get("publication_date") or work.get("from_publication_date"),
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


def _work_url(work: dict[str, Any]) -> str:
    doi = str(work.get("doi") or "").strip()
    if doi:
        if doi.startswith("http"):
            return doi
        return f"https://doi.org/{doi.removeprefix('https://doi.org/').removeprefix('doi:')}"
    primary = work.get("primary_location") or {}
    if isinstance(primary, dict):
        landing = str(primary.get("landing_page_url") or "").strip()
        if landing:
            return landing
    ids = work.get("ids") or {}
    if isinstance(ids, dict):
        for key in ("doi", "openalex", "pmid"):
            value = str(ids.get(key) or "").strip()
            if value:
                return value if value.startswith("http") else f"https://doi.org/{value}"
    openalex_id = str(work.get("id") or "").strip()
    return openalex_id


def _reconstruct_abstract(inverted: Any) -> str:
    """Rebuild OpenAlex inverted-index abstract into plain text."""
    if not isinstance(inverted, dict) or not inverted:
        return ""
    positions: list[tuple[int, str]] = []
    for word, indexes in inverted.items():
        if not isinstance(indexes, list):
            continue
        for index in indexes:
            try:
                positions.append((int(index), str(word)))
            except (TypeError, ValueError):
                continue
    if not positions:
        return ""
    positions.sort(key=lambda pair: pair[0])
    return " ".join(word for _, word in positions)
