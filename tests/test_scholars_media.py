"""Unit tests for Phase 6 scholars (Bluesky/Mastodon/blogs) and media RSS."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
import requests

from src.fetchers.bluesky import fetch_bluesky, post_url
from src.fetchers.common import FetchError
from src.fetchers.rss import fetch_rss
from src.fetchers.scholars import fetch_scholar_entry, mastodon_rss_url
from src.main import main
from src.models import Item


def _json_response(payload):
    class FakeResponse:
        status_code = 200
        text = "ok"

        def raise_for_status(self):
            return None

        def json(self):
            return payload

    return FakeResponse()


def test_post_url_format():
    assert (
        post_url("justinpargeter.bsky.social", "3lkla26fjjs2z")
        == "https://bsky.app/profile/justinpargeter.bsky.social/post/3lkla26fjjs2z"
    )


def test_fetch_bluesky_parses_posts_skips_reposts(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def fake_get(url, params=None, headers=None, timeout=20):
        assert "public.api.bsky.app" in url
        assert params["actor"] == "justinpargeter.bsky.social"
        return _json_response(
            {
                "feed": [
                    {
                        "reason": {
                            "$type": "app.bsky.feed.defs#reasonRepost",
                            "by": {"handle": "justinpargeter.bsky.social"},
                        },
                        "post": {
                            "uri": "at://did:plc:other/app.bsky.feed.post/repost1",
                            "author": {"handle": "someone.else.bsky.social"},
                            "record": {
                                "text": "A reposted item",
                                "createdAt": "2024-01-01T12:00:00.000Z",
                            },
                        },
                    },
                    {
                        "post": {
                            "uri": (
                                "at://did:plc:sy2cwcu2awv2a7plto2r7eqb/"
                                "app.bsky.feed.post/3lkla26fjjs2z"
                            ),
                            "author": {"handle": "justinpargeter.bsky.social"},
                            "indexedAt": "2024-03-17T13:09:40.964Z",
                            "record": {
                                "text": (
                                    "Here, we propose a new perspective on early "
                                    "stone tool technology in African archaeology."
                                ),
                                "createdAt": "2024-03-17T13:09:40.964Z",
                            },
                            "embed": {
                                "$type": "app.bsky.embed.images#view",
                                "images": [
                                    {
                                        "thumb": "https://cdn.bsky.app/img/thumb.jpg",
                                        "fullsize": "https://cdn.bsky.app/img/full.jpg",
                                    }
                                ],
                            },
                        }
                    },
                    {
                        "post": {
                            "uri": "at://did:plc:x/app.bsky.feed.post/missing",
                            "author": {"handle": "justinpargeter.bsky.social"},
                            "record": {},
                        }
                    },
                ]
            }
        )

    monkeypatch.setattr("src.fetchers.common.requests.get", fake_get)
    items = fetch_bluesky("justinpargeter.bsky.social", source="Justin Pargeter")
    assert len(items) == 1
    item = items[0]
    assert item.section == "field"
    assert item.kind == "post"
    assert item.source == "Justin Pargeter"
    assert item.url == (
        "https://bsky.app/profile/justinpargeter.bsky.social/post/3lkla26fjjs2z"
    )
    assert "stone tool" in item.title.lower() or "stone tool" in item.snippet.lower()
    assert item.thumbnail == "https://cdn.bsky.app/img/thumb.jpg"
    assert item.published == datetime(2024, 3, 17, 13, 9, 40, 964000, tzinfo=timezone.utc)


def test_fetch_bluesky_raises_on_http_failure(monkeypatch):
    monkeypatch.setattr("src.fetchers.common.time.sleep", lambda _s: None)

    def boom(*_a, **_k):
        raise requests.exceptions.Timeout("slow")

    monkeypatch.setattr("src.fetchers.common.requests.get", boom)
    with pytest.raises(FetchError):
        fetch_bluesky("justinpargeter.bsky.social", timeout=1)


def test_mastodon_rss_url_variants():
    assert (
        mastodon_rss_url("https://archaeo.social/@EleanorScerri")
        == "https://archaeo.social/@EleanorScerri.rss"
    )
    assert (
        mastodon_rss_url("https://archaeo.social/@EleanorScerri.rss")
        == "https://archaeo.social/@EleanorScerri.rss"
    )
    assert (
        mastodon_rss_url("dirkseidensticker@archaeo.social")
        == "https://archaeo.social/@dirkseidensticker.rss"
    )
    assert (
        mastodon_rss_url("@alsgaard@archaeo.social")
        == "https://archaeo.social/@alsgaard.rss"
    )
    with pytest.raises(FetchError):
        mastodon_rss_url("not-a-mastodon-address")


def test_rss_mastodon_untitled_uses_snippet(monkeypatch):
    body = b"""<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <title>Eleanor Scerri</title>
        <item>
          <link>https://archaeo.social/@EleanorScerri/1</link>
          <description><![CDATA[<p>New paper on Middle Stone Age archaeology in Africa.</p>]]></description>
          <pubDate>Sat, 15 Apr 2023 16:21:12 +0000</pubDate>
        </item>
      </channel>
    </rss>
    """

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        @property
        def content(self):
            return body

    monkeypatch.setattr(
        "src.fetchers.rss.requests.get", lambda *a, **k: FakeResponse()
    )
    items = fetch_rss(
        "https://archaeo.social/@EleanorScerri.rss",
        source="Eleanor Scerri",
        section="field",
        kind="post",
    )
    assert len(items) == 1
    assert "Middle Stone Age" in items[0].title
    assert items[0].url.endswith("/1")


def test_rss_youtube_thumbnail_and_podcast_page(monkeypatch):
    youtube = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom"
          xmlns:media="http://search.yahoo.com/mrss/">
      <title>Egypt Exploration Society</title>
      <entry>
        <title>Nubia lecture</title>
        <link rel="alternate" href="https://www.youtube.com/watch?v=abc123"/>
        <published>2024-05-01T10:00:00+00:00</published>
        <media:group>
          <media:thumbnail url="https://i.ytimg.com/vi/abc123/hqdefault.jpg"
                           width="480" height="360"/>
        </media:group>
      </entry>
    </feed>
    """
    podcast = b"""<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <title>Voices of Ancient Egypt</title>
        <image><url>https://example.com/cover.jpg</url></image>
        <item>
          <title>Episode 1</title>
          <enclosure url="https://www.buzzsprout.com/2530370/episodes/111-episode-1.mp3"
                     length="12" type="audio/mpeg"/>
          <description>Hieroglyphs and archaeology.</description>
        </item>
      </channel>
    </rss>
    """

    class FakeResponse:
        def __init__(self, body):
            self.status_code = 200
            self._body = body

        def raise_for_status(self):
            return None

        @property
        def content(self):
            return self._body

    def fake_get(url, headers=None, timeout=20):
        if "youtube" in url:
            return FakeResponse(youtube)
        return FakeResponse(podcast)

    monkeypatch.setattr("src.fetchers.rss.requests.get", fake_get)

    videos = fetch_rss(
        "https://www.youtube.com/feeds/videos.xml?channel_id=UCtest",
        source="Egypt Exploration Society",
        section="media",
        kind="video",
    )
    assert len(videos) == 1
    assert videos[0].kind == "video"
    assert videos[0].thumbnail == "https://i.ytimg.com/vi/abc123/hqdefault.jpg"
    assert videos[0].url.startswith("https://www.youtube.com/watch")

    pods = fetch_rss(
        "https://rss.buzzsprout.com/2530370.rss",
        source="Voices of Ancient Egypt",
        section="media",
        kind="podcast",
    )
    assert len(pods) == 1
    assert pods[0].kind == "podcast"
    assert pods[0].url == (
        "https://www.buzzsprout.com/2530370/episodes/111-episode-1"
    )
    assert pods[0].thumbnail == "https://example.com/cover.jpg"


def test_rss_skips_google_news_feed_logo_for_articles(monkeypatch):
    """Google News channel logos must not become per-article thumbnails."""
    body = b"""<?xml version="1.0"?>
    <rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
      <channel>
        <title>Google News</title>
        <image>
          <url>https://lh3.googleusercontent.com/logo=w256</url>
        </image>
        <item>
          <title>Kenya dig reveals Iron Age settlement</title>
          <link>https://news.google.com/articles/kenya-1</link>
          <description>Archaeology coverage from an African outlet.</description>
          <pubDate>Mon, 01 Jun 2026 12:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        @property
        def content(self):
            return body

    monkeypatch.setattr(
        "src.fetchers.rss.requests.get", lambda *a, **k: FakeResponse()
    )
    items = fetch_rss(
        "https://news.google.com/rss/search?q=Kenya+archaeology",
        source="Google News East Africa archaeology",
        section="news",
        kind="article",
    )
    assert len(items) == 1
    assert items[0].thumbnail is None


def test_fetch_scholar_entry_combines_platforms(monkeypatch):
    monkeypatch.setattr(
        "src.fetchers.scholars.fetch_bluesky",
        lambda handle, **kw: [
            Item(
                id="b1",
                title="Bluesky post",
                url="https://bsky.app/profile/x/post/1",
                source=kw.get("source", "x"),
                section="field",
                published=datetime(2024, 1, 1, tzinfo=timezone.utc),
                snippet="field note",
                kind="post",
            )
        ],
    )
    monkeypatch.setattr(
        "src.fetchers.scholars.fetch_rss",
        lambda url, source, section, kind="post", timeout=20: [
            Item(
                id="m1",
                title="Mastodon post",
                url="https://archaeo.social/@x/1",
                source=source,
                section=section,
                published=datetime(2024, 1, 2, tzinfo=timezone.utc),
                snippet="mastodon note",
                kind=kind,
            )
        ],
    )
    items = fetch_scholar_entry(
        {
            "name": "Example Scholar",
            "bluesky": "example.bsky.social",
            "mastodon": "https://archaeo.social/@example",
            "filter": "none",
        }
    )
    assert {item.id for item in items} == {"b1", "m1"}


def test_pipeline_field_and_media_resilient(monkeypatch, tmp_path):
    def fake_load_all_configs():
        return {
            "sources": {
                "sources": [
                    {
                        "name": "Broken Media",
                        "url": "https://example.invalid/missing.xml",
                        "type": "rss",
                        "section": "media",
                        "filter": "none",
                        "kind": "video",
                    },
                    {
                        "name": "EES Stub",
                        "url": "https://example.com/yt.xml",
                        "type": "rss",
                        "section": "media",
                        "filter": "none",
                        "kind": "video",
                    },
                ]
            },
            "keywords": {
                "africa": ["Africa"],
                "archaeology": ["archaeology"],
                "exclusions": [],
            },
            "scholars": {
                "scholars": [
                    {
                        "name": "Broken Scholar",
                        "bluesky": "missing.bsky.social",
                        "filter": "none",
                    },
                    {
                        "name": "Good Scholar",
                        "bluesky": "good.bsky.social",
                        "filter": "none",
                    },
                ]
            },
            "curated": {"on_this_day": [], "site_of_the_week": []},
        }

    def fake_fetch_rss(url, source, section, kind="article", timeout=20):
        if "invalid" in url or "missing" in url:
            raise FetchError(f"Failed to download RSS feed {source!r}")
        return [
            Item(
                id="vid1",
                title="African archaeology lecture",
                url="https://www.youtube.com/watch?v=1",
                source=source,
                section=section,
                published=datetime(2026, 11, 1, tzinfo=timezone.utc),
                snippet="A lecture snippet",
                kind=kind,
                thumbnail="https://i.ytimg.com/vi/1/hqdefault.jpg",
            )
        ]

    def fake_fetch_scholar(entry):
        name = entry.get("name")
        if name == "Broken Scholar":
            raise FetchError("nope")
        return [
            Item(
                id="post1",
                title="Field update from Africa",
                url="https://bsky.app/profile/good.bsky.social/post/1",
                source=name,
                section="field",
                published=datetime(2026, 11, 2, tzinfo=timezone.utc),
                snippet="Excavation note",
                kind="post",
            )
        ]

    monkeypatch.setattr("src.main.load_all_configs", fake_load_all_configs)
    monkeypatch.setattr("src.main.fetch_rss", fake_fetch_rss)
    monkeypatch.setattr("src.main.fetch_scholar_entry", fake_fetch_scholar)

    items_path = tmp_path / "items.json"
    out = tmp_path / "out"
    assert (
        main(
            [
                "--sections",
                "field,media",
                "--items-path",
                str(items_path),
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    assert items_path.exists()
    assert (out / "index.html").exists()
    assert (out / "field.html").exists()
    assert (out / "media.html").exists()
