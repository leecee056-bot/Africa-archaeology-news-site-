"""Unit tests for Phase 5 API fetchers (mocked HTTP)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
import requests

from src.fetchers.common import FetchError
from src.fetchers.crossref import fetch_crossref
from src.fetchers.gdelt import fetch_gdelt
from src.fetchers.guardian import GuardianSkipped, fetch_guardian
from src.fetchers.internet_archive import fetch_internet_archive
from src.fetchers.openalex import fetch_openalex
from src.fetchers.zenodo import fetch_zenodo
from src.main import main


def _json_response(payload):
    class FakeResponse:
        status_code = 200
        text = "ok"

        def raise_for_status(self):
            return None

        def json(self):
            return payload

    return FakeResponse()


def test_gdelt_parses_articles(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "gdeltproject.org" in url
        assert params["mode"] == "artlist"
        assert params["format"] == "json"
        return _json_response(
            {
                "articles": [
                    {
                        "url": "https://Example.com/story?utm_source=x",
                        "title": "Egypt archaeology find",
                        "seendate": "20240115T120000Z",
                        "socialimage": "https://example.com/img.jpg",
                        "domain": "example.com",
                        "language": "English",
                        "sourcecountry": "United States",
                    },
                    {"title": "missing url"},
                ]
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_gdelt("Egypt archaeology", source="GDELT Test", maxrecords=10)
    assert len(items) == 1
    assert items[0].title == "Egypt archaeology find"
    assert items[0].url == "https://example.com/story"
    assert items[0].section == "news"
    assert items[0].kind == "article"
    assert items[0].thumbnail == "https://example.com/img.jpg"
    assert items[0].published == datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)


def test_gdelt_raises_on_http_failure(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def boom(*_a, **_k):
        raise requests.exceptions.Timeout("slow")

    monkeypatch.setattr("src.fetchers.common.requests.get", boom)
    with pytest.raises(FetchError):
        fetch_gdelt("Egypt", timeout=1)


def test_openalex_parses_works(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "openalex.org" in url
        assert "mailto" in params
        assert params["sort"] == "publication_date:desc"
        return _json_response(
            {
                "results": [
                    {
                        "id": "https://openalex.org/W1",
                        "display_name": "African archaeology survey",
                        "doi": "https://doi.org/10.1000/example",
                        "publication_date": "2024-02-01",
                        "abstract_inverted_index": {
                            "African": [0],
                            "archaeology": [1],
                            "matters": [2],
                        },
                    }
                ]
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_openalex("African archaeology", source="OpenAlex Test")
    assert len(items) == 1
    assert items[0].url == "https://doi.org/10.1000/example"
    assert items[0].kind == "paper"
    assert items[0].section == "research"
    assert "African archaeology matters" in items[0].snippet


def test_crossref_parses_works(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "crossref.org" in url
        assert params["mailto"]
        assert "from-pub-date:" in params["filter"]
        return _json_response(
            {
                "message": {
                    "items": [
                        {
                            "DOI": "10.1000/xyz",
                            "title": ["Nubian tombs revisited"],
                            "abstract": "<p>A paper about Nubian archaeology.</p>",
                            "published-print": {"date-parts": [[2023, 5, 10]]},
                            "container-title": ["Journal of African Archaeology"],
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_crossref("Nubia archaeology", source="Crossref Test")
    assert len(items) == 1
    assert items[0].url == "https://doi.org/10.1000/xyz"
    assert items[0].title == "Nubian tombs revisited"
    assert "Nubian archaeology" in items[0].snippet
    assert items[0].published.year == 2023


def test_zenodo_parses_records(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "zenodo.org" in url
        assert params["sort"] == "mostrecent"
        return _json_response(
            {
                "hits": {
                    "hits": [
                        {
                            "id": 123,
                            "created": "2022-08-01T00:00:00Z",
                            "metadata": {
                                "title": "Rock art of the Sahara",
                                "description": "<p>Dataset and notes.</p>",
                                "doi": "10.5281/zenodo.123",
                                "publication_date": "2022-08-01",
                            },
                            "links": {"html": "https://zenodo.org/records/123"},
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_zenodo("Sahara rock art", source="Zenodo Test")
    assert len(items) == 1
    assert items[0].url == "https://zenodo.org/records/123"
    assert items[0].title == "Rock art of the Sahara"
    assert "Dataset and notes" in items[0].snippet


def test_internet_archive_parses_docs(monkeypatch):
    monkeypatch.setattr("src.fetchers.internet_archive.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "archive.org" in url
        return _json_response(
            {
                "response": {
                    "docs": [
                        {
                            "identifier": "africanarchaeology00smith",
                            "title": "African Archaeology",
                            "description": "A classic expedition report.",
                            "publicdate": "1920-01-01T00:00:00Z",
                            "creator": "Smith",
                            "mediatype": "texts",
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr("src.fetchers.internet_archive.requests.get", fake_get)
    items = fetch_internet_archive("African archaeology", source="IA Test")
    assert len(items) == 1
    assert items[0].url == "https://archive.org/details/africanarchaeology00smith"
    assert items[0].section == "archive"
    assert items[0].kind == "book"
    assert items[0].published.year == 1920


def test_guardian_skips_without_key(monkeypatch):
    monkeypatch.delenv("GUARDIAN_API_KEY", raising=False)
    with pytest.raises(GuardianSkipped):
        fetch_guardian("archaeology")


def test_guardian_parses_with_key(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)
    monkeypatch.setenv("GUARDIAN_API_KEY", "test-key")

    def fake_get(url, params=None, headers=None, timeout=20):
        assert params["api-key"] == "test-key"
        return _json_response(
            {
                "response": {
                    "results": [
                        {
                            "webUrl": "https://www.theguardian.com/science/archaeology/example",
                            "webTitle": "Tombs in Egypt",
                            "webPublicationDate": "2024-03-01T09:00:00Z",
                            "fields": {
                                "trailText": "New finds in the Nile valley.",
                                "thumbnail": "https://example.com/thumb.jpg",
                            },
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_guardian("Egypt archaeology", source="Guardian Test")
    assert len(items) == 1
    assert items[0].title == "Tombs in Egypt"
    assert items[0].thumbnail.endswith("thumb.jpg")


def test_pipeline_dispatches_api_and_skips_guardian(monkeypatch, tmp_path):
    monkeypatch.delenv("GUARDIAN_API_KEY", raising=False)

    def fake_load_all_configs():
        return {
            "sources": {
                "sources": [
                    {
                        "name": "OpenAlex Stub",
                        "type": "openalex",
                        "query": "African archaeology",
                        "section": "research",
                        "filter": "none",
                        "kind": "paper",
                    },
                    {
                        "name": "Guardian Stub",
                        "type": "guardian",
                        "query": "archaeology",
                        "section": "news",
                        "filter": "none",
                        "kind": "article",
                    },
                ]
            },
            "keywords": {
                "africa": ["Africa"],
                "archaeology": ["archaeology"],
                "exclusions": [],
            },
            "scholars": {"scholars": []},
            "curated": {"on_this_day": [], "site_of_the_week": []},
        }

    from src.models import Item

    def fake_openalex_ok(query, **kwargs):
        return [
            Item(
                id="oa1",
                title="African archaeology paper",
                url="https://doi.org/10.1000/oa1",
                source=kwargs.get("source", "OpenAlex"),
                section=kwargs.get("section", "research"),
                published=datetime(2024, 1, 1, tzinfo=timezone.utc),
                snippet="A research snippet",
                kind="paper",
            )
        ]

    monkeypatch.setattr("src.main.load_all_configs", fake_load_all_configs)
    monkeypatch.setattr("src.main.fetch_openalex", fake_openalex_ok)
    items_path = tmp_path / "items.json"
    out = tmp_path / "out"
    assert main(["--sections", "research,news", "--items-path", str(items_path), "--output-dir", str(out)]) == 0
    assert items_path.exists()
