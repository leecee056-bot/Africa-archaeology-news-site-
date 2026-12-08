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
    africa = set(keywords["africa"])
    for term in (
        "Djenné",
        "Nok",
        "Igbo-Ukwu",
        "Mali Empire",
        "Songhai",
        "Kanem-Bornu",
        "Hausa city-states",
        "West African",
        "Abomey",
        "Gobero",
        "Tendaguru",
        "Kem Kem",
        "Bahariya",
        "Togo",
        "Mauritania",
        "Gabon",
        "Khami",
        "Gedi",
        "Thimlich Ohinga",
        "Twyfelfontein",
        "Loropéni",
        "Mbanza Kongo",
        "Melka Kunture",
        "Wassu",
        "Leptis Magna",
        "Queen Idia",
        "Benin Bronzes",
        "Chi Wara",
        "lukasa",
        "vigango",
    ):
        assert term in africa, f"Missing coverage keyword: {term}"
    archaeology = set(keywords["archaeology"])
    for term in (
        "medieval",
        "early modern",
        "islamic archaeology",
        "metallurgy",
        "iron smelting",
        "stone tools",
        "Acheulean",
        "Oldowan",
        "paleontology",
        "dinosaur",
        "Jurassic",
        "Mesozoic",
        "anthropology",
        "oral history",
        "community archaeology",
        "museum repatriation",
        "Dinaledi",
    ):
        assert term in archaeology, f"Missing period/topic keyword: {term}"
    assert "heritage" not in archaeology, "Bare heritage must not be an archaeology keyword"
    assert "living heritage" not in archaeology
    assert "cultural heritage" not in archaeology
    exclusions = set(keywords["exclusions"])
    for term in (
        "living heritage",
        "game studios",
        "jamhuri",
        "metasurface",
        "heritage targets",
        "fossil fuel",
        "fossil fuels",
        "Atlantis",
        "ancient aliens",
        "Netflix documentary",
    ):
        assert term in exclusions, f"Missing junk exclusion: {term}"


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
    videos = [entry for entry in media if entry.get("kind") == "video"]
    podcasts = [entry for entry in media if entry.get("kind") == "podcast"]
    assert len(videos) >= len(podcasts), "Media should emphasise video over podcasts"
    assert len(podcasts) <= 2, "Keep podcasts to a small curated set"
    google_news = [
        entry
        for entry in source_list
        if entry.get("type") == "rss" and "news.google.com" in str(entry.get("url") or "")
    ]
    assert len(google_news) >= 12, "Expect continent-wide Google News queries"
    names = " ".join(entry.get("name", "") for entry in google_news)
    for country in (
        "Nigeria",
        "Ghana",
        "Kenya",
        "Tanzania",
        "Uganda",
        "South Africa",
        "Zimbabwe",
        "Senegal",
        "Mali",
        "Niger",
        "Burkina Faso",
        "Ivory Coast",
        "Benin",
        "Togo",
        "Guinea",
        "Sierra Leone",
        "Liberia",
        "Mauritania",
        "West Africa",
        "Ethiopia",
        "Sudan",
        "DRC",
        "Morocco",
        "Tunisia",
        "Algeria",
        "Libya",
        "Cameroon",
        "Central Africa",
        "Egypt",
    ):
        assert country in names, f"Missing Google News query for {country}"
    assert any("West African sites" in entry.get("name", "") for entry in google_news)
    assert any("BBC" in entry.get("name", "") for entry in google_news)
    assert any(
        "human origins" in entry.get("name", "").lower()
        or "fossil" in entry.get("name", "").lower()
        for entry in google_news
    )
    for topic_name in (
        "medieval Africa archaeology",
        "metallurgy Africa",
        "stone tools Africa",
        "paleontology Africa",
        "anthropology Africa",
        "Mesozoic dinosaurs Africa",
        "Sahel empires archaeology",
        "Nok metallurgy Igbo-Ukwu",
        "Nature Africa digs",
        "EurekAlert Africa",
    ):
        assert any(
            topic_name in entry.get("name", "") for entry in google_news
        ), f"Missing Google News topic query: {topic_name}"
    soft_heritage = [
        entry.get("name")
        for entry in google_news
        if "heritage" in str(entry.get("url") or "").lower()
        and "heritagedaily" not in str(entry.get("url") or "").lower()
    ]
    assert not soft_heritage, f"Google News queries must not use soft heritage: {soft_heritage}"
    openalex = [entry for entry in source_list if entry.get("type") == "openalex"]
    crossref = [entry for entry in source_list if entry.get("type") == "crossref"]
    assert len(openalex) >= 9, "Expect OpenAlex dig sites + field + diaspora + artefacts"
    assert len(crossref) >= 8, "Expect Crossref dig sites + regions + artefacts"
    assert all(
        int(entry.get("per_page") or 0) >= 50 for entry in openalex
    ), "OpenAlex queries should request a larger page of candidates"
    assert all(
        int(entry.get("rows") or 0) >= 50 for entry in crossref
    ), "Crossref queries should request a larger page of candidates"
    for museum_boost in (
        "Google News Penn Museum Africa",
        "Google News Iziko Museums digs",
        "Google News Ashmolean Africa",
        "Google News museum repatriation Africa",
    ):
        assert any(
            entry.get("name") == museum_boost for entry in source_list
        ), f"Missing museum news boost: {museum_boost}"
    assert any("dig sites" in entry.get("name", "").lower() for entry in openalex)
    assert any("dig sites" in entry.get("name", "").lower() for entry in crossref)
    assert any("artefact" in entry.get("name", "").lower() for entry in openalex)
    assert any("artefact" in entry.get("name", "").lower() for entry in crossref)
    assert any(
        entry.get("name") == "The Conversation Africa archaeology" for entry in source_list
    )
    assert any(entry.get("name") == "AfricaMuseum news" for entry in source_list)
    assert any("Sub-Saharan field" in entry.get("name", "") for entry in openalex)
    assert any("diaspora" in entry.get("name", "").lower() for entry in openalex)
    assert any("Sub-Saharan excavation" in entry.get("name", "") for entry in crossref)
    assert any(
        "Sub-Saharan field digs" in entry.get("name", "") for entry in google_news
    )
    assert any(
        "African diaspora archaeology" in entry.get("name", "") for entry in google_news
    )
    assert any(entry.get("weight", 0) >= 10 for entry in source_list), "Primary outlets need weights"
    ancient = next(entry for entry in source_list if entry.get("name") == "Ancient Origins")
    assert "Atlantis" in (ancient.get("exclusions") or [])
    archive = next(
        entry for entry in source_list if "Internet Archive" in str(entry.get("name") or "")
    )
    assert archive.get("filter") == "africa_and_archaeology"
    for premium in (
        "SAPIENS",
        "ScienceDaily Paleontology",
        "Phys.org Paleontology",
        "Iziko Museums",
        "National Museums of Kenya",
        "The History of Africa",
        "World of Antiquity",
        "UCL Institute of Archaeology",
        "Antiquity Journal",
    ):
        assert any(
            entry.get("name") == premium for entry in source_list
        ), f"Missing premium source: {premium}"
    openalex_blob = " ".join(
        f"{entry.get('name', '')} {entry.get('query', '')}" for entry in openalex
    ).lower()
    for needle in ("paleontology", "dinosaur", "metallurgy", "medieval", "anthropology"):
        assert needle in openalex_blob, f"OpenAlex queries should cover {needle}"
    assert any(
        entry.get("name") == "BBC Science" for entry in source_list
    ), "BBC Science feed expected"
    assert any(
        "British Museum blog" in str(entry.get("name") or "") for entry in source_list
    )

    # Broad / query feeds must require Africa + archaeology (defense in depth).
    strict_names = {
        "BBC Africa",
        "BBC Science",
        "British Museum blog",
        "Penn Museum blog",
        "GDELT African archaeology",
    }
    for entry in source_list:
        name = str(entry.get("name") or "")
        if name in strict_names or "Google News" in name:
            assert entry.get("filter") == "africa_and_archaeology", name

    media = [entry for entry in source_list if entry.get("section") == "media"]
    africa_dedicated_media = {
        "Leakey Foundation",
        "AfricaMuseum",
        "Bones and Stones",
        "ONLAAH Podcast",
    }
    assert not any(
        entry.get("name") == "ISAC lectures" for entry in media
    ), "Near East-heavy ISAC channel should be dropped"
    assert any(
        entry.get("name") == "Egypt Exploration Society" for entry in media
    ), "Prefer Egypt/Africa-focused lecture channel"
    home_team = next(
        (entry for entry in media if entry.get("name") == "Home Team History"), None
    )
    assert home_team is not None, "Home Team History YouTube feed required"
    assert "UC12lU5ymIvSpgl8KntDQUQA" in str(home_team.get("url") or "")
    assert home_team.get("filter") == "africa_and_archaeology"
    assert any(
        entry.get("name") == "Bones and Stones" for entry in media
    ), "Prefer African academic lecture channel"
    assert any(
        entry.get("name") == "The History of Africa" for entry in media
    ), "African history lecture channel expected"
    assert not any(
        entry.get("name") == "ISAC lectures" for entry in media
    ), "Near East-heavy ISAC channel should stay dropped"
    for entry in media:
        name = str(entry.get("name") or "")
        mode = entry.get("filter")
        if name in africa_dedicated_media:
            assert mode in {"archaeology_only", "none"}, name
        else:
            assert mode == "africa_and_archaeology", name

    scholar_list = scholars.get("scholars") or []
    assert isinstance(scholar_list, list)
    assert len(scholar_list) >= 16, "Expect expanded Sub-Saharan + diaspora scholar feeds"
    scholar_names = " ".join(entry.get("name", "") for entry in scholar_list)
    for name in (
        "Peter R. Coutros",
        "Deg Zed",
        "Robert Patalano",
        "African Paleosciences Student Society",
        "Society of Africanist Archaeologists",
    ):
        assert name in scholar_names, f"Missing scholar feed: {name}"
    for entry in scholar_list:
        assert entry.get("name")
        assert entry.get("filter") in {
            "none",
            "archaeology_only",
            "africa_and_archaeology",
        }
        assert entry.get("bluesky") or entry.get("mastodon") or entry.get("blog_rss")
    on_this_day = curated.get("on_this_day") or []
    sites = curated.get("site_of_the_week") or []
    assert isinstance(on_this_day, list) and len(on_this_day) >= 12
    assert isinstance(sites, list) and len(sites) >= 20
    site_names = " ".join(entry.get("name", "") for entry in sites)
    for place in ("Great Zimbabwe", "Gedi", "Meroë", "Khami Ruins", "Jebel Irhoud"):
        assert place in site_names, f"Missing curated site rotation entry: {place}"
    for entry in on_this_day:
        assert entry.get("month") and entry.get("day")
        assert entry.get("text") and entry.get("url")
    for entry in sites:
        assert entry.get("name") and entry.get("country")
        assert entry.get("description") and entry.get("url")

    heritage = load_config("heritage_sites")
    heritage_sites = heritage.get("sites") or []
    assert len(heritage_sites) >= 30
    assert heritage.get("extra_queries"), "Expect museum/journal extra auto queries"


def test_load_all_configs():
    configs = load_all_configs()
    assert set(configs) == {
        "sources",
        "keywords",
        "scholars",
        "curated",
        "heritage_sites",
        "artefacts",
        "playlists",
    }
    artefacts = configs["artefacts"]
    assert len(artefacts.get("catalog") or []) == 100
    assert len(artefacts.get("clusters") or []) >= 20
    assert artefacts.get("extra_queries"), "Expect artefact museum/repatriation extras"
    playlists = configs["playlists"].get("playlists") or []
    assert len(playlists) == 10
    assert all(entry.get("id") for entry in playlists)
