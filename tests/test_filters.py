"""Unit tests for keyword filtering."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.config import load_config
from src.filters import (
    _contains_term,
    build_source_exclusion_overlays,
    build_source_filter_modes,
    build_source_weights,
    filter_stored_items,
    matches_keywords,
    merged_exclusions,
)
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
    with_context = _item("Chad excavation yields stone tools")
    without = _item("Chad visits Paris for talks")
    assert matches_keywords(
        with_context, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )
    assert not matches_keywords(
        without, AFRICA, ARCHAEOLOGY, EXCLUSIONS, "africa_and_archaeology"
    )


def test_weak_ancient_alone_is_not_enough():
    """Bare 'ancient' is a weak signal and must not pass alone."""
    africa, archaeology, exclusions = _live_lists()
    assert not matches_keywords(
        _item("Ancient trade routes still shape West African markets"),
        africa,
        archaeology,
        exclusions,
        "africa_and_archaeology",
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


def _live_lists():
    keywords = load_config("keywords")
    return (
        list(keywords["africa"]),
        list(keywords["archaeology"]),
        list(keywords["exclusions"]),
    )


def test_unrelated_bbc_style_titles_fail_with_live_keywords():
    africa, archaeology, exclusions = _live_lists()
    junk = [
        _item("Strathclyde University evacuated and exams cancelled after reports of gas leak"),
        _item(
            "Eisenkot in talks to broaden coalition ahead of vote that would unseat Netanyahu as Israel PM"
        ),
        _item("New stained-glass windows unveiled in Notre-Dame Cathedral"),
        _item("The safari helping rescue the world's most trafficked mammal"),
        _item("Stonehenge to hold weddings inside stone circle from 2027"),
        _item("Historic Glasgow 'steamie' to be reopened as a cultural hub"),
        _item(
            "Those found culpable to face sanctions – BoG probes errors in new heritage notes",
            "Bank of Ghana heritage series banknotes",
        ),
        _item(
            "Trump plans to use $300m TikTok settlement to fund triumphal arch",
            "Politics and markets coverage from Lagos",
        ),
        _item("Climate summit opens in Geneva with new emissions pledge"),
        _item("Premier League transfer window: African stars on the move"),
    ]
    for item in junk:
        assert not matches_keywords(
            item, africa, archaeology, exclusions, "africa_and_archaeology"
        ), item.title


def test_true_african_archaeology_titles_pass_with_live_keywords():
    africa, archaeology, exclusions = _live_lists()
    keepers = [
        _item("Excavation in Kenya reveals Middle Stone Age tools at Olorgesailie"),
        _item("Nubian exhibition opens with Kerma artefacts from archaeological digs"),
        _item("Homo naledi fossils from Rising Star Cave, South Africa, redraw human origins"),
        _item("Rock art survey documents new Saharan panels in Algeria"),
        _item(
            "Geoarchaeology of the Nile floodplain",
            "Stratigraphy and excavation near Luxor, Egypt",
        ),
        _item("Palaeoanthropology fieldwork resumes at Olduvai Gorge, Tanzania"),
        _item("Great Zimbabwe stonework conservation and archaeological heritage"),
        _item("Discover Archaeology - The Egyptology Track"),
        _item("Medieval Swahili coast excavation uncovers Kilwa pottery"),
        _item("Iron smelting furnaces excavated in Senegal reveal West African metallurgy"),
        _item("Kem Kem dinosaur fossils in Morocco expand Cretaceous paleontology"),
        _item("Acheulean stone tools from Kenya illuminate early human technology"),
    ]
    for item in keepers:
        assert matches_keywords(
            item, africa, archaeology, exclusions, "africa_and_archaeology"
        ), item.title


def test_tracked_dig_sites_still_pass_with_live_keywords():
    """UNESCO / historical place digs must publish; tourism fluff still fails."""
    keywords = load_config("keywords")
    keepers = [
        _item("Excavation renews research at Great Zimbabwe stone enclosures"),
        _item("Fossil hominin finds reported from Sterkfontein Cave dig"),
        _item("Archaeologists survey Gedi Swahili ruins after monsoon damage"),
        _item("Rock art documentation project advances at Twyfelfontein"),
        _item("Kerma cemetery excavation yields new Kerma-period burials"),
    ]
    for item in keepers:
        assert matches_keywords(
            item,
            keywords["africa"],
            keywords["archaeology"],
            keywords["exclusions"],
            "africa_and_archaeology",
        ), item.title


def test_off_topic_heritage_junk_fails_with_live_keywords():
    """Lee screenshot / feedback: bare heritage and lifestyle noise must not pass."""
    africa, archaeology, exclusions = _live_lists()
    junk = [
        _item(
            "A chiral metasurface inspired by South African rock art for strong circular dichroism in the near-infrared regime"
        ),
        _item("Today in Africa: UNESCO living heritage wins and Afro-optimism rises - OkayAfrica"),
        _item("Tanzania pledges to bolster conservation of all designated World Heritage Sites - Daily News"),
        _item(
            "Heritage targets Nigerian contractors for 2027 production expansion, demands higher capacity - The Sun Nigeria"
        ),
        _item("Morocco seeks game studios to gamify cultural heritage and tourism - Yabiladi.com"),
        _item(
            "Woven from heritage, built with data, grad's booming business is bringing Ghana's smocks to the world - ASU News"
        ),
        _item(
            "Kenyans in Ghana Celebrate Jamhuri Day, Reaffirming Unity, Heritage and Community Spirit - Financial Fortune Media"
        ),
        _item(
            "Hunting, gathering and eating from the forest may no longer be possible in the same way",
            "Yet these practices remain central to how many community members understand their heritage and their place in the natural world.",
        ),
        _item(
            "Protect households, not fossil fuel subsidies: A fairer path for South Africa - Mail & Guardian"
        ),
        _item(
            "Egyptian Billionaire Naguib Sawiris Brings Smart Technology to Giza Pyramids - CEOWORLD magazine"
        ),
        _item(
            "Egyptian billionaire Naguib Sawiris taps Vodafone Egypt to bring smart technology to Giza Pyramids"
        ),
        _item(
            "A traveler got into an Egyptian excavation closed to visitors after watching a Netflix documentary"
        ),
        _item("Atlantis rediscovered beneath the Sahara — Ancient Origins special"),
        _item("Ancient Aliens and the pyramids of Egypt"),
    ]
    for item in junk:
        assert not matches_keywords(
            item, africa, archaeology, exclusions, "africa_and_archaeology"
        ), item.title
        assert not matches_keywords(
            item, africa, archaeology, exclusions, "archaeology_only"
        ), item.title


def test_premium_dig_and_fossil_titles_still_pass():
    africa, archaeology, exclusions = _live_lists()
    keepers = [
        _item("Oldowan stone tools excavated at Olduvai Gorge, Tanzania"),
        _item("Kanem-Bornu ironworking furnaces excavated in the Sahel"),
        _item("Hausa city-states archaeology survey documents Kano earthworks"),
        _item("Dinaledi chamber Homo naledi fossils, South Africa"),
        _item("Tendaguru dinosaur beds in Tanzania expand Mesozoic paleontology"),
        _item("Mauritania Awdaghost excavation yields medieval trade artefacts"),
    ]
    for item in keepers:
        assert matches_keywords(
            item, africa, archaeology, exclusions, "africa_and_archaeology"
        ), item.title


def test_per_source_exclusion_overlay_and_weights():
    sources = load_config("sources")
    overlays = build_source_exclusion_overlays(sources, {})
    weights = build_source_weights(sources, {})
    assert "Atlantis" in overlays.get("Ancient Origins", [])
    assert weights.get("SAPIENS", 0) >= 10
    assert weights.get("ScienceDaily Paleontology", 0) >= 10
    africa, archaeology, exclusions = _live_lists()
    combined = merged_exclusions(exclusions, "Ancient Origins", overlays)
    assert "forbidden archaeology" in combined
    modes = build_source_filter_modes(sources, {})
    assert modes.get("Internet Archive African archaeology") == "africa_and_archaeology"


def test_near_east_titles_fail_without_africa_terms():
    """Media/Near East lectures must not pass africa_and_archaeology alone."""
    africa, archaeology, exclusions = _live_lists()
    near_east = [
        _item(
            "James Osborne | Great King Hartapu and Beyond: Türkmen-Karahöyük and an Iron Age Ruler"
        ),
        _item("Discover Archaeology - The Assyriology Track"),
        _item(
            "The Manufacture and Distribution of Pottery at Pompeii",
            "Lecture on Roman ceramic workshops in Italy",
        ),
        _item("The Epic of Gilgamesh, Lecture by Andrew George"),
        _item("Women and Domestic Spaces at Iron II Tel Halif"),
        _item("Mesopotamian temples and cuneiform archives in Assyria"),
        _item("Anatolian hieroglyphs and Hittite royal inscriptions"),
        _item("Vindolanda Tablets"),
        _item("How the Bayeux Tapestry was moved"),
        _item("Stonehenge and Newgrange: Winter Solstice Secrets Revealed"),
    ]
    for item in near_east:
        assert not matches_keywords(
            item, africa, archaeology, exclusions, "africa_and_archaeology"
        ), item.title


def test_egypt_as_africa_media_titles_still_pass():
    africa, archaeology, exclusions = _live_lists()
    item = _item(
        'The Camera, The Eye, and the Past," Lecture by Charles F. Nims, May 22, 1978',
        "Nims discusses archaeological photography documenting Egyptian excavation sites",
    )
    assert matches_keywords(
        item, africa, archaeology, exclusions, "africa_and_archaeology"
    )


def test_mali_somalia_safeguard_with_live_africa_list():
    africa, archaeology, exclusions = _live_lists()
    assert "Mali" in africa
    assert "Somalia" in africa
    assert not _contains_term("Archaeological survey begins in Somalia", "Mali")
    somalia = _item("Archaeological survey begins in Somalia")
    assert matches_keywords(
        somalia, africa, archaeology, exclusions, "africa_and_archaeology"
    )


def test_build_source_filter_modes_from_configs():
    modes = build_source_filter_modes(
        {"sources": [{"name": "BBC Science", "filter": "africa_and_archaeology"}]},
        {"scholars": [{"name": "Example Scholar", "filter": "archaeology_only"}]},
    )
    assert modes["BBC Science"] == "africa_and_archaeology"
    assert modes["Example Scholar"] == "archaeology_only"


def test_filter_stored_items_drops_unrelated_and_keeps_relevant():
    africa, archaeology, exclusions = _live_lists()
    keep = _item("Nubian tomb excavation near Kerma")
    keep.source = "Google News Sudan archaeology"
    drop = _item("Stonehenge to hold weddings inside stone circle from 2027")
    drop.source = "Google News BBC archaeology Africa"
    kept, removed = filter_stored_items(
        [keep, drop],
        africa,
        archaeology,
        exclusions,
        {
            "Google News Sudan archaeology": "africa_and_archaeology",
            "Google News BBC archaeology Africa": "africa_and_archaeology",
        },
    )
    assert removed == 1
    assert [item.id for item in kept] == [keep.id]
