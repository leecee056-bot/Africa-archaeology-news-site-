"""Tests for HTML rendering (source balance + UI pack)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from src.models import Item
from src.render import (
    HOME_LATEST_COUNT,
    HOME_PREVIEW_COUNT,
    JUST_IN_COUNT,
    RESEARCH_RAIL_COUNT,
    SITE_TAGLINE,
    TRENDING_STRIP_COUNT,
    WATCH_RAIL_COUNT,
    card_snippet,
    collect_source_names,
    coverage_callout,
    display_source,
    display_title,
    expand_snippet,
    group_by_section,
    is_egypt_heavy,
    kind_label,
    pick_featured,
    pick_latest_grid,
    pick_past_stories,
    pick_research_rail,
    pick_trending_strip,
    place_href,
    place_tag,
    prioritize_media_items,
    render_site,
    thumbnail_quality,
    topic_tag,
    topic_tag_for_item,
    usable_thumbnail,
)
from src.store import load_items
from src.ui_later import HERO_CAROUSEL_INTERVAL_MS, pick_carousel


def _item(**overrides) -> Item:
    base = dict(
        id="abc123",
        title="Kerma layers revealed in Sudan dig",
        url="https://example.org/kerma",
        source="Example Archaeology",
        section="news",
        published=datetime(2026, 5, 21, 12, 0, tzinfo=timezone.utc),
        snippet="Excavators uncovered new occupational layers at a Kerma-period site.",
        kind="article",
        thumbnail="https://example.org/thumb.jpg",
    )
    base.update(overrides)
    return Item(**base)


def test_kind_label_uppercases() -> None:
    assert kind_label("paper") == "PAPER"
    assert kind_label("podcast") == "PODCAST"


def test_group_by_section_sorts_newest_first() -> None:
    older = _item(id="1", title="Older", published=datetime(2026, 1, 1, tzinfo=timezone.utc))
    newer = _item(id="2", title="Newer", published=datetime(2026, 6, 1, tzinfo=timezone.utc))
    grouped = group_by_section([older, newer])
    assert [item.id for item in grouped["news"]] == ["2", "1"]


def test_usable_thumbnail_skips_google_news_logo() -> None:
    assert (
        usable_thumbnail("https://i.ytimg.com/vi/abc/hqdefault.jpg")
        == "https://i.ytimg.com/vi/abc/maxresdefault.jpg"
    )
    assert thumbnail_quality("https://i.ytimg.com/vi/abc/maxresdefault.jpg") >= 80
    assert thumbnail_quality("https://i.ytimg.com/vi/abc/hq720.jpg") >= 90
    # Tiny YouTube tokens are upgraded toward maxres (≥720p-class preference).
    assert (
        usable_thumbnail("https://i.ytimg.com/vi/abc/mqdefault.jpg")
        == "https://i.ytimg.com/vi/abc/maxresdefault.jpg"
    )
    assert usable_thumbnail("https://cdn.example.org/photo=w256.jpg") is None
    assert (
        usable_thumbnail(
            "https://lh3.googleusercontent.com/-DR60l-K8vnyi99NZovm9HlXyZwQ85GMDxiwJWzoasZYCUrPuUM_P_4Rb7ei03j-0nRs0c4F=w256"
        )
        is None
    )
    assert usable_thumbnail("https://www.sciencedaily.com/images/scidaily-logo-rss.png") is None
    assert usable_thumbnail("https://storage.buzzsprout.com/abc?.jpg") is None
    assert usable_thumbnail("https://example.org/site.ico") is None


def test_pick_carousel_diverse_pipeline_not_one_source() -> None:
    items = [
        _item(
            id="ht1",
            title="Sundiata oral history lecture",
            source="Home Team History",
            section="media",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/aaa/hqdefault.jpg",
            published=datetime(2026, 8, 10, tzinfo=timezone.utc),
        ),
        _item(
            id="ht2",
            title="Mali empire sequel",
            source="Home Team History",
            section="media",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/bbb/hqdefault.jpg",
            published=datetime(2026, 8, 9, tzinfo=timezone.utc),
        ),
        _item(
            id="n1",
            title="Kenya excavation opens Iron Age layers",
            source="Google News Kenya archaeology",
            section="news",
            kind="article",
            thumbnail="https://example.org/kenya-wide.jpg",
            published=datetime(2026, 8, 8, tzinfo=timezone.utc),
        ),
        _item(
            id="r1",
            title="Nok culture pottery study",
            source="OpenAlex African archaeology",
            section="research",
            kind="paper",
            thumbnail="https://example.org/nok.jpg",
            published=datetime(2026, 8, 7, tzinfo=timezone.utc),
        ),
        _item(
            id="v1",
            title="Bones and Stones Lesotho archaeology",
            source="Bones and Stones",
            section="media",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/ccc/hqdefault.jpg",
            published=datetime(2026, 8, 6, tzinfo=timezone.utc),
        ),
    ]
    slides = pick_carousel(items, limit=4)
    assert len(slides) >= 3
    sources = [item.source for item in slides]
    assert sources.count("Home Team History") <= 1
    assert any(item.section == "news" for item in slides)
    assert any(item.section == "media" for item in slides)
    assert HERO_CAROUSEL_INTERVAL_MS >= 120_000


def test_pick_trending_strip_diversifies_sections() -> None:
    items = [
        _item(id="n1", section="news", title="News 1", published=datetime(2026, 6, 6, tzinfo=timezone.utc)),
        _item(id="n2", section="news", title="News 2", published=datetime(2026, 6, 5, tzinfo=timezone.utc)),
        _item(
            id="r1",
            section="research",
            title="Research 1",
            kind="paper",
            published=datetime(2026, 6, 4, tzinfo=timezone.utc),
        ),
        _item(
            id="m1",
            section="media",
            title="Video 1",
            kind="video",
            published=datetime(2026, 6, 3, tzinfo=timezone.utc),
        ),
    ]
    strip = pick_trending_strip(items, limit=3)
    assert [item.section for item in strip] == ["news", "research", "media"]


def test_topic_tag_classifies_periods_and_fields() -> None:
    assert topic_tag("Morocco Kem Kem dinosaur dig", "") == "paleontology"
    assert topic_tag("Sterkfontein hominin fossil study", "") == "human-origins"
    assert topic_tag("Iron smelting furnaces in Senegal", "") == "metallurgy"
    assert topic_tag("Acheulean handaxes from Kenya", "") == "stone-tools"
    assert topic_tag("Medieval Swahili coast excavation", "") == "medieval"
    assert topic_tag("Oral history and community archaeology in Ghana", "") == "anthropology"
    assert topic_tag("Generic pottery report from Zambia", "") == "general"


def test_pick_latest_grid_soft_caps_single_topic() -> None:
    dinosaurs = [
        _item(
            id=f"d{i}",
            title=f"Kem Kem dinosaur fossil find {i}",
            snippet="Cretaceous paleontology in Morocco",
            source="Google News paleontology Africa",
            published=datetime(2026, 8, i + 1, tzinfo=timezone.utc),
        )
        for i in range(8)
    ]
    mixed = [
        _item(
            id="m1",
            title="Medieval Timbuktu manuscript archaeology",
            snippet="Islamic archaeology in Mali",
            source="Google News medieval Africa archaeology",
            published=datetime(2026, 8, 20, tzinfo=timezone.utc),
        ),
        _item(
            id="s1",
            title="Stone tools from Middle Stone Age Kenya",
            snippet="Lithic technology and Acheulean context",
            source="Google News stone tools Africa",
            published=datetime(2026, 8, 19, tzinfo=timezone.utc),
        ),
        _item(
            id="a1",
            title="Oral history and repatriation in Nigeria",
            snippet="Community archaeology and anthropology",
            source="Google News anthropology Africa",
            published=datetime(2026, 8, 18, tzinfo=timezone.utc),
        ),
    ]
    grid = pick_latest_grid(dinosaurs + mixed, limit=6)
    paleo_count = sum(1 for item in grid if topic_tag_for_item(item) == "paleontology")
    assert paleo_count <= 2
    assert any(item.id == "m1" for item in grid)
    assert any(item.id in {"s1", "a1"} for item in grid)


def test_pick_carousel_mixes_topics() -> None:
    items = [
        _item(
            id=f"d{i}",
            title=f"Africa dinosaur discovery {i}",
            snippet="Jurassic paleontology Tendaguru",
            source=f"Paleo Outlet {i}",
            section="news",
            kind="article",
            thumbnail=f"https://example.org/dino{i}.jpg",
            published=datetime(2026, 9, 10 - i, tzinfo=timezone.utc),
        )
        for i in range(4)
    ] + [
        _item(
            id="met1",
            title="Iron smelting archaeology in West Africa",
            snippet="Metallurgy bloomery furnaces Senegal",
            source="Google News metallurgy Africa",
            section="news",
            kind="article",
            thumbnail="https://example.org/metal.jpg",
            published=datetime(2026, 9, 5, tzinfo=timezone.utc),
        ),
        _item(
            id="vid1",
            title="Bones and Stones Lesotho archaeology lecture",
            source="Bones and Stones",
            section="media",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/ccc/hqdefault.jpg",
            published=datetime(2026, 9, 4, tzinfo=timezone.utc),
        ),
    ]
    slides = pick_carousel(items, limit=4)
    topics = [topic_tag_for_item(item) for item in slides]
    assert topics.count("paleontology") <= 2
    assert "metallurgy" in topics or any(item.id == "vid1" for item in slides)


def test_pick_latest_grid_soft_caps_single_country_and_mixes_regions() -> None:
    kenya = [
        _item(
            id=f"k{i}",
            title=f"Kenya excavation opens Iron Age layers {i}",
            snippet="Field update from the Rift Valley",
            source="Google News Kenya archaeology",
            published=datetime(2026, 9, i + 1, tzinfo=timezone.utc),
        )
        for i in range(8)
    ]
    mixed = [
        _item(
            id="m1",
            title="Mali Djenné excavation yields medieval pottery",
            snippet="Islamic archaeology on the Niger inland delta",
            source="Google News Mali archaeology",
            published=datetime(2026, 9, 20, tzinfo=timezone.utc),
        ),
        _item(
            id="s1",
            title="Sterkfontein fossil study in South Africa",
            snippet="Palaeoanthropology at the Cradle of Humankind",
            source="Google News South Africa archaeology",
            published=datetime(2026, 9, 19, tzinfo=timezone.utc),
        ),
        _item(
            id="t1",
            title="Tunisia Carthage dig uncovers Punic artefacts",
            snippet="Excavation near the ancient harbour",
            source="Google News Tunisia archaeology",
            published=datetime(2026, 9, 18, tzinfo=timezone.utc),
        ),
        _item(
            id="c1",
            title="Cameroon ironworking archaeology survey",
            snippet="Bloomery furnaces recorded in the forest zone",
            source="Google News Cameroon archaeology",
            published=datetime(2026, 9, 17, tzinfo=timezone.utc),
        ),
    ]
    grid = pick_latest_grid(kenya + mixed, limit=6)
    kenya_count = sum(1 for item in grid if "Kenya" in item.title)
    assert kenya_count <= 2
    places = {place_tag(item.title, item.snippet) for item in grid}
    assert len([p for p in places if p]) >= 3


def test_place_tag_prefers_title_over_snippet() -> None:
    assert (
        place_tag(
            "Kenya excavation opens Iron Age layers",
            "Comparisons with Kerma-period Sudanese pottery",
        )
        == "Kenya"
    )


def test_home_picks_soft_cap_egypt_heavy() -> None:
    egypt = [
        _item(
            id=f"e{i}",
            title=f"Egyptian tomb find {i}",
            source="Google News Egypt archaeology",
            published=datetime(2026, 7, i + 1, tzinfo=timezone.utc),
        )
        for i in range(8)
    ]
    wider = [
        _item(
            id="k1",
            title="Kenya excavation opens Iron Age layers",
            source="Google News Kenya archaeology",
            published=datetime(2026, 7, 20, tzinfo=timezone.utc),
        ),
        _item(
            id="s1",
            title="Sterkfontein fossil study",
            source="Google News South Africa archaeology",
            published=datetime(2026, 7, 19, tzinfo=timezone.utc),
        ),
        _item(
            id="n1",
            title="Nok culture pottery in Nigeria",
            source="Google News Nigeria archaeology",
            published=datetime(2026, 7, 18, tzinfo=timezone.utc),
        ),
    ]
    grid = pick_latest_grid(egypt + wider, limit=6)
    assert sum(1 for item in grid if not is_egypt_heavy(item)) == 3
    assert sum(1 for item in grid if is_egypt_heavy(item)) <= 2
    assert any(item.id == "k1" for item in grid)

    more_wide = wider + [
        _item(
            id=f"w{i}",
            title=f"Senegal excavation survey {i}",
            snippet="Archaeological survey along the Senegal River",
            source="Google News Senegal archaeology",
            published=datetime(2026, 7, 17 - i, tzinfo=timezone.utc),
        )
        for i in range(6)
    ]
    grid2 = pick_latest_grid(egypt + more_wide, limit=6)
    assert sum(1 for item in grid2 if is_egypt_heavy(item)) <= 2
    assert sum(1 for item in grid2 if not is_egypt_heavy(item)) >= 4

    featured = pick_featured(egypt + wider)
    assert featured is not None
    assert not is_egypt_heavy(featured)


def test_prioritize_media_items_puts_videos_first() -> None:
    podcast = _item(id="p1", section="media", kind="podcast", title="Pod", thumbnail=None)
    video_plain = _item(
        id="v1",
        section="media",
        kind="video",
        title="Vid plain",
        thumbnail=None,
        published=datetime(2026, 6, 2, tzinfo=timezone.utc),
    )
    video_thumb = _item(
        id="v2",
        section="media",
        kind="video",
        title="Vid thumb",
        thumbnail="https://i.ytimg.com/vi/abc/hqdefault.jpg",
        published=datetime(2026, 6, 1, tzinfo=timezone.utc),
    )
    ordered = prioritize_media_items([podcast, video_plain, video_thumb])
    assert [item.id for item in ordered] == ["v2", "v1", "p1"]


def test_pick_featured_prefers_thumbnail() -> None:
    plain = _item(id="1", thumbnail=None, title="No image")
    pictured = _item(
        id="2",
        thumbnail="https://example.org/a.jpg",
        title="With image",
        published=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    assert pick_featured([plain, pictured]) is pictured


def test_pick_featured_prefers_usable_media_thumbnail() -> None:
    logo = _item(
        id="1",
        title="News with logo thumb",
        thumbnail="https://lh3.googleusercontent.com/logo=w256",
        published=datetime(2026, 6, 1, tzinfo=timezone.utc),
        section="news",
        kind="article",
    )
    video = _item(
        id="2",
        title="Excavation lecture",
        url="https://example.org/video",
        source="YouTube sample",
        section="media",
        kind="video",
        thumbnail="https://i.ytimg.com/vi/abc/hqdefault.jpg",
        published=datetime(2026, 5, 1, tzinfo=timezone.utc),
    )
    assert pick_featured([logo, video]) is video


def test_collect_source_names_merges_sources_and_scholars() -> None:
    names = collect_source_names(
        {"sources": [{"name": "HeritageDaily"}, {"name": "Azania"}]},
        {"scholars": [{"name": "Justin Pargeter"}, {"name": "Azania"}]},
    )
    assert names == ["Azania", "Azania (scholar)", "HeritageDaily", "Justin Pargeter (scholar)"]


def test_display_helpers() -> None:
    assert display_source("Google News Egypt archaeology") == "Google News · Egypt"
    assert display_title("THIS IS ALL CAPS TITLE") == "This is all caps title"
    assert display_title("Mixed Case Title") == "Mixed Case Title"
    assert card_snippet("Same title", "Same title") is None
    assert card_snippet("A longer unique snippet about Kerma layers in Sudan digs.") is not None
    assert place_tag("Kerma layers in Sudan", "") == "Sudan"

    egypt_heavy = [
        _item(id=f"e{i}", title=f"Egypt tomb find {i}", snippet="Egyptian archaeology")
        for i in range(8)
    ] + [
        _item(
            id="k1",
            title="Kenya fossil bed",
            snippet="Kenyan rift research",
            section="research",
            kind="paper",
        ),
        _item(
            id="m1",
            title="Mali manuscript",
            snippet="Timbuktu archive",
            section="archive",
            kind="book",
        ),
    ]
    callout = coverage_callout(egypt_heavy)
    assert callout is not None
    assert "Kenya" in callout["also"] or "Mali" in callout["also"]


def test_render_site_writes_index_and_section(tmp_path: Path) -> None:
    items = [
        _item(),
        _item(
            id="res1",
            title="Open access paper on Aksum",
            url="https://example.org/aksum",
            source="OpenAlex sample",
            section="research",
            kind="paper",
            thumbnail=None,
        ),
        _item(
            id="vid1",
            title="Leakey lecture on Olduvai",
            url="https://www.youtube.com/watch?v=abc123",
            source="Leakey Foundation",
            section="media",
            kind="video",
            thumbnail="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
            published=datetime(2026, 5, 20, 12, 0, tzinfo=timezone.utc),
        ),
        _item(
            id="n2",
            title="Senegal heritage survey advances",
            url="https://example.org/senegal",
            source="Google News Senegal archaeology",
            section="news",
            kind="article",
            thumbnail="https://example.org/senegal.jpg",
            published=datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc),
        ),
        _item(
            id="n3",
            title="Sudan Kerma follow-up report",
            url="https://example.org/kerma-2",
            source="Phys.org Archaeology",
            section="news",
            kind="article",
            thumbnail="https://example.org/kerma2.jpg",
            published=datetime(2026, 5, 18, 12, 0, tzinfo=timezone.utc),
        ),
    ]
    out = render_site(
        items,
        tmp_path,
        source_names=["HeritageDaily", "Justin Pargeter (scholar)"],
        contact="removal@example.com",
    )
    index = (out / "index.html").read_text(encoding="utf-8")
    news = (out / "news.html").read_text(encoding="utf-8")
    research = (out / "research.html").read_text(encoding="utf-8")
    css = out / "static" / "style.css"
    search_js = out / "static" / "search.js"

    assert "Archaeology News Africa" in index
    assert 'data-hero-carousel' in index
    assert "maxresdefault.jpg" in index
    assert "data-hero-interval" in index
    assert "hero-is-carousel" in index or "hero-slide" in index
    assert "Unearthed" not in index
    assert "Kerma layers revealed" in index
    assert "Latest Discoveries" in index
    assert "See all discoveries" in index
    assert "Latest / Trending" in index
    assert "trending-strip" in index
    assert "See all Latest News" in index
    assert "removal@example.com" in index
    assert "Last updated" in index
    assert "Link-out aggregator" in index
    assert "HeritageDaily" in index
    assert "Justin Pargeter (scholar)" in index
    assert '<details class="sources-list">' in index
    assert 'id="sources-heading">Sources</summary>' in index
    assert 'open' not in index.split('<details class="sources-list">', 1)[1].split(">", 1)[0]
    sources_page = (out / "sources.html").read_text(encoding="utf-8")
    assert 'class="section-page sources-page"' in sources_page
    assert '<ul class="sources-directory">' in sources_page
    assert "data-site-search" in index
    assert "data-section-filter" in index
    assert "data-theme-select" in index
    assert "Match device" in index
    assert ">System<" not in index
    assert "data-reading-select" in index
    assert "E-ink" in index
    assert "logo-strata-mark.png" in index
    assert "favicon.svg" in index
    assert "apple-touch-icon.png" in index
    assert SITE_TAGLINE in index
    assert "Discoveries · Research · Field notes" not in index
    assert "latest-index" in index
    assert 'id="hero-heading"' in index
    assert "brand-hero" not in index
    assert 'class="hero-image"' in index
    assert (out / "static" / "logo-strata-mark.png").is_file()
    assert (out / "static" / "logo-strata.png").is_file()
    assert (out / "news.xml").is_file()
    assert 'src="https://example.org/thumb.jpg"' in index
    assert 'data-section="research"' in index
    assert 'href="https://example.org/kerma"' in index
    assert "Example Archaeology" in index
    assert "ARTICLE" in index
    assert "Skip to Latest" in index
    assert "Search needs JavaScript" in index
    assert "data-back-to-top" in index
    assert "Read more on-site" in index
    assert "Read the original" in index
    assert css.is_file()
    assert search_js.is_file()
    assert "data-site-search" in search_js.read_text(encoding="utf-8")
    assert "data-back-to-top" in search_js.read_text(encoding="utf-8")
    assert (out / "feed.xml").is_file()
    feed = (out / "feed.xml").read_text(encoding="utf-8")
    assert "Kerma layers revealed" in feed
    assert "Open access paper on Aksum" in feed
    assert "Kerma layers revealed" in news
    assert 'data-section="news"' in news
    assert "Open access paper on Aksum" in research
    assert "PAPER" in research
    assert 'data-section="research"' in research
    # Regions + country escape hatches
    assert (out / "calendar.html").is_file()
    assert "Browse by day" in (out / "calendar.html").read_text(encoding="utf-8")
    assert "isolation: isolate" in css.read_text(encoding="utf-8")
    assert "will-change: auto" in css.read_text(encoding="utf-8")
    assert "item-thumb-fallback" in css.read_text(encoding="utf-8")
    assert "display: none" in css.read_text(encoding="utf-8")
    assert (out / "regions.html").is_file()
    assert (out / "region-east.html").is_file()
    assert (out / "region-west.html").is_file()
    assert (out / "sudan.html").is_file()
    assert (out / "kenya.html").is_file()  # always generated, even if empty
    sudan = (out / "sudan.html").read_text(encoding="utf-8")
    assert "←" in sudan or "Regions" in sudan
    assert "index.html" in sudan
    assert "Kerma" in sudan
    east = (out / "region-east.html").read_text(encoding="utf-8")
    assert "Olduvai" in east or "Leakey" in east
    assert "All regions" in east or "regions.html" in east
    assert (out / "about.html").is_file()
    assert (out / "faq.html").is_file()
    assert (out / "contact.html").is_file()
    assert "How Archaeology News Africa works" in (out / "about.html").read_text(encoding="utf-8")
    archive = (out / "archive.html").read_text(encoding="utf-8")
    assert "From the Archive" in archive


def test_place_href_and_expand_snippet() -> None:
    assert place_href("Sudan") == "sudan.html"
    assert place_href("West Africa") == "region-west.html"
    assert place_href(None) == "regions.html"
    long = (
        "Excavators uncovered new occupational layers at a Kerma-period site in Sudan. "
        "The trench also produced pottery, bone tools and a sealed floor surface that "
        "extends the known occupation sequence by several centuries for the Nile corridor."
    )
    assert expand_snippet(long, "Kerma layers") is not None
    assert expand_snippet("Short blurb only.", "Title") is None


def test_pick_past_stories_keeps_older_items() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    old = _item(
        id="old1",
        title="Older Mali find",
        snippet="Timbuktu",
        published=datetime(2026, 4, 1, tzinfo=timezone.utc),
    )
    recent = _item(
        id="new1",
        title="Recent Kenya dig",
        snippet="Turkana",
        published=datetime(2026, 5, 28, tzinfo=timezone.utc),
    )
    past = pick_past_stories([old, recent], now=now, older_than_days=14)
    assert [item.id for item in past] == ["old1"]


def test_render_empty_site(tmp_path: Path) -> None:
    out = render_site([], tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "Archaeology News Africa" in index
    assert "Quiet dig day" in index
    # Quiet-day section pages still exist so nav links never 404.
    assert (out / "news.html").is_file()
    assert "Quiet dig day" in (out / "news.html").read_text(encoding="utf-8")
    assert (out / "news.xml").is_file()
    assert (out / "feed.xml").is_file()
    assert "<channel>" in (out / "feed.xml").read_text(encoding="utf-8")
    assert (out / "regions.html").is_file()
    assert (out / "region-north.html").is_file()
    assert (out / "egypt.html").is_file()
    assert (out / "about.html").is_file()
    assert SITE_TAGLINE in index


def test_homepage_story_slots_outnumber_watch() -> None:
    """Homepage news/article modules should out-scroll the Watch rail."""
    assert HOME_LATEST_COUNT >= 16
    assert HOME_PREVIEW_COUNT >= 12
    assert TRENDING_STRIP_COUNT >= 16
    assert JUST_IN_COUNT >= 16
    assert RESEARCH_RAIL_COUNT >= 10
    assert HOME_LATEST_COUNT > WATCH_RAIL_COUNT
    assert JUST_IN_COUNT > WATCH_RAIL_COUNT


def test_pick_research_rail_prefers_papers() -> None:
    papers = [
        _item(
            id=f"p{i}",
            title=f"West African excavation report {i}",
            section="research",
            kind="paper",
            source="OpenAlex African archaeology",
            published=datetime(2026, 8, i + 1, tzinfo=timezone.utc),
        )
        for i in range(5)
    ]
    videos = [
        _item(
            id=f"v{i}",
            title=f"Lecture video {i}",
            section="media",
            kind="video",
            source="Watch Channel",
            published=datetime(2026, 9, i + 1, tzinfo=timezone.utc),
        )
        for i in range(5)
    ]
    rail = pick_research_rail(papers + videos, limit=4)
    assert len(rail) == 4
    assert all(item.kind == "paper" for item in rail)


def test_render_includes_research_rail(tmp_path: Path) -> None:
    items = [
        _item(
            id="news1",
            title="Kenya dig reveals stone tools",
            section="news",
            kind="article",
            published=datetime(2026, 8, 10, tzinfo=timezone.utc),
        ),
        _item(
            id="paper1",
            title="Mapungubwe metallurgy study",
            section="research",
            kind="paper",
            source="Crossref Southern African archaeology",
            published=datetime(2026, 8, 9, tzinfo=timezone.utc),
        ),
        _item(
            id="vid1",
            title="Lecture on Blombos",
            section="media",
            kind="video",
            url="https://www.youtube.com/watch?v=abc123",
            thumbnail="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
            published=datetime(2026, 8, 8, tzinfo=timezone.utc),
        ),
    ]
    out = render_site(items, tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="research-rail"' in index
    assert "Mapungubwe metallurgy study" in index
    assert 'id="watch-rail"' in index or "Watch" in index
    # Latest Discoveries should surface the article, not only the video.
    assert "Kenya dig reveals stone tools" in index


def test_load_items_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "items.json"
    path.write_text("[]\n", encoding="utf-8")
    assert load_items(path) == []


def test_load_items_roundtrip_fields(tmp_path: Path) -> None:
    path = tmp_path / "items.json"
    path.write_text(
        """
        [
          {
            "id": "x1",
            "title": "Timbuktu manuscript find",
            "url": "https://example.org/timbuktu",
            "source": "Heritage Desk",
            "section": "news",
            "published": "2026-03-01T10:00:00+00:00",
            "snippet": "A short snippet.",
            "kind": "article",
            "thumbnail": null
          }
        ]
        """,
        encoding="utf-8",
    )
    items = load_items(path)
    assert len(items) == 1
    assert items[0].title == "Timbuktu manuscript find"
    assert items[0].section == "news"
