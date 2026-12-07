"""Tests for Phase 1 config loading."""

from __future__ import annotations

from src.config import CONFIG_DIR, load_all_configs, load_config


def test_config_dir_exists():
    assert CONFIG_DIR.is_dir()


def test_load_keywords():
    keywords = load_config("keywords")
    assert "africa" in keywords
    assert "archaeology" in keywords
    assert "exclusions" in keywords
    assert "Africa" in keywords["africa"]
    assert "archaeology" in keywords["archaeology"]
    assert isinstance(keywords["exclusions"], list)


def test_load_sources_scholars_curated():
    sources = load_config("sources")
    scholars = load_config("scholars")
    curated = load_config("curated")
    source_list = sources.get("sources") or []
    assert isinstance(source_list, list)
    assert len(source_list) >= 1
    assert all("name" in entry and "type" in entry for entry in source_list)
    for entry in source_list:
        if entry.get("type") == "rss":
            assert "url" in entry
        else:
            assert "query" in entry or "url" in entry
    media = [entry for entry in source_list if entry.get("section") == "media"]
    assert media, "Phase 6 expects media sources in sources.yaml"
    assert all(entry.get("kind") in {"video", "podcast"} for entry in media)

    scholar_list = scholars.get("scholars") or []
    assert isinstance(scholar_list, list)
    assert len(scholar_list) >= 1
    for entry in scholar_list:
        assert entry.get("name")
        assert entry.get("filter") in {
            "none",
            "archaeology_only",
            "africa_and_archaeology",
        }
        assert entry.get("bluesky") or entry.get("mastodon") or entry.get("blog_rss")
    assert curated.get("on_this_day") == []
    assert curated.get("site_of_the_week") == []


def test_load_all_configs():
    configs = load_all_configs()
    assert set(configs) == {"sources", "keywords", "scholars", "curated"}
