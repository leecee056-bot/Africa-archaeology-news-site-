"""Tests for African heritage / archaeological place auto queries."""

from __future__ import annotations

import pytest

from src.config import load_config
from src.heritage_sites import (
    BANNED_QUERY_FRAGMENTS,
    africa_terms_from_sites,
    build_site_google_query,
    expand_heritage_site_sources,
    merge_sources_with_heritage,
    parse_heritage_sites,
    site_to_source,
)


def test_heritage_sites_config_covers_continent():
    doc = load_config("heritage_sites")
    sites = parse_heritage_sites(doc)
    assert len(sites) >= 30, "Expect a broad UNESCO / archaeological place list"

    regions = {str(site.get("region") or "") for site in sites}
    for region in ("east", "west", "southern", "north", "central"):
        assert region in regions, f"Missing region coverage: {region}"

    names = " ".join(str(site.get("name") or "") for site in sites)
    for must in (
        "Great Zimbabwe",
        "Mapungubwe",
        "Olduvai",
        "Aksum",
        "Lalibela",
        "Timbuktu",
        "Kerma",
        "Carthage",
        "Gedi",
        "Igbo-Ukwu",
        "Jebel Irhoud",
        "Mbanza Kongo",
        "Stone Circles of Senegambia",
    ):
        assert must in names, f"Missing tracked place: {must}"


def test_generated_site_queries_reject_soft_heritage():
    doc = load_config("heritage_sites")
    sources = expand_heritage_site_sources(doc)
    assert len(sources) >= 30

    site_feeds = [entry for entry in sources if str(entry.get("name", "")).startswith("Google News site ·")]
    assert len(site_feeds) >= 30

    for entry in sources:
        assert entry.get("type") == "rss"
        assert entry.get("filter") == "africa_and_archaeology"
        assert entry.get("section") == "news"
        url = str(entry.get("url") or "").lower()
        assert "news.google.com/rss/search" in url
        for banned in BANNED_QUERY_FRAGMENTS:
            assert banned.replace(" ", "+") not in url
            assert banned.replace(" ", "%20") not in url
            # Also catch plain encodings of the soft words.
            assert banned not in url


def test_site_query_pairs_place_with_dig_terms():
    query = build_site_google_query(
        {
            "name": "Great Zimbabwe",
            "aliases": ["Great Zimbabwe National Monument"],
        }
    )
    assert "Great Zimbabwe" in query
    assert "archaeology" in query
    assert "excavation" in query
    assert "heritage" not in query.lower()


def test_soft_heritage_query_raises():
    with pytest.raises(ValueError, match="banned soft term"):
        build_site_google_query(
            {"name": "living heritage festival"},
            archaeology_terms=["tourism"],
        )


def test_merge_sources_appends_heritage_feeds():
    sources_doc = {
        "sources": [
            {
                "name": "Existing",
                "url": "https://example.org/rss",
                "type": "rss",
                "section": "news",
                "filter": "africa_and_archaeology",
                "kind": "article",
            }
        ]
    }
    heritage_doc = {
        "defaults": {
            "section": "news",
            "filter": "africa_and_archaeology",
            "kind": "article",
            "weight": 7,
            "archaeology_terms": ["archaeology", "excavation", "dig"],
        },
        "sites": [
            {
                "id": "great-zimbabwe",
                "name": "Great Zimbabwe",
                "country": "Zimbabwe",
                "region": "southern",
            }
        ],
        "extra_queries": [
            {
                "name": "Google News African museums digs",
                "query": "(museum) (Africa) (archaeology OR excavation)",
                "weight": 8,
            }
        ],
    }
    merged = merge_sources_with_heritage(sources_doc, heritage_doc)
    names = [entry["name"] for entry in merged["sources"]]
    assert names[0] == "Existing"
    assert "Google News site · Great Zimbabwe" in names
    assert "Google News African museums digs" in names


def test_disabled_site_skipped():
    sources = expand_heritage_site_sources(
        {
            "sites": [
                {"name": "Skip Me", "enabled": False, "country": "Kenya"},
                {"name": "Keep Me", "country": "Kenya", "region": "east"},
            ],
            "defaults": {"archaeology_terms": ["archaeology", "dig"]},
        }
    )
    names = [entry["name"] for entry in sources]
    assert names == ["Google News site · Keep Me"]


def test_africa_terms_from_sites_include_places():
    doc = load_config("heritage_sites")
    terms = africa_terms_from_sites(doc)
    assert "Great Zimbabwe" in terms
    assert "Thimlich Ohinga" in terms
    assert "Meroë" in terms or "Meroe" in " ".join(terms)


def test_site_to_source_metadata():
    source = site_to_source(
        {
            "id": "gedi",
            "name": "Gedi",
            "country": "Kenya",
            "region": "east",
            "aliases": ["Gede"],
        },
        defaults={"archaeology_terms": ["archaeology", "excavation"], "weight": 7},
    )
    assert source["heritage_site_id"] == "gedi"
    assert source["heritage_country"] == "Kenya"
    assert source["heritage_region"] == "east"
    assert "Gede" in source["url"] or "Gede" in source["url"].replace("+", " ")
