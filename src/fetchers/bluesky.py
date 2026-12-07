"""Bluesky public author-feed fetcher (BRIEF.md §6.3)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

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

BLUESKY_AUTHOR_FEED_URL = (
    "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
)
DEFAULT_LIMIT = 30


def _normalize_handle(handle: str) -> str:
    cleaned = (handle or "").strip().lstrip("@")
    if cleaned.startswith("https://bsky.app/profile/"):
        cleaned = cleaned.rstrip("/").rsplit("/", 1)[-1]
    return cleaned


def _rkey_from_uri(uri: str) -> str | None:
    """Extract the post rkey from an at:// URI."""
    text = (uri or "").strip()
    if not text:
        return None
    # at://did:plc:…/app.bsky.feed.post/RKEY
    parts = text.split("/")
    if len(parts) < 2:
        return None
    rkey = parts[-1].strip()
    return rkey or None


def post_url(handle: str, rkey: str) -> str:
    """Build a public bsky.app post URL."""
    return f"https://bsky.app/profile/{quote(handle, safe='.@_-')}/post/{quote(rkey, safe='')}"


def _embed_thumbnail(embed: dict[str, Any] | None) -> str | None:
    if not isinstance(embed, dict):
        return None

    images = embed.get("images")
    if isinstance(images, list) and images:
        first = images[0] if isinstance(images[0], dict) else None
        if first:
            for key in ("thumb", "fullsize"):
                url = (first.get(key) or "").strip()
                if url:
                    return url

    media = embed.get("media")
    if isinstance(media, dict):
        nested = _embed_thumbnail(media)
        if nested:
            return nested

    external = embed.get("external")
    if isinstance(external, dict):
        thumb = external.get("thumb")
        if isinstance(thumb, str) and thumb.strip():
            return thumb.strip()
        if isinstance(thumb, dict):
            for key in ("thumb", "fullsize", "src"):
                url = (thumb.get(key) or "").strip()
                if url:
                    return url

    return None


def _display_source(name: str | None, handle: str) -> str:
    label = (name or "").strip()
    if label:
        return f"{label} (@{handle})"
    return f"@{handle}"


def _title_from_text(text: str) -> str:
    cleaned = strip_html(text or "").strip()
    if not cleaned:
        return "(untitled post)"
    first_line = cleaned.splitlines()[0].strip()
    return truncate_snippet(first_line, max_chars=120).rstrip("…") or "(untitled post)"


def _post_to_item(
    post: dict[str, Any],
    *,
    handle: str,
    source: str,
    section: str,
    kind: str,
    fetch_time: datetime,
) -> Item | None:
    uri = str(post.get("uri") or "").strip()
    rkey = _rkey_from_uri(uri)
    if not rkey:
        return None

    author = post.get("author") if isinstance(post.get("author"), dict) else {}
    author_handle = _normalize_handle(str(author.get("handle") or handle))
    record = post.get("record") if isinstance(post.get("record"), dict) else {}
    text = str(record.get("text") or "").strip()
    if not text:
        return None

    url = canonicalize_url(post_url(author_handle or handle, rkey)) or post_url(
        author_handle or handle, rkey
    )
    published = parse_datetime(
        record.get("createdAt") or post.get("indexedAt"), fetch_time
    )
    thumbnail = _embed_thumbnail(post.get("embed") if isinstance(post.get("embed"), dict) else None)

    return Item(
        id=make_item_id(url),
        title=_title_from_text(text),
        url=url,
        source=source,
        section=section,
        published=published,
        snippet=truncate_snippet(strip_html(text)),
        kind=kind,
        thumbnail=thumbnail,
    )


def fetch_bluesky(
    handle: str,
    *,
    source: str | None = None,
    section: str = "field",
    kind: str = "post",
    limit: int = DEFAULT_LIMIT,
    timeout: int = DEFAULT_TIMEOUT,
    include_reposts: bool = False,
) -> list[Item]:
    """Fetch public posts for a Bluesky handle via the keyless author-feed API."""
    normalized = _normalize_handle(handle)
    if not normalized:
        raise FetchError("Bluesky handle is empty")

    fetch_time = datetime.now(timezone.utc)
    params = {
        "actor": normalized,
        "limit": max(1, min(int(limit), 100)),
    }
    try:
        payload = request_json(BLUESKY_AUTHOR_FEED_URL, params=params, timeout=timeout)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"Bluesky fetch failed for {normalized!r}: {exc}") from exc

    feed = []
    if isinstance(payload, dict):
        feed = payload.get("feed") or []
    if not isinstance(feed, list):
        logger.warning("Bluesky unexpected payload for %s", normalized)
        return []

    display_source = source or _display_source(None, normalized)
    items: list[Item] = []
    for row in feed:
        if not isinstance(row, dict):
            continue
        reason = row.get("reason")
        if reason and not include_reposts:
            # Skip reposts/quotes-as-reason so the Field section stays attributed
            # to the configured scholar's own posts.
            continue
        post = row.get("post")
        if not isinstance(post, dict):
            continue
        author = post.get("author") if isinstance(post.get("author"), dict) else {}
        author_handle = _normalize_handle(str(author.get("handle") or ""))
        if author_handle and author_handle.lower() != normalized.lower():
            continue
        try:
            item = _post_to_item(
                post,
                handle=normalized,
                source=display_source,
                section=section,
                kind=kind,
                fetch_time=fetch_time,
            )
            if item is not None:
                items.append(item)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping bad Bluesky post from %s: %s", normalized, exc)
    return items
