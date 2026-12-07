"""Shared HTTP helpers for API and RSS fetchers."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Any

import requests
from dateutil import parser as date_parser

from src.dedupe import canonicalize_url

logger = logging.getLogger(__name__)

USER_AGENT = (
    "ArchaeologyNewsAfrica/0.1 "
    "(+https://github.com/leecee056-bot/Africa-archaeology-news-site-; "
    "news aggregator; contact via GitHub issues)"
)
DEFAULT_TIMEOUT = 20
MAX_ATTEMPTS = 3  # initial try + 2 retries
BACKOFF_SECONDS = (1.0, 2.0)
# Store a longer source excerpt so cards can teaser-truncate and expand on-site.
# Still a short source-supplied blurb — never a full article.
SNIPPET_MAX_CHARS = 900
DEFAULT_CONTACT_EMAIL = "archaeology-news-africa@example.com"

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


class FetchError(Exception):
    """Raised when a remote source cannot be downloaded after retries."""


def contact_email() -> str:
    """Polite contact address for mailto / User-Agent params."""
    return (os.environ.get("CONTACT_EMAIL") or DEFAULT_CONTACT_EMAIL).strip()


def strip_html(value: str) -> str:
    text = _HTML_TAG_RE.sub(" ", value or "")
    text = (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&apos;", "'")
        .replace("&nbsp;", " ")
    )
    return _WHITESPACE_RE.sub(" ", text).strip()


def truncate_snippet(text: str, max_chars: int = SNIPPET_MAX_CHARS) -> str:
    """Trim plain text to about max_chars on a word boundary."""
    cleaned = _WHITESPACE_RE.sub(" ", (text or "").strip())
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[: max_chars + 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    else:
        cut = cleaned[:max_chars]
    return cut.rstrip(",;:- ") + "…"


def make_item_id(url: str) -> str:
    """Stable id from the canonical URL."""
    canonical = canonicalize_url(url) or url.strip()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def parse_datetime(value: Any, fetch_time: datetime) -> datetime:
    """Parse a date-like value into UTC; fall back to fetch_time if missing/future."""
    if value is None or value == "":
        return fetch_time

    parsed: datetime | None = None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, (int, float)):
        try:
            # Heuristic: milliseconds vs seconds.
            ts = float(value)
            if ts > 1e12:
                ts = ts / 1000.0
            parsed = datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return fetch_time
    else:
        text = str(value).strip()
        if not text:
            return fetch_time
        # GDELT seendate: YYYYMMDDTHHMMSSZ
        if re.fullmatch(r"\d{8}T\d{6}Z", text):
            try:
                parsed = datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(
                    tzinfo=timezone.utc
                )
            except ValueError:
                parsed = None
        if parsed is None:
            try:
                parsed = date_parser.parse(text)
            except (TypeError, ValueError, OverflowError):
                return fetch_time

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)

    now = datetime.now(timezone.utc)
    if parsed > now:
        return fetch_time
    return parsed


def request_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    accept: str = "application/json",
    min_interval: float = 0.0,
    rate_state: dict[str, float] | None = None,
) -> Any:
    """GET JSON with User-Agent, retries/backoff, optional host pacing.

    ``rate_state`` is a mutable dict with key ``last_request`` (monotonic seconds)
    used to enforce ``min_interval`` between calls that share the same state.
    """
    if rate_state is not None and min_interval > 0:
        last = rate_state.get("last_request", 0.0)
        elapsed = time.monotonic() - last
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
    }
    last_error: Exception | None = None

    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.get(
                url, params=params, headers=headers, timeout=timeout
            )
            if rate_state is not None:
                rate_state["last_request"] = time.monotonic()
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = float(retry_after) if retry_after else max(15.0, (min_interval or 5.0) * 3)
                except ValueError:
                    delay = max(15.0, (min_interval or 5.0) * 3)
                # Escalate waits on repeated 429s (GDELT is strict).
                delay = max(delay, 15.0 * (attempt + 1))
                last_error = requests.exceptions.HTTPError(
                    f"429 Too Many Requests for {url}", response=response
                )
                if attempt < MAX_ATTEMPTS - 1:
                    logger.warning(
                        "HTTP 429 for %s; waiting %ss before retry %s/%s",
                        url,
                        delay,
                        attempt + 2,
                        MAX_ATTEMPTS,
                    )
                    time.sleep(delay)
                    continue
                raise last_error
            response.raise_for_status()
            # Some APIs return text/plain on soft errors; try JSON first.
            try:
                return response.json()
            except ValueError as exc:
                snippet = (response.text or "")[:200]
                raise FetchError(
                    f"Non-JSON response from {url}: {snippet!r}"
                ) from exc
        except (requests.RequestException, FetchError) as exc:
            last_error = exc
            if attempt < len(BACKOFF_SECONDS):
                delay = BACKOFF_SECONDS[attempt]
                logger.warning(
                    "HTTP attempt %s/%s failed for %s: %s; retrying in %ss",
                    attempt + 1,
                    MAX_ATTEMPTS,
                    url,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                logger.warning(
                    "HTTP failed for %s after %s attempts: %s",
                    url,
                    MAX_ATTEMPTS,
                    exc,
                )
    assert last_error is not None
    raise FetchError(f"Failed to fetch {url}: {last_error}") from last_error
