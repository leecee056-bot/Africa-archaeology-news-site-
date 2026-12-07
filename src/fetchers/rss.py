"""Generic RSS/Atom fetcher (feedparser)."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from xml.etree import ElementTree

import feedparser
import requests
from dateutil import parser as date_parser

from src.dedupe import canonicalize_url
from src.fetchers.common import (
    BACKOFF_SECONDS,
    DEFAULT_TIMEOUT,
    MAX_ATTEMPTS,
    USER_AGENT,
    FetchError,
    make_item_id,
    strip_html,
    truncate_snippet,
)
from src.models import Item

logger = logging.getLogger(__name__)

# Re-export for callers/tests that import from this module.
__all__ = ["FetchError", "fetch_rss", "make_item_id", "truncate_snippet"]


def _strip_html(value: str) -> str:
    return strip_html(value)


def _listen_page_from_enclosure(href: str) -> str | None:
    """Derive a human episode page from a podcast enclosure when possible."""
    url = (href or "").strip()
    if not url:
        return None
    lower = url.lower()
    # Buzzsprout episode mp3s map 1:1 onto HTML episode pages.
    if "buzzsprout.com/" in lower and lower.endswith(".mp3"):
        return url[: -len(".mp3")]
    return None


def _entry_link(entry: dict[str, Any]) -> str:
    link = (entry.get("link") or "").strip()
    if link:
        return link

    html_fallback = ""
    enclosure_fallback = ""
    for item in entry.get("links") or []:
        if not isinstance(item, dict):
            continue
        href = (item.get("href") or "").strip()
        if not href:
            continue
        rel = (item.get("rel") or "").lower()
        mime = (item.get("type") or "").lower()
        if rel == "enclosure" or mime.startswith("audio/") or mime.startswith("video/"):
            if not enclosure_fallback:
                enclosure_fallback = href
            continue
        if mime.startswith("text/html") or rel in {"alternate", "self", ""}:
            return href
        if not html_fallback:
            html_fallback = href
    if html_fallback:
        return html_fallback

    for enclosure in entry.get("enclosures") or []:
        if not isinstance(enclosure, dict):
            continue
        href = (enclosure.get("href") or enclosure.get("url") or "").strip()
        if href and not enclosure_fallback:
            enclosure_fallback = href

    derived = _listen_page_from_enclosure(enclosure_fallback)
    if derived:
        return derived
    return ""


def _entry_snippet(entry: dict[str, Any]) -> str:
    for key in ("summary", "description", "subtitle"):
        raw = entry.get(key)
        if raw:
            return truncate_snippet(_strip_html(str(raw)))
    content = entry.get("content")
    if isinstance(content, list) and content:
        value = content[0].get("value") if isinstance(content[0], dict) else None
        if value:
            return truncate_snippet(_strip_html(str(value)))
    return ""


def _entry_title(entry: dict[str, Any], snippet: str) -> str:
    title = _strip_html(str(entry.get("title") or "")).strip()
    if title:
        return title
    # Mastodon profile RSS often omits <title>; use the start of the post body.
    if snippet:
        return truncate_snippet(snippet, max_chars=120).rstrip("…") or "(untitled)"
    return "(untitled)"


_NON_IMAGE_SUFFIXES = (
    ".mp3",
    ".m4a",
    ".aac",
    ".ogg",
    ".wav",
    ".flac",
    ".mp4",
    ".m4v",
    ".webm",
    ".mov",
    ".pdf",
)


def _looks_like_image_url(url: str) -> bool:
    """Reject audio/video enclosures and obvious non-image placeholders."""
    value = (url or "").strip()
    if not value:
        return False
    lower = value.lower()
    if not (lower.startswith("http://") or lower.startswith("https://")):
        return False
    # Buzzsprout placeholder / broken image markers.
    if "?.jpg" in lower or lower.endswith("?.jpg"):
        return False
    path = lower.split("?", 1)[0]
    if any(path.endswith(suffix) for suffix in _NON_IMAGE_SUFFIXES):
        return False
    return True


def _entry_thumbnail(
    entry: dict[str, Any],
    *,
    feed_image: str | None = None,
    allow_feed_image: bool = False,
) -> str | None:
    """Pick a per-entry image URL; never treat audio enclosures as thumbnails.

    Feed-level logos (common on Google News / ScienceDaily) are only used when
    ``allow_feed_image`` is true (podcasts), so discovery cards omit images
    rather than rendering a shared outlet logo or broken placeholder.
    """
    media_thumb = entry.get("media_thumbnail")
    if isinstance(media_thumb, list) and media_thumb:
        # Prefer the largest declared thumbnail (YouTube lists several sizes).
        candidates: list[tuple[int, str]] = []
        for thumb in media_thumb:
            if not isinstance(thumb, dict):
                continue
            url = str(thumb.get("url") or "").strip()
            if not url or not _looks_like_image_url(url):
                continue
            try:
                width = int(thumb.get("width") or 0)
            except (TypeError, ValueError):
                width = 0
            lower = url.lower()
            # Bias YouTube frames toward hq/maxres even when width is missing.
            if "maxresdefault" in lower:
                width = max(width, 1280)
            elif "hq720" in lower:
                width = max(width, 720)
            elif "hqdefault" in lower:
                width = max(width, 480)
            elif "mqdefault" in lower or "/default.jpg" in lower:
                width = max(width, 1)
            candidates.append((width, url))
        if candidates:
            candidates.sort(key=lambda row: row[0], reverse=True)
            return candidates[0][1]

    media_content = entry.get("media_content")
    if isinstance(media_content, list):
        for item in media_content:
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            if not url or not _looks_like_image_url(url):
                continue
            medium = (item.get("medium") or item.get("type") or "").lower()
            # Prefer explicit images; skip audio/video media:content.
            if medium.startswith("audio/") or medium.startswith("video/"):
                continue
            if medium in {"audio", "video"}:
                continue
            if not medium or "image" in medium or medium.startswith("image/"):
                return url

    image = entry.get("image")
    if isinstance(image, dict):
        href = (image.get("href") or image.get("url") or "").strip()
        if href and _looks_like_image_url(href):
            return href
    elif isinstance(image, str) and image.strip() and _looks_like_image_url(image):
        return image.strip()

    for enclosure in entry.get("enclosures") or []:
        if not isinstance(enclosure, dict):
            continue
        href = (enclosure.get("href") or enclosure.get("url") or "").strip()
        mime = (enclosure.get("type") or "").lower()
        if href and mime.startswith("image/") and _looks_like_image_url(href):
            return href

    if allow_feed_image and feed_image and _looks_like_image_url(feed_image):
        return feed_image
    return None


def _feed_image(feed: Any) -> str | None:
    image = getattr(feed, "feed", {}) or {}
    if isinstance(image, dict):
        img = image.get("image")
        if isinstance(img, dict):
            href = (img.get("href") or img.get("url") or "").strip()
            if href:
                return href
        itunes = image.get("itunes_image")
        if isinstance(itunes, dict):
            href = (itunes.get("href") or "").strip()
            if href:
                return href
        if isinstance(itunes, str) and itunes.strip():
            return itunes.strip()
    return None


def _parse_entry_published(entry: dict[str, Any], fetch_time: datetime) -> datetime:
    """Parse feed dates into UTC; fall back to fetch time if missing/future."""
    candidates: list[Any] = []
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        parsed_struct = entry.get(key)
        if parsed_struct:
            try:
                candidates.append(
                    datetime(*parsed_struct[:6], tzinfo=timezone.utc)
                )
            except (TypeError, ValueError, OverflowError):
                pass
    for key in ("published", "updated", "created"):
        raw = entry.get(key)
        if not raw:
            continue
        try:
            candidates.append(parsedate_to_datetime(str(raw)))
        except (TypeError, ValueError, IndexError, OverflowError):
            try:
                candidates.append(date_parser.parse(str(raw)))
            except (TypeError, ValueError, OverflowError):
                continue

    now = datetime.now(timezone.utc)
    for value in candidates:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        else:
            value = value.astimezone(timezone.utc)
        if value > now:
            continue
        return value
    return fetch_time


def _download_feed(url: str, timeout: int = DEFAULT_TIMEOUT) -> bytes:
    """GET a feed URL with retries/backoff. Raises on final failure."""
    last_error: Exception | None = None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}

    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            return response.content
        except requests.RequestException as exc:
            last_error = exc
            if attempt < len(BACKOFF_SECONDS):
                delay = BACKOFF_SECONDS[attempt]
                logger.warning(
                    "RSS fetch attempt %s/%s failed for %s: %s; retrying in %ss",
                    attempt + 1,
                    MAX_ATTEMPTS,
                    url,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                logger.warning(
                    "RSS fetch failed for %s after %s attempts: %s",
                    url,
                    MAX_ATTEMPTS,
                    exc,
                )
    assert last_error is not None
    raise last_error


def fetch_rss(
    url: str,
    source: str,
    section: str,
    kind: str = "article",
    *,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[Item]:
    """Fetch and normalize entries from an RSS or Atom feed.

    Network and parse failures are logged and return an empty list so one
    broken source never crashes the run.
    """
    fetch_time = datetime.now(timezone.utc)
    try:
        body = _download_feed(url, timeout=timeout)
    except requests.RequestException as exc:
        raise FetchError(f"Failed to download RSS feed {source!r}: {exc}") from exc

    try:
        # feedparser can raise on some pathological inputs; guard it.
        feed = feedparser.parse(body)
    except (ElementTree.ParseError, ValueError, TypeError, KeyError) as exc:
        logger.warning("RSS parse failed for %s (%s): %s", source, url, exc)
        return []
    except Exception as exc:  # pragma: no cover - extremely defensive
        logger.warning("Unexpected RSS parse error for %s (%s): %s", source, url, exc)
        return []

    if getattr(feed, "bozo", False) and not feed.entries:
        bozo_exc = getattr(feed, "bozo_exception", None)
        logger.warning(
            "RSS feed unusable for %s (%s): %s",
            source,
            url,
            bozo_exc or "bozo with no entries",
        )
        return []

    feed_image = _feed_image(feed)
    items: list[Item] = []
    for entry in feed.entries:
        try:
            link = _entry_link(entry)
            if not link:
                continue
            snippet = _entry_snippet(entry)
            title = _entry_title(entry, snippet)
            canonical = canonicalize_url(link) or link
            items.append(
                Item(
                    id=make_item_id(canonical),
                    title=title,
                    url=canonical,
                    source=source,
                    section=section,
                    published=_parse_entry_published(entry, fetch_time),
                    snippet=snippet,
                    kind=kind,
                    thumbnail=_entry_thumbnail(
                        entry,
                        feed_image=feed_image,
                        # Podcast feeds often only expose artwork on the channel.
                        allow_feed_image=(kind == "podcast"),
                    ),
                )
            )
        except Exception as exc:  # noqa: BLE001 — skip bad entries only
            logger.warning("Skipping bad RSS entry from %s: %s", source, exc)
            continue
    return items
