"""Tests for Sub-Saharan artefact auto dig/museum queries."""

from __future__ import annotations

import pytest

from src.artefacts import (
    BANNED_QUERY_FRAGMENTS,
    africa_terms_from_artefacts,
    build_artefact_google_query,
    catalog_cluster_ids,
    cluster_to_source,
    expand_artefact_sources,
    merge_sources_with_artefacts,
    parse_artefact_catalog,
    parse_artefact_clusters,
)
from src.config import load_config


def test_artefact_catalog_covers_100_ssa_objects():
    doc = load_config("artefacts")
    catalog = parse_artefact_catalog(doc)
    assert len(catalog) == 100, "Expect the curated 100 Sub-Saharan artefacts"

    regions = {str(entry.get("region") or "") for entry in catalog}
    for region in ("east", "west", "southern", "central"):
        assert region in regions, f"Missing region coverage: {region}"

    names = " ".join(str(entry.get("name") or "") for entry in catalog)
    for must in (
        "Nok terracotta head",
        "Ife bronze head",
        "Benin bronze plaques",
        "Queen Idia ivory mask",
        "Asante Golden Stool",
        "Timbuktu Quranic manuscript",
        "Kongo Nkisi Nkondi figure",
        "Kuba Ndop statue",
        "Aksumite gold coin",
        "Great Zimbabwe soapstone bird",
        "Mapungubwe golden rhinoceros",
        "Igbo-Ukwu bronze vessel",
        "Bamana Chi Wara headdress",
        "San rock paintings",
        "Madagascar Aloalo funerary posts",
    ):
        assert must in names, f"Missing tracked artefact: {must}"


def test_catalog_clusters_all_resolve():
    doc = load_config("artefacts")
    cluster_ids = {str(entry.get("id") or "") for entry in parse_artefact_clusters(doc)}
    referenced = catalog_cluster_ids(doc)
    missing = referenced - cluster_ids
    assert not missing, f"Catalog references unknown clusters: {sorted(missing)}"


def test_generated_artefact_queries_reject_soft_heritage():
    doc = load_config("artefacts")
    sources = expand_artefact_sources(doc)
    assert len(sources) >= 25

    artefact_feeds = [
        entry
        for entry in sources
        if str(entry.get("name", "")).startswith("Google News artefact ·")
    ]
    assert len(artefact_feeds) >= 20

    for entry in sources:
        assert entry.get("type") == "rss"
        assert entry.get("filter") == "africa_and_archaeology"
        assert entry.get("section") == "news"
        url = str(entry.get("url") or "").lower()
        assert "news.google.com/rss/search" in url
        for banned in BANNED_QUERY_FRAGMENTS:
            assert banned.replace(" ", "+") not in url
            assert banned.replace(" ", "%20") not in url
            assert banned not in url


def test_artefact_query_pairs_object_with_dig_museum_terms():
    query = build_artefact_google_query(
        {
            "name": "Mapungubwe golden rhinoceros",
            "aliases": ["Mapungubwe gold", "Mapungubwe rhinoceros"],
        }
    )
    assert "Mapungubwe" in query
    assert "archaeology" in query or "museum" in query
    assert "excavation" in query or "artefact" in query or "artifact" in query
    assert "heritage" not in query.lower()


def test_soft_heritage_artefact_query_raises():
    with pytest.raises(ValueError, match="banned soft term"):
        build_artefact_google_query(
            {"name": "living heritage festival"},
            archaeology_terms=["tourism"],
        )


def test_merge_sources_appends_artefact_feeds():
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
    artefacts_doc = {
        "defaults": {
            "section": "news",
            "filter": "africa_and_archaeology",
            "kind": "article",
            "weight": 7,
            "archaeology_terms": ["archaeology", "museum", "artefact"],
        },
        "clusters": [
            {
                "id": "mapungubwe-gold",
                "name": "Mapungubwe golden rhinoceros",
                "country": "South Africa",
                "region": "southern",
            }
        ],
        "extra_queries": [
            {
                "name": "Google News African artefact repatriation",
                "query": "(repatriation) (Africa) (artefact OR museum)",
                "weight": 8,
            }
        ],
    }
    merged = merge_sources_with_artefacts(sources_doc, artefacts_doc)
    names = [entry["name"] for entry in merged["sources"]]
    assert names[0] == "Existing"
    assert "Google News artefact · Mapungubwe golden rhinoceros" in names
    assert "Google News African artefact repatriation" in names


def test_disabled_cluster_skipped():
    sources = expand_artefact_sources(
        {
            "clusters": [
                {"name": "Skip Me", "enabled": False, "country": "Nigeria"},
                {"name": "Keep Me", "country": "Nigeria", "region": "west"},
            ],
            "defaults": {"archaeology_terms": ["archaeology", "museum"]},
        }
    )
    names = [entry["name"] for entry in sources]
    assert names == ["Google News artefact · Keep Me"]


def test_africa_terms_from_artefacts_include_objects():
    doc = load_config("artefacts")
    terms = africa_terms_from_artefacts(doc)
    joined = " ".join(terms)
    assert "Benin Bronzes" in terms or "Benin Bronzes" in joined
    assert "Mapungubwe" in joined
    assert "Igbo-Ukwu" in joined or "Igbo-Ukwu bronze" in joined


def test_cluster_to_source_metadata():
    source = cluster_to_source(
        {
            "id": "queen-idia",
            "name": "Queen Idia ivory mask",
            "country": "Nigeria",
            "region": "west",
            "aliases": ["Queen Idia"],
        },
        defaults={"archaeology_terms": ["archaeology", "museum"], "weight": 8},
    )
    assert source["artefact_cluster_id"] == "queen-idia"
    assert source["artefact_country"] == "Nigeria"
    assert source["artefact_region"] == "west"
    assert source["weight"] == 8
    assert "Idia" in source["url"] or "Idia" in source["url"].replace("+", " ")
