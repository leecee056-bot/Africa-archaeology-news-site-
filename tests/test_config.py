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
    assert sources.get("sources") == []
    assert scholars.get("scholars") == []
    assert curated.get("on_this_day") == []
    assert curated.get("site_of_the_week") == []


def test_load_all_configs():
    configs = load_all_configs()
    assert set(configs) == {"sources", "keywords", "scholars", "curated"}
