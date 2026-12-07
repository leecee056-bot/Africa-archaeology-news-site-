"""Unit tests for keyword filtering."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.filters import matches_keywords
from src.models import Item


def _item(title: str, snippet: str = "") -> Item:
    return Item(
        id="x",
        title=title,
        url="https://example.com/a",
        source="Test",
        section="news",
        published=datetime(2024, 1, 1, tzinfo=timezone.utc),
        snippet=snippet,
        kind="article",
    )


AFRICA = ["Africa", "African", "Egypt", "Mali", "Chad", "Guinea", "Niger", "Somalia"]
ARCHAEOLOGY = ["archaeology", "archaeological", "excavation", "tomb", "ancient"]
EXCLUSIONS = ["football", "election", "stock market"]


def test_mali_matches_whole_word():
    item = _item("New excavation in Mali reveals ancient city")
    assert matches_keywords(
        item, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_somalia_does_not_match_mali_term():
    # "Mali" must not match inside "Somalia".
    item = _item("Archaeological survey begins in Somalia")
    # Has archaeology + Somalia (listed), so this WOULD pass if Somalia is in africa list.
    # The regression we care about: matching the term Mali against Somalia text.
    from src.filters import _contains_term

    assert not _contains_term("Archaeological survey begins in Somalia", "Mali")
    assert not _contains_term("somalia", "Mali")


def test_somalia_text_without_mali_list_term_only():
    """If only Mali is the africa term, Somalia headlines must not pass."""
    item = _item("News from Somalia about local politics and football")
    assert not matches_keywords(
        item, ["Mali"], ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_exclusion_drops_item():
    item = _item("Egypt archaeology team celebrates election win")
    assert not matches_keywords(
        item, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_exclusion_football():
    item = _item("African archaeology conference delayed by football riots")
    assert not matches_keywords(
        item, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "none"
    )


def test_mode_none_keeps_unrelated():
    item = _item("Stock tips for beginners", "Pure finance story")
    # exclusions still apply
    assert matches_keywords(
        item, AFRICA, ARCHAEOLOGY, ["football"], "none"
    )


def test_mode_archaeology_only():
    keep = _item("Tomb opened near the capital")
    drop = _item("Trade deal signed near the capital")
    assert matches_keywords(keep, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "archaeology_only")
    assert not matches_keywords(drop, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "archaeology_only")


def test_mode_africa_and_archaeology_requires_both():
    both = _item("Excavation in Egypt finds pottery")
    africa_only = _item("Egypt signs new trade pact")
    archaeology_only = _item("Excavation finds pottery in France")
    assert matches_keywords(both, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology")
    assert not matches_keywords(
        africa_only, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )
    assert not matches_keywords(
        archaeology_only, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_checks_snippet_as_well_as_title():
    item = _item("Field update", "Researchers report an excavation in Mali")
    assert matches_keywords(
        item, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_ambiguous_chad_requires_archaeology_context():
    with_context = _item("Chad site yields ancient tools")
    without = _item("Chad visits Paris for talks")
    assert matches_keywords(
        with_context, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )
    assert not matches_keywords(
        without, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_guinea_pig_does_not_count_as_guinea():
    item = _item("Guinea pig genetics and ancient DNA study")
    # archaeology present via "ancient", but Guinea is blocked by "guinea pig"
    # and no other africa term → reject for africa_and_archaeology
    assert not matches_keywords(
        item, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        matches_keywords(_item("Egypt tomb"), AFRICA, ARCHAEOLOGY, EXCLUSIONS, "strict")
