"""Tests for RSS fetcher resilience."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
import requests

from src.fetchers.rss import FetchError, fetch_rss
from src.main import main
from src.models import Item


def test_broken_feed_url_raises_fetch_error(monkeypatch):
    def boom(*_args, **_kwargs):
        raise requests.exceptions.ConnectionError("dns failed")

    monkeypatch.setattr("src.fetchers.rss.requests.get", boom)
    monkeypatch.setattr("src.fetchers.rss.time.sleep", lambda _s: None)

    with pytest.raises(FetchError):
        fetch_rss(
            "https://example.invalid/this-feed-does-not-exist.xml",
            source="Broken Feed",
            section="news",
            timeout=1,
        )


def test_broken_feed_does_not_crash_run(monkeypatch):
    """A deliberately broken feed URL must not crash the aggregator run."""

    def fake_load_all_configs():
        return {
            "sources": {
                "sources": [
                    {
                        "name": "Broken Feed",
                        "url": "https://example.invalid/missing.xml",
                        "type": "rss",
                        "section": "news",
                        "filter": "none",
                    },
                    {
                        "name": "Local Stub",
                        "url": "https://example.com/ok.xml",
                        "type": "rss",
                        "section": "news",
                        "filter": "none",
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

    def fake_fetch_rss(url, source, section, kind="article", timeout=20):
        if "invalid" in url or "missing" in url:
            raise FetchError(f"Failed to download RSS feed {source!r}")
        return [
            Item(
                id="1",
                title="Africa archaeology update",
                url="https://example.com/story",
                source=source,
                section=section,
                published=datetime(2024, 6, 1, tzinfo=timezone.utc),
                snippet="A short snippet",
                kind=kind,
            )
        ]

    monkeypatch.setattr("src.main.load_all_configs", fake_load_all_configs)
    monkeypatch.setattr("src.main.fetch_rss", fake_fetch_rss)

    assert main(["--sections", "news"]) == 0
