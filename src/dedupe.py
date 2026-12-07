"""URL and title deduplication."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from src.models import Item

# Tracking params to strip from query strings (exact names + utm_* prefix).
_EXACT_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "ref",
    "ref_src",
}


def canonicalize_url(url: str) -> str:
    """Normalize a URL for comparison and stable ids.

    Strips fragments, lowercase the host, and drops common tracking
    query parameters (utm_*, fbclid, and similar).
    """
    raw = (url or "").strip()
    if not raw:
        return ""

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    # Drop default ports and empty userinfo edge cases already handled by urlparse.
    if netloc.startswith("www."):
        # Keep www — host lowercasing is enough; do not strip www (can change identity).
        pass

    query_pairs = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        lower_key = key.lower()
        if lower_key.startswith("utm_"):
            continue
        if lower_key in _EXACT_TRACKING_PARAMS:
            continue
        query_pairs.append((key, value))

    query = urlencode(query_pairs, doseq=True)
    path = parsed.path or ""
    # Normalize empty path vs "/" for bare hosts only; keep other paths as-is.
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_title(title: str) -> str:
    """Lowercase a title and strip punctuation/whitespace for fuzzy dedupe."""
    text = (title or "").lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def dedupe_items(
    items: list[Item],
    *,
    source_weights: dict[str, int] | None = None,
) -> list[Item]:
    """Deduplicate items by canonical URL, then normalized title.

    When ``source_weights`` is provided, higher-weight sources win ties
    (primary science / museum outlets beat aggregator duplicates). Without
    weights, keeps the first occurrence (pipeline order).
    """
    weights = source_weights or {}

    def _weight(item: Item) -> int:
        return int(weights.get((item.source or "").strip(), 0) or 0)

    ordered = sorted(
        enumerate(items),
        key=lambda pair: (-_weight(pair[1]), pair[0]),
    )

    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    result: list[Item] = []

    for _, item in ordered:
        url_key = canonicalize_url(item.url) or item.url.strip().lower()
        title_key = normalize_title(item.title)

        if url_key and url_key in seen_urls:
            continue
        if title_key and title_key in seen_titles:
            continue

        if url_key:
            seen_urls.add(url_key)
        if title_key:
            seen_titles.add(title_key)
        result.append(item)

    return result
