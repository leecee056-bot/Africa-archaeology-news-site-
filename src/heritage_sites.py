"""Expand heritage / archaeological place config into auto news sources."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus


GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

# Soft tourism / living-heritage wording must never appear in generated queries.
BANNED_QUERY_FRAGMENTS = (
    "heritage",
    "world heritage",
    "living heritage",
    "cultural heritage",
    "tourism",
    "unesco listing",
)

DEFAULT_ARCHAEOLOGY_TERMS = (
    "archaeology",
    "archaeological",
    "excavation",
    "dig",
    "artifact",
    "artefact",
    "fossil",
    "tomb",
    "ruins",
    "rock art",
    "palaeoanthropology",
    "paleoanthropology",
)


def _quote_term(term: str) -> str:
    """Quote multi-word Google News terms; leave simple tokens bare."""
    cleaned = term.strip()
    if not cleaned:
        return ""
    if " " in cleaned or "/" in cleaned or "-" in cleaned:
        # Keep slash aliases (e.g. /Ui-//aes) quoted.
        escaped = cleaned.replace('"', "")
        return f'"{escaped}"'
    return cleaned


def _assert_hard_query(query: str, label: str) -> None:
    lowered = query.lower()
    for banned in BANNED_QUERY_FRAGMENTS:
        if banned in lowered:
            raise ValueError(
                f"Heritage query for {label!r} contains banned soft term "
                f"{banned!r}: {query}"
            )


def parse_heritage_sites(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return enabled site dicts from heritage_sites.yaml."""
    sites: list[dict[str, Any]] = []
    for entry in (doc or {}).get("sites") or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("enabled") is False:
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        sites.append(entry)
    return sites


def site_search_terms(entry: dict[str, Any]) -> list[str]:
    """Primary name + aliases for one place."""
    terms: list[str] = []
    name = str(entry.get("name") or "").strip()
    if name:
        terms.append(name)
    for alias in entry.get("aliases") or []:
        alias_text = str(alias).strip()
        if alias_text and alias_text not in terms:
            terms.append(alias_text)
    return terms


def build_site_google_query(
    entry: dict[str, Any],
    *,
    archaeology_terms: list[str] | tuple[str, ...] | None = None,
) -> str:
    """Build a dig-focused Google News query for one site/place."""
    place_terms = site_search_terms(entry)
    if not place_terms:
        raise ValueError("Site entry has no name/aliases")

    places = " OR ".join(_quote_term(term) for term in place_terms if _quote_term(term))
    arch_terms = list(archaeology_terms or DEFAULT_ARCHAEOLOGY_TERMS)
    # Keep query length manageable for Google News.
    arch_terms = arch_terms[:10]
    archaeology = " OR ".join(
        _quote_term(term) if " " in term else term for term in arch_terms if term.strip()
    )
    query = f"({places}) ({archaeology})"
    _assert_hard_query(query, str(entry.get("name") or entry.get("id") or "site"))
    return query


def google_news_url(query: str) -> str:
    """Encode a Google News RSS search URL."""
    return GOOGLE_NEWS_RSS.format(query=quote_plus(query))


def site_source_name(entry: dict[str, Any]) -> str:
    """Stable display name for a generated site feed."""
    name = str(entry.get("name") or entry.get("id") or "site").strip()
    return f"Google News site · {name}"


def site_to_source(
    entry: dict[str, Any],
    *,
    defaults: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Turn one heritage site into an RSS source dict."""
    defaults = defaults or {}
    archaeology_terms = defaults.get("archaeology_terms") or DEFAULT_ARCHAEOLOGY_TERMS
    query = build_site_google_query(entry, archaeology_terms=list(archaeology_terms))
    weight = entry.get("weight", defaults.get("weight", 7))
    try:
        weight_int = int(weight)
    except (TypeError, ValueError):
        weight_int = 7
    return {
        "name": site_source_name(entry),
        "url": google_news_url(query),
        "type": "rss",
        "section": str(entry.get("section") or defaults.get("section") or "news"),
        "filter": str(
            entry.get("filter") or defaults.get("filter") or "africa_and_archaeology"
        ),
        "kind": str(entry.get("kind_content") or defaults.get("kind") or "article"),
        "weight": weight_int,
        "heritage_site_id": str(entry.get("id") or ""),
        "heritage_country": str(entry.get("country") or ""),
        "heritage_region": str(entry.get("region") or ""),
    }


def extra_query_to_source(entry: dict[str, Any], *, defaults: dict[str, Any] | None = None) -> dict[str, Any]:
    """Turn an extra_queries row into an RSS source."""
    defaults = defaults or {}
    name = str(entry.get("name") or "").strip()
    query = str(entry.get("query") or "").strip()
    if not name or not query:
        raise ValueError("extra_queries entries need name and query")
    _assert_hard_query(query, name)
    weight = entry.get("weight", defaults.get("weight", 7))
    try:
        weight_int = int(weight)
    except (TypeError, ValueError):
        weight_int = 7
    return {
        "name": name,
        "url": google_news_url(query),
        "type": "rss",
        "section": str(entry.get("section") or defaults.get("section") or "news"),
        "filter": str(
            entry.get("filter") or defaults.get("filter") or "africa_and_archaeology"
        ),
        "kind": str(entry.get("kind") or defaults.get("kind") or "article"),
        "weight": weight_int,
    }


def expand_heritage_site_sources(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Expand heritage_sites.yaml into fetchable source entries."""
    defaults = dict((doc or {}).get("defaults") or {})
    sources: list[dict[str, Any]] = []
    for entry in parse_heritage_sites(doc):
        sources.append(site_to_source(entry, defaults=defaults))
    for entry in (doc or {}).get("extra_queries") or []:
        if not isinstance(entry, dict) or entry.get("enabled") is False:
            continue
        sources.append(extra_query_to_source(entry, defaults=defaults))
    return sources


def merge_sources_with_heritage(
    sources_doc: dict[str, Any] | None,
    heritage_doc: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return a sources doc with heritage-generated feeds appended."""
    base = dict(sources_doc or {})
    existing = [
        entry for entry in (base.get("sources") or []) if isinstance(entry, dict)
    ]
    generated = expand_heritage_site_sources(heritage_doc)
    # Avoid duplicate names if operators also hand-wrote a site feed.
    existing_names = {
        str(entry.get("name") or "").strip() for entry in existing if entry.get("name")
    }
    merged = list(existing)
    for entry in generated:
        name = str(entry.get("name") or "").strip()
        if name and name not in existing_names:
            merged.append(entry)
            existing_names.add(name)
    base["sources"] = merged
    return base


def africa_terms_from_sites(doc: dict[str, Any] | None) -> list[str]:
    """Place-name terms useful as Africa keyword supplements."""
    terms: list[str] = []
    seen: set[str] = set()
    for entry in parse_heritage_sites(doc):
        for term in site_search_terms(entry):
            key = term.casefold()
            if key in seen:
                continue
            # Skip ultra-generic aliases that collide with everyday words.
            if term.casefold() in {"ife", "gao", "omo"}:
                continue
            seen.add(key)
            terms.append(term)
    return terms
