"""Jinja2 HTML rendering for Archaeology News Africa (UI pack + source balance)."""

from __future__ import annotations

import logging
import random
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.curated import OnThisDay, SiteOfTheWeek
from src.feed import DEFAULT_SITE_LINK, write_feed
from src.fetchers.common import contact_email
from src.models import Item

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"
STATIC_DIR = REPO_ROOT / "static"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "output"

SECTION_META: dict[str, dict[str, str]] = {
    "news": {
        "label": "Latest News",
        "nav": "Discoveries",
        "slug": "news",
        "blurb": "Headlines from African archaeology and heritage reporting.",
    },
    "research": {
        "label": "New Research",
        "nav": "Research",
        "slug": "research",
        "blurb": "Papers, preprints and journal alerts on African archaeology.",
    },
    "field": {
        "label": "From the Field",
        "nav": "Field",
        "slug": "field",
        "blurb": "Posts and notes from scholars working across the continent.",
    },
    "media": {
        "label": "Watch & Listen",
        "nav": "Watch",
        "slug": "media",
        "blurb": "Lectures, excavation films and archaeology podcasts.",
    },
    "archive": {
        "label": "From the Archive",
        "nav": "Archive",
        "slug": "archive",
        "blurb": "Expedition reports, out-of-copyright books, and a chronological vault of older hub stories.",
    },
}

SITE_TAGLINE = "Delivering archaeology news daily from across the continent."

REGION_PAGE_META: dict[str, dict[str, str]] = {
    "north": {
        "id": "north",
        "label": "North Africa",
        "slug": "region-north",
        "deck": "Egypt, Sudan, Libya, Tunisia, Algeria, Morocco — Maghreb and Nile Valley digs.",
    },
    "east": {
        "id": "east",
        "label": "East Africa",
        "slug": "region-east",
        "deck": "Ethiopia, Kenya, Tanzania, Uganda, South Sudan — rift valleys, origins, and field notes.",
    },
    "west": {
        "id": "west",
        "label": "West Africa",
        "slug": "region-west",
        "deck": "Mali, Nigeria, Ghana, Senegal and neighbours — cities of earth, iron, and manuscript cultures.",
    },
    "central": {
        "id": "central",
        "label": "Central Africa",
        "slug": "region-central",
        "deck": "Cameroon, Gabon, Congo basin — forest archaeology and deep-time finds.",
    },
    "southern": {
        "id": "southern",
        "label": "Southern Africa",
        "slug": "region-southern",
        "deck": "South Africa, Zimbabwe, Namibia, Botswana, Madagascar — rock shelters to Mapungubwe.",
    },
}

HOME_PREVIEW_COUNT = 15
HOME_LATEST_COUNT = 18
LATEST_GRID_COUNT = 18
TRENDING_STRIP_COUNT = 20
# Soft cap so Egypt remains present but not the default home face.
EGYPT_HOME_SHARE = 0.34
# Soft cap so any single country (not only Egypt) owns at most ~⅓ of home modules.
COUNTRY_HOME_SHARE = 0.34
# Soft cap so one period/topic (e.g. all medieval, all dinosaurs) does not own home.
TOPIC_HOME_SHARE = 0.40
SECTION_ORDER = ("news", "research", "field", "media", "archive")
MACRO_REGIONS = ("west", "east", "southern", "north", "central")

SOURCE_ALIASES: dict[str, str] = {
    "Google News Egypt archaeology": "Google News · Egypt",
    "Google News Ethiopia archaeology": "Google News · Ethiopia",
    "Google News African archaeology": "Google News · Africa",
    "Google News medieval Africa archaeology": "Google News · Medieval",
    "Google News metallurgy Africa": "Google News · Metallurgy",
    "Google News stone tools Africa": "Google News · Stone tools",
    "Google News paleontology Africa": "Google News · Paleontology",
    "Google News anthropology Africa": "Google News · Anthropology",
    "Google News Archaeology Magazine Africa": "Google News · Archaeology Magazine",
    "Google News HeritageDaily Africa": "Google News · HeritageDaily",
    "Google News Live Science Africa digs": "Google News · Live Science",
    "GDELT African archaeology": "GDELT",
    "OpenAlex African archaeology": "OpenAlex",
    "OpenAlex African paleontology": "OpenAlex · Paleontology",
    "OpenAlex African anthropology": "OpenAlex · Anthropology",
    "Crossref African paleontology": "Crossref · Paleontology",
    "Internet Archive African archaeology": "Internet Archive",
    "Phys.org Archaeology": "Phys.org",
    "ScienceDaily Archaeology": "ScienceDaily",
    "Ancient Egypt Research Associates": "AERA",
}

# Period / field tags for soft homepage diversity (order = priority when overlapping).
TOPIC_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    (
        "paleontology",
        (
            "dinosaur",
            "jurassic",
            "cretaceous",
            "mesozoic",
            "triassic",
            "paleontology",
            "palaeontology",
            "sauropod",
            "theropod",
            "tendaguru",
            "kem kem",
            "bahariya",
        ),
    ),
    (
        "human-origins",
        (
            "hominin",
            "palaeoanthropology",
            "paleoanthropology",
            "human origins",
            "australopithecus",
            "homo naledi",
            "homo erectus",
            "homo habilis",
            "olduvai",
            "laetoli",
            "sterkfontein",
            "rising star",
            "jebel irhoud",
        ),
    ),
    (
        "metallurgy",
        (
            "metallurgy",
            "iron smelting",
            "copper smelting",
            "bloomery",
            "slag",
            "ironworking",
            "iron working",
            "bronze casting",
            "lost-wax",
            "lost wax",
            "brass casting",
        ),
    ),
    (
        "stone-tools",
        (
            "stone tool",
            "stone tools",
            "lithic",
            "acheulean",
            "acheulian",
            "handaxe",
            "hand axe",
            "microlith",
            "levallois",
            "middle stone age",
            "later stone age",
            "early stone age",
        ),
    ),
    (
        "medieval",
        (
            "medieval",
            "mediaeval",
            "middle ages",
            "islamic archaeology",
            "swahili",
            "mali empire",
            "songhai",
            "songhay",
            "ghana empire",
            "aksum",
            "axum",
            "great zimbabwe",
            "kilwa",
            "timbuktu",
            "early modern",
        ),
    ),
    (
        "anthropology",
        (
            "palaeoanthropology",
            "paleoanthropology",
            "community archaeology",
            "public archaeology",
            "descendant community",
            "oral history",
            "oral tradition",
            "artefact repatriation",
            "artifact repatriation",
            "museum repatriation",
        ),
    ),
    (
        "rock-art",
        ("rock art", "petroglyph", "pictograph", "tassili"),
    ),
]

PLACE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("South Africa", ("south africa", "cape town", "blombos", "mapungubwe", "sterkfontein")),
    ("South Sudan", ("south sudan",)),
    ("Egypt", ("egypt", "egyptian", "giza", "luxor", "thebes", "saqqara", "amarna", "nile valley")),
    ("Sudan", ("sudan", "nubia", "nubian", "kerma", "meroe", "kush", "meroitic")),
    ("Ethiopia", ("ethiopia", "ethiopian", "aksum", "axum", "lalibela", "afar", "herto")),
    ("Kenya", ("kenya", "kenyan", "turkana", "rift valley")),
    ("Tanzania", ("tanzania", "olduvai", "ngorongoro")),
    ("Zimbabwe", ("zimbabwe", "great zimbabwe")),
    ("Mali", ("mali", "timbuktu", "djenne", "djenné")),
    ("Nigeria", ("nigeria", "nolie", "nok culture", "ife", "benin city", "igbo-ukwu")),
    ("Ghana", ("ghana", "ashanti", "asante")),
    ("Morocco", ("morocco", "moroccan", "jebel irhoud", "kem kem")),
    ("Algeria", ("algeria", "algerian", "tassili")),
    ("Tunisia", ("tunisia", "carthage", "carthaginian")),
    ("Libya", ("libya", "libyan", "cyrene")),
    ("Senegal", ("senegal", "senegambian")),
    ("Togo", ("togo", "togolese")),
    ("Guinea", ("guinea", "conakry")),
    ("Sierra Leone", ("sierra leone",)),
    ("Liberia", ("liberia", "liberian")),
    ("Mauritania", ("mauritania", "awdaghost")),
    ("Namibia", ("namibia", "namibian")),
    ("Botswana", ("botswana", "kgalagadi")),
    ("Uganda", ("uganda", "ugandan")),
    ("Rwanda", ("rwanda",)),
    ("Madagascar", ("madagascar",)),
    ("Congo", ("congo", "kinshasa", "brazzaville")),
    ("Cameroon", ("cameroon",)),
    ("Gabon", ("gabon", "gabonese")),
    ("Mozambique", ("mozambique",)),
    ("Angola", ("angola",)),
    ("Chad", (" chad", "lake chad")),
    ("Niger", (" niger ", "air mountains", "gadoufaoua")),
    ("Sahara", ("sahara", "sahel")),
    ("Maghreb", ("maghreb", "north africa")),
    ("West Africa", ("west africa", "west african")),
    ("East Africa", ("east africa", "east african", "horn of africa")),
    ("Southern Africa", ("southern africa", "southern african")),
    ("Central Africa", ("central africa", "central african", "congo basin")),
]

REGION_NAV = tuple(
    {
        "id": meta["id"],
        "label": meta["label"].replace(" Africa", ""),
        "slug": f"{meta['slug']}.html",
    }
    for meta in (
        REGION_PAGE_META[rid]
        for rid in ("north", "east", "west", "central", "southern")
    )
)

EGYPT_SHARE_THRESHOLD = 0.45
COVERAGE_ALSO_LIMIT = 6
SNIPPET_GRID = 140
SNIPPET_SECTION = 200
SNIPPET_EXPAND = 900
QUIET_NEWS_THRESHOLD = 4
PAST_STORIES_DAYS = 14
SECONDARY_PACK_COUNT = 6
WATCH_RAIL_COUNT = 10
FIELD_RAIL_COUNT = 12
RESEARCH_RAIL_COUNT = 14
JUST_IN_COUNT = 20
ARCHIVE_PACK_COUNT = 6
HEADLINES_BAND_COUNT = 16

# Country slug → display name for static country pages / region chips.
COUNTRY_PAGES: dict[str, str] = {
    "egypt": "Egypt",
    "sudan": "Sudan",
    "ethiopia": "Ethiopia",
    "kenya": "Kenya",
    "tanzania": "Tanzania",
    "zimbabwe": "Zimbabwe",
    "mali": "Mali",
    "nigeria": "Nigeria",
    "ghana": "Ghana",
    "morocco": "Morocco",
    "algeria": "Algeria",
    "tunisia": "Tunisia",
    "libya": "Libya",
    "senegal": "Senegal",
    "togo": "Togo",
    "guinea": "Guinea",
    "sierra-leone": "Sierra Leone",
    "liberia": "Liberia",
    "mauritania": "Mauritania",
    "namibia": "Namibia",
    "botswana": "Botswana",
    "uganda": "Uganda",
    "south-africa": "South Africa",
    "south-sudan": "South Sudan",
    "cameroon": "Cameroon",
    "gabon": "Gabon",
    "congo": "Congo",
    "madagascar": "Madagascar",
    "niger": "Niger",
}

REGION_GROUPS: dict[str, tuple[str, ...]] = {
    "north": ("egypt", "libya", "tunisia", "algeria", "morocco", "sudan"),
    "east": ("ethiopia", "kenya", "tanzania", "uganda", "south-sudan"),
    "west": (
        "mali",
        "nigeria",
        "ghana",
        "senegal",
        "togo",
        "guinea",
        "sierra-leone",
        "liberia",
        "mauritania",
        "niger",
    ),
    "central": ("cameroon", "gabon", "congo"),
    "southern": ("south-africa", "zimbabwe", "namibia", "botswana", "madagascar"),
}

MATCH_KEYWORDS = (
    "archaeology",
    "excavation",
    "fossil",
    "tomb",
    "pottery",
    "rock art",
    "hominin",
    "pyramid",
    "nubia",
    "aksum",
    "kerma",
    "dinosaur",
    "metallurgy",
    "artifact",
    "artefact",
    "stone tool",
    "palaeoanthropology",
)

_THUMB_BLOCK_HOSTS = (
    "lh3.googleusercontent.com",
    "encrypted-tbn0.gstatic.com",
    "encrypted-tbn1.gstatic.com",
    "encrypted-tbn2.gstatic.com",
    "encrypted-tbn3.gstatic.com",
)
_THUMB_BLOCK_MARKERS = (
    "=w256",
    "=s64",
    "=s96",
    "=s128",
    "=s256",
    "=w100",
    "=w120",
    "=w180",
    "favicon",
    "scidaily-logo",
    "logo-rss",
    "?.jpg",
    "/logo",
    "gn_logo",
    "google_news",
)
# Tiny / placeholder YouTube art — reject these; prefer hq720/maxres instead.
_THUMB_LOWRES_MARKERS = (
    "/default.jpg",
    "/mqdefault.jpg",
    "/sddefault.jpg",
    "/1.jpg",
    "/2.jpg",
    "/3.jpg",
)
# Soft size tokens that usually mean sub-720p / logo-sized art.
_THUMB_TINY_SIZE_MARKERS = (
    "=w120",
    "=w160",
    "=w200",
    "=w256",
    "=w300",
    "=s120",
    "=s200",
    "=s256",
    "=s300",
    "100x100",
    "120x120",
    "150x150",
    "200x200",
    "240x180",
    "320x180",
    "mqdefault",
    "sddefault",
)
_YT_THUMB_RE = re.compile(
    r"(https?://i\d*\.ytimg\.com/vi(?:_webp)?/[^/]+/)(default|mqdefault|sddefault|hqdefault|hq720|maxresdefault)(\.(?:jpg|webp))",
    re.IGNORECASE,
)

_EGYPT_TERMS = (
    "egypt",
    "egyptian",
    "egyptology",
    "cairo",
    "luxor",
    "giza",
    "thebes",
    "saqqara",
    "abusir",
    "amarna",
    "valley of the kings",
    "pharaoh",
    "tutankhamun",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _jinja_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["format_date"] = format_date
    env.filters["kind_label"] = kind_label
    env.filters["usable_thumbnail"] = usable_thumbnail
    env.filters["youtube_thumbnail_fallback"] = youtube_thumbnail_fallback
    env.filters["thumbnail_quality"] = thumbnail_quality
    env.filters["display_source"] = display_source
    env.filters["display_title"] = display_title
    env.filters["card_snippet"] = card_snippet
    env.filters["place_tag"] = place_tag
    env.filters["place_href"] = place_href
    env.filters["topic_tag"] = topic_tag
    env.filters["snippet_lang"] = snippet_lang
    env.filters["kind_class"] = kind_class
    env.filters["match_reasons"] = match_reasons
    env.filters["scholar_handle"] = scholar_handle
    env.filters["scholar_initial"] = lambda source: (scholar_handle(source).lstrip("@")[:1] or "?").upper()
    env.filters["expand_snippet"] = expand_snippet
    return env


def _ensure_published_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def format_date(value: datetime | None) -> str:
    """Format a datetime for display (e.g. 07 DEC 2026)."""
    if value is None:
        return ""
    return _ensure_published_utc(value).strftime("%d %b %Y").upper()


def kind_label(kind: str | None) -> str:
    """Human-readable uppercase kind label."""
    if not kind:
        return "ITEM"
    return str(kind).replace("_", " ").strip().upper() or "ITEM"


def kind_class(kind: str | None) -> str:
    """CSS modifier for color-coded kind pills."""
    key = (kind or "item").strip().lower().replace(" ", "-")
    allowed = {"article", "paper", "video", "podcast", "post", "book"}
    return key if key in allowed else "item"


def display_source(name: str | None) -> str:
    """Short display alias for long source names."""
    raw = (name or "").strip()
    if not raw:
        return ""
    if raw in SOURCE_ALIASES:
        return SOURCE_ALIASES[raw]
    if raw.startswith("Google News "):
        rest = raw[len("Google News ") :].replace(" archaeology", "").strip()
        if rest:
            return f"Google News · {rest.title()}"
    handle = re.search(r"\(@([^)]+)\)", raw)
    if handle:
        return f"@{handle.group(1)}"
    if len(raw) > 42:
        return raw[:39].rstrip() + "…"
    return raw


def display_title(title: str | None) -> str:
    """Sentence-case ALL-CAPS titles; leave mixed case alone."""
    text = (title or "").strip()
    if not text:
        return ""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) >= 0.82:
        lowered = text.lower()
        return lowered[:1].upper() + lowered[1:]
    return text


def truncate_text(text: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", (text or "").strip())
    if len(value) <= limit:
        return value
    cut = value[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:")
    return (cut or value[: limit - 1]).rstrip() + "…"


def card_snippet(
    snippet: str | None, title: str | None = None, limit: int = SNIPPET_GRID
) -> str | None:
    """Return a truncated snippet, or None when it duplicates the title."""
    text = re.sub(r"\s+", " ", (snippet or "").strip())
    if not text:
        return None
    title_norm = re.sub(r"\s+", " ", (title or "").strip()).casefold()
    snip_norm = text.casefold()
    if title_norm and (
        snip_norm == title_norm
        or snip_norm.startswith(title_norm)
        or title_norm.startswith(snip_norm)
    ):
        return None
    return truncate_text(text, limit)


def expand_snippet(
    snippet: str | None, title: str | None = None, limit: int = SNIPPET_EXPAND
) -> str | None:
    """Longer on-site excerpt for the expand panel (still source-supplied)."""
    full = card_snippet(snippet, title, limit=limit)
    short = card_snippet(snippet, title, limit=SNIPPET_SECTION)
    if not full:
        return None
    if short and full == short:
        return None
    if short and full.startswith(short.rstrip("…")) and len(full) <= len(short) + 12:
        return None
    return full


def place_tag(title: str | None = None, snippet: str | None = None) -> str | None:
    """Return a country/region tag when title/snippet matches a known place.

    Title matches win over snippet matches so a Kenya headline is not relabelled
    Sudan just because the blurb mentions Kerma comparatively.
    """

    def _match(text: str | None) -> str | None:
        hay = f" {text or ''} ".casefold()
        for label, needles in PLACE_PATTERNS:
            for needle in needles:
                if needle in hay:
                    return label
        return None

    return _match(title) or _match(snippet)


def snippet_lang(text: str | None) -> str | None:
    """Heuristic lang for snippets when French/Arabic/Portuguese cues appear."""
    value = text or ""
    if re.search(r"[\u0600-\u06FF]", value):
        return "ar"
    lower = value.casefold()
    fr_hits = sum(
        1
        for w in (" le ", " la ", " les ", " des ", " une ", " archéologie", " fouille")
        if w in f" {lower} "
    )
    pt_hits = sum(
        1
        for w in (" de ", " do ", " da ", " uma ", " arqueologia", " escavação")
        if w in f" {lower} "
    )
    if fr_hits >= 2:
        return "fr"
    if pt_hits >= 2:
        return "pt"
    return None


def group_by_section(items: list[Item]) -> dict[str, list[Item]]:
    """Group items by section, newest first within each section."""
    grouped: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        key = (item.section or "news").lower()
        grouped[key].append(item)
    for key, rows in grouped.items():
        rows.sort(
            key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        grouped[key] = rows
    return dict(grouped)


def upgrade_youtube_thumbnail(url: str) -> str:
    """Rewrite YouTube thumbs toward maxres; keep non-YouTube URLs unchanged."""
    match = _YT_THUMB_RE.search(url)
    if not match:
        return url
    return f"{match.group(1)}maxresdefault{match.group(3)}"


def youtube_thumbnail_fallback(url: str | None) -> str | None:
    """hqdefault fallback when maxres is missing for a video."""
    if not url:
        return None
    match = _YT_THUMB_RE.search(str(url))
    if not match:
        return None
    return f"{match.group(1)}hqdefault{match.group(3)}"


def thumbnail_quality(url: str | None) -> int:
    """Higher is better for hero/carousel ranking (0 = unusable).

    ≥720p-class YouTube frames score highest; tiny/pixelated tokens score 0 via
    usable_thumbnail rejection.
    """
    value = usable_thumbnail(url)
    if not value:
        return 0
    lower = value.lower()
    if "maxresdefault" in lower or "hq720" in lower:
        return 100
    if "hqdefault" in lower:
        # hqdefault is ~480p; usable as fallback but below 720p preference.
        return 72
    if any(marker in lower for marker in _THUMB_LOWRES_MARKERS):
        return 0
    if any(token in lower for token in ("=w400", "=w440", "=s400", "400x", "440x")):
        return 35
    if any(token in lower for token in ("=w720", "=w800", "=w1200", "=s800", "720x", "1200x", "1280x", "1920x")):
        return 92
    # Generic usable image (Guardian trail, GDELT socialimage, etc.).
    return 65


def usable_thumbnail(url: str | None) -> str | None:
    """Return a hotlink thumbnail URL only when it looks displayable.

    YouTube URLs are upgraded to maxresdefault so the hero prefers high-resolution
    art; the template can fall back to hqdefault if maxres 404s. Tiny/mqdefault
    and logo-sized tokens are rejected so empty boxes are preferred over junk.
    """
    if not url:
        return None
    value = str(url).strip()
    if not value:
        return None
    lower = value.lower()
    if not (lower.startswith("http://") or lower.startswith("https://")):
        return None
    if any(host in lower for host in _THUMB_BLOCK_HOSTS):
        return None
    if any(marker in lower for marker in _THUMB_BLOCK_MARKERS):
        return None
    if lower.endswith(".ico"):
        return None
    # Prefer high-res YouTube frames for hero / cards.
    if _YT_THUMB_RE.search(value):
        value = upgrade_youtube_thumbnail(value)
        lower = value.lower()
    # Skip remaining tiny YouTube placeholders if upgrade somehow failed.
    if any(marker in lower for marker in _THUMB_LOWRES_MARKERS):
        return None
    # Reject fishy sub-720p / logo-sized raster tokens (non-YouTube).
    if any(marker in lower for marker in _THUMB_TINY_SIZE_MARKERS):
        return None
    return value


def is_egypt_heavy(item: Item) -> bool:
    """Heuristic: title/source/snippet lean Egypt-only."""
    text = f"{item.title} {item.source} {item.snippet}".casefold()
    return any(term in text for term in _EGYPT_TERMS)


def topic_tag(title: str | None = None, snippet: str | None = None, source: str | None = None) -> str:
    """Return a coarse period/field tag for soft homepage diversity."""
    text = f"{title or ''} {snippet or ''} {source or ''}".casefold()
    for label, terms in TOPIC_PATTERNS:
        if any(term in text for term in terms):
            return label
    return "general"


def topic_tag_for_item(item: Item) -> str:
    return topic_tag(item.title, item.snippet, item.source)


def region_tag(title: str | None = None, snippet: str | None = None) -> str | None:
    """Return a coarse macro-region id (west/east/southern/north/central)."""
    place = place_tag(title, snippet)
    slug = country_slug_for_place(place)
    if slug:
        for region_id, countries in REGION_GROUPS.items():
            if slug in countries:
                return region_id
    text = f"{title or ''} {snippet or ''}".casefold()
    if any(term in text for term in ("west africa", "sahel", "songhai", "nok", "timbuktu")):
        return "west"
    if any(term in text for term in ("east africa", "horn of africa", "rift valley", "olduvai")):
        return "east"
    if any(term in text for term in ("southern africa", "cape town", "mapungubwe")):
        return "southern"
    if any(term in text for term in ("central africa", "congo basin")):
        return "central"
    if any(term in text for term in ("north africa", "maghreb", "sahara")):
        return "north"
    return None


def region_tag_for_item(item: Item) -> str | None:
    return region_tag(item.title, item.snippet)


def _egypt_cap(limit: int) -> int:
    return max(1, int(limit * EGYPT_HOME_SHARE))


def _country_cap(limit: int) -> int:
    return max(1, int(limit * COUNTRY_HOME_SHARE))


def _topic_cap(limit: int) -> int:
    return max(1, int(limit * TOPIC_HOME_SHARE))


def pick_featured(items: list[Item]) -> Item | None:
    """Prefer recent HQ thumbs; favour non-Egypt lecture/video when possible."""
    if not items:
        return None
    sorted_items = sorted(
        items,
        key=lambda item: (
            -thumbnail_quality(item.thumbnail),
            -(item.published or datetime.min.replace(tzinfo=timezone.utc)).timestamp(),
        ),
    )
    hq = [item for item in sorted_items if thumbnail_quality(item.thumbnail) >= 72]
    usable = [item for item in sorted_items if usable_thumbnail(item.thumbnail)]
    pools = [hq, usable, sorted_items]

    def _is_video(item: Item) -> bool:
        return (item.kind or "").lower() == "video" or (
            (item.section or "").lower() == "media"
            and (item.kind or "").lower() != "podcast"
        )

    for pool in pools:
        non_egypt_video = [
            item for item in pool if not is_egypt_heavy(item) and _is_video(item)
        ]
        if non_egypt_video:
            return non_egypt_video[0]
        non_egypt = [
            item
            for item in pool
            if not is_egypt_heavy(item) and (item.kind or "").lower() != "podcast"
        ]
        if non_egypt:
            return non_egypt[0]
        non_egypt_any = [item for item in pool if not is_egypt_heavy(item)]
        if non_egypt_any:
            return non_egypt_any[0]
        videos = [item for item in pool if _is_video(item)]
        if videos:
            return videos[0]
        if pool:
            return pool[0]
    return sorted_items[0]


def pick_trending_strip(
    items: list[Item],
    *,
    exclude_ids: set[str] | None = None,
    limit: int = TRENDING_STRIP_COUNT,
) -> list[Item]:
    """Build a diverse Latest/Trending strip across sections (round-robin)."""
    if not items or limit <= 0:
        return []
    excluded = exclude_ids or set()
    by_section: dict[str, list[Item]] = defaultdict(list)
    for item in sorted(
        items,
        key=lambda row: row.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    ):
        if item.id in excluded:
            continue
        section = (item.section or "news").lower()
        by_section[section].append(item)

    order = [key for key in SECTION_ORDER if by_section.get(key)]
    for key in by_section:
        if key not in order:
            order.append(key)

    picked: list[Item] = []
    seen: set[str] = set()
    egypt_count = 0
    egypt_limit = _egypt_cap(limit)
    # Within each section: non-Egypt before Egypt, and usable thumbs first
    # so the strip looks fuller without restoring blocked/logo images.
    def _section_queue(rows: list[Item]) -> list[Item]:
        non_egypt = [item for item in rows if not is_egypt_heavy(item)]
        egypt = [item for item in rows if is_egypt_heavy(item)]

        def _thumb_first(pool: list[Item]) -> list[Item]:
            with_thumb = [item for item in pool if usable_thumbnail(item.thumbnail)]
            without = [item for item in pool if not usable_thumbnail(item.thumbnail)]
            return with_thumb + without

        return _thumb_first(non_egypt) + _thumb_first(egypt)

    queues = {key: _section_queue(rows) for key, rows in by_section.items()}
    while len(picked) < limit and any(queues.values()):
        progressed = False
        for key in order:
            rows = queues.get(key) or []
            deferred: list[Item] = []
            chosen: Item | None = None
            while rows:
                candidate = rows.pop(0)
                if candidate.id in seen:
                    continue
                if is_egypt_heavy(candidate) and egypt_count >= egypt_limit:
                    deferred.append(candidate)
                    continue
                chosen = candidate
                break
            if deferred:
                rows.extend(deferred)
            if chosen is None:
                continue
            seen.add(chosen.id)
            picked.append(chosen)
            if is_egypt_heavy(chosen):
                egypt_count += 1
            progressed = True
            if len(picked) >= limit:
                break
        if not progressed:
            break
    return picked


def pick_latest_grid(
    items: list[Item],
    *,
    exclude_ids: set[str] | None = None,
    limit: int = LATEST_GRID_COUNT,
) -> list[Item]:
    """Newest home-grid items with soft Egypt/country/topic/region balance."""
    if not items or limit <= 0:
        return []
    excluded = exclude_ids or set()
    sorted_items = [
        item
        for item in sorted(
            items,
            key=lambda row: row.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        if item.id not in excluded
    ]
    def _soft_thumb_rank(item: Item) -> tuple[int, float]:
        # Soft-boost HQ images in Latest without hard-excluding text-only stories.
        quality = thumbnail_quality(item.thumbnail)
        published = item.published or datetime.min.replace(tzinfo=timezone.utc)
        # Higher quality first, then newer.
        return (0 if quality >= 72 else 1 if quality > 0 else 2, -published.timestamp())

    non_egypt = sorted(
        [item for item in sorted_items if not is_egypt_heavy(item)],
        key=_soft_thumb_rank,
    )
    egypt = sorted(
        [item for item in sorted_items if is_egypt_heavy(item)],
        key=_soft_thumb_rank,
    )
    egypt_limit = _egypt_cap(limit)
    topic_limit = _topic_cap(limit)
    country_limit = _country_cap(limit)

    picked: list[Item] = []
    seen: set[str] = set()
    topic_counts: dict[str, int] = defaultdict(int)
    country_counts: dict[str, int] = defaultdict(int)
    region_counts: dict[str, int] = defaultdict(int)

    def _country_key(item: Item) -> str:
        place = place_tag(item.title, item.snippet)
        if place:
            return place.casefold()
        if is_egypt_heavy(item):
            return "egypt"
        return ""

    def _regions_present(pool: list[Item]) -> set[str]:
        found: set[str] = set()
        for item in pool:
            if item.id in seen:
                continue
            region = region_tag_for_item(item)
            if region:
                found.add(region)
        return found

    def _take(
        rows: list[Item],
        max_take: int | None = None,
        *,
        enforce_topic: bool,
        enforce_country: bool = True,
        prefer_new_region: bool = False,
    ) -> None:
        taken = 0
        deferred: list[Item] = []
        for item in rows:
            if len(picked) >= limit:
                break
            if max_take is not None and taken >= max_take:
                break
            if item.id in seen:
                continue
            topic = topic_tag_for_item(item)
            if enforce_topic and topic != "general" and topic_counts[topic] >= topic_limit:
                deferred.append(item)
                continue
            country = _country_key(item)
            if (
                enforce_country
                and country
                and country_counts[country] >= country_limit
                and len(picked) < limit - 1
            ):
                deferred.append(item)
                continue
            region = region_tag_for_item(item)
            if (
                prefer_new_region
                and region
                and region_counts[region] > 0
                and len(picked) < limit - 1
                and (_regions_present(rows) - set(region_counts))
            ):
                deferred.append(item)
                continue
            # Soft-boost: when HQ pictured alternatives remain, defer bare/low-res.
            quality = thumbnail_quality(item.thumbnail)
            if quality < 50 and len(picked) < limit - 1:
                better_exists = any(
                    thumbnail_quality(row.thumbnail) >= 65 and row.id not in seen
                    for row in rows
                )
                if better_exists:
                    deferred.append(item)
                    continue
            seen.add(item.id)
            picked.append(item)
            topic_counts[topic] += 1
            if country:
                country_counts[country] += 1
            if region:
                region_counts[region] += 1
            taken += 1
        if not enforce_topic or len(picked) >= limit:
            return
        for item in deferred:
            if len(picked) >= limit:
                break
            if max_take is not None and taken >= max_take:
                break
            if item.id in seen:
                continue
            topic = topic_tag_for_item(item)
            if topic != "general" and topic_counts[topic] >= topic_limit:
                if len(picked) >= max(2, limit // 2):
                    continue
            country = _country_key(item)
            if (
                enforce_country
                and country
                and country_counts[country] >= country_limit
                and len(picked) >= max(2, limit // 2)
            ):
                continue
            seen.add(item.id)
            picked.append(item)
            topic_counts[topic] += 1
            if country:
                country_counts[country] += 1
            region = region_tag_for_item(item)
            if region:
                region_counts[region] += 1
            taken += 1

    # First pass: seed one item per macro-region when inventory exists.
    available_regions = {
        region_tag_for_item(item)
        for item in non_egypt
        if region_tag_for_item(item)
    }
    for region_id in MACRO_REGIONS:
        if len(picked) >= limit:
            break
        if region_id not in available_regions:
            continue
        if region_counts[region_id] > 0:
            continue
        seed_pool = [
            item
            for item in non_egypt
            if region_tag_for_item(item) == region_id and item.id not in seen
        ]
        _take(seed_pool, max_take=1, enforce_topic=True, prefer_new_region=False)

    _take(non_egypt, enforce_topic=True, prefer_new_region=True)
    _take(egypt, max_take=egypt_limit, enforce_topic=True)
    if len(picked) < limit and not non_egypt:
        _take(egypt, enforce_topic=False, enforce_country=False)
    return picked


def prioritize_media_items(items: list[Item]) -> list[Item]:
    """Videos with thumbnails first, then other videos, then podcasts/audio."""

    def sort_key(item: Item) -> tuple[int, float]:
        kind = (item.kind or "").lower()
        has_thumb = 0 if usable_thumbnail(item.thumbnail) else 1
        if kind == "video":
            tier = 0 + has_thumb
        elif kind == "podcast":
            tier = 4
        else:
            tier = 2 + has_thumb
        published = item.published or datetime.min.replace(tzinfo=timezone.utc)
        return (tier, -published.timestamp())

    return sorted(items, key=sort_key)


def coverage_callout(items: Sequence[Item]) -> dict[str, Any] | None:
    """Surface other countries in today's mix when Egypt dominates — or when
    several places are active (up to COVERAGE_ALSO_LIMIT countries)."""
    if len(items) < 6:
        return None
    egypt = 0
    other_places: list[str] = []
    for item in items:
        tag = place_tag(item.title, item.snippet)
        if not tag:
            if is_egypt_heavy(item):
                egypt += 1
            continue
        if tag == "Egypt":
            egypt += 1
        else:
            other_places.append(tag)
    also = [name for name, _ in Counter(other_places).most_common(COVERAGE_ALSO_LIMIT)]
    if not also:
        return None
    egypt_share = egypt / max(len(items), 1)
    if egypt_share >= EGYPT_SHARE_THRESHOLD:
        return {"egypt_share": egypt, "also": also}
    # Soft continent diversity callout when enough distinct places are present.
    if len(also) >= 3:
        return {"egypt_share": egypt, "also": also}
    return None


def is_fresh_update(generated_at: datetime, *, now: datetime | None = None) -> bool:
    """True when the page was generated less than two hours ago."""
    stamped = generated_at
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    current = now or _utc_now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return (current - stamped) <= timedelta(hours=2)


def collect_source_names(
    sources_cfg: Mapping[str, Any] | Sequence[Any] | None = None,
    scholars_cfg: Mapping[str, Any] | Sequence[Any] | None = None,
) -> list[str]:
    """Build a sorted footer list of configured outlet and scholar names."""

    def _rows(cfg: Mapping[str, Any] | Sequence[Any] | None, key: str) -> Iterable[Any]:
        if cfg is None:
            return []
        if isinstance(cfg, Mapping):
            rows = cfg.get(key) or cfg.get("sources") or cfg.get("scholars") or []
            return rows if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
        if isinstance(cfg, Sequence) and not isinstance(cfg, (str, bytes)):
            return cfg
        return []

    names: list[str] = []
    for entry in _rows(sources_cfg, "sources"):
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or "").strip()
        if name:
            names.append(name)
    for entry in _rows(scholars_cfg, "scholars"):
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or "").strip()
        if name:
            names.append(f"{name} (scholar)")
    deduped: dict[str, str] = {}
    for name in names:
        deduped.setdefault(name.casefold(), name)
    return sorted(deduped.values(), key=str.casefold)


def _split_media_entries(rows: Sequence[Item]) -> dict[str, list[Item]]:
    watch = [item for item in rows if (item.kind or "").lower() == "video"]
    listen = [item for item in rows if (item.kind or "").lower() == "podcast"]
    other = [
        item
        for item in rows
        if (item.kind or "").lower() not in {"video", "podcast"}
    ]
    if not watch and other:
        watch = list(other)
        other = []
    elif other:
        watch = list(watch) + list(other)
    return {"watch": watch, "listen": listen}


def country_slug_for_place(place: str | None) -> str | None:
    if not place:
        return None
    slug = place.casefold().replace(" ", "-")
    return slug if slug in COUNTRY_PAGES else None


_MACRO_PLACE_TO_REGION: dict[str, str] = {
    "west africa": "west",
    "east africa": "east",
    "southern africa": "southern",
    "central africa": "central",
    "north africa": "north",
    "sahara": "north",
    "maghreb": "north",
}


def place_href(place: str | None) -> str:
    """Static href for a place chip — country page, region page, or regions index."""
    if not place:
        return "regions.html"
    slug = country_slug_for_place(place)
    if slug:
        return f"{slug}.html"
    region_id = _MACRO_PLACE_TO_REGION.get(place.casefold())
    if region_id and region_id in REGION_PAGE_META:
        return f"{REGION_PAGE_META[region_id]['slug']}.html"
    return "regions.html"


def group_items_by_region(items: Sequence[Item]) -> dict[str, list[Item]]:
    grouped: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        region = region_tag_for_item(item)
        if region:
            grouped[region].append(item)
    for rows in grouped.values():
        rows.sort(
            key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
    return dict(grouped)


def pick_past_stories(
    items: Sequence[Item],
    *,
    now: datetime | None = None,
    older_than_days: int = PAST_STORIES_DAYS,
    limit: int = 80,
) -> list[Item]:
    """Chronological vault of older retained stories (any section) for Archive browse."""
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        clock = clock.replace(tzinfo=timezone.utc)
    else:
        clock = clock.astimezone(timezone.utc)
    cutoff = clock - timedelta(days=older_than_days)
    past = [
        item
        for item in items
        if item.published and _ensure_published_utc(item.published) < cutoff
    ]
    past.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return past[:limit]


def match_reasons(item: Item) -> list[str]:
    """Build-time keyword hints for 'Why am I seeing this?'."""
    hay = f"{item.title} {item.snippet} {item.source}".casefold()
    hits = [kw for kw in MATCH_KEYWORDS if kw in hay]
    place = place_tag(item.title, item.snippet)
    if place:
        hits.append(place)
    return hits[:6]


def region_chip_strip(items: Sequence[Item], *, limit: int = 7) -> list[dict[str, str]]:
    """Top places seen in recent items for Across Africa today chips."""
    counts: Counter[str] = Counter()
    for item in items:
        place = place_tag(item.title, item.snippet)
        slug = country_slug_for_place(place)
        if place and slug:
            counts[place] += 1
    chips: list[dict[str, str]] = []
    for place, _count in counts.most_common(limit):
        slug = country_slug_for_place(place)
        if not slug:
            continue
        chips.append({"label": place, "href": f"{slug}.html", "slug": slug})
    return chips


def pick_secondary_pack(
    items: Sequence[Item],
    *,
    exclude_ids: set[str],
    limit: int = SECONDARY_PACK_COUNT,
) -> list[Item]:
    """Lead + side pack under hero: prefer pictured non-featured stories."""
    candidates = [
        item
        for item in sorted(
            items,
            key=lambda row: (
                0 if usable_thumbnail(row.thumbnail) else 1,
                -(row.published or datetime.min.replace(tzinfo=timezone.utc)).timestamp(),
            ),
        )
        if item.id not in exclude_ids
        and (item.kind or "").lower() not in {"video", "podcast"}
    ]
    return candidates[:limit]


def watch_rail_shuffle_seed(now: datetime | None = None) -> int:
    """Hour-bucket seed so the Watch rail reshuffles ~hourly / per rebuild."""
    stamped = now or datetime.now(timezone.utc)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    else:
        stamped = stamped.astimezone(timezone.utc)
    return int(stamped.timestamp() // 3600)


def pick_watch_rail(
    items: Sequence[Item],
    *,
    limit: int = WATCH_RAIL_COUNT,
    playlist_sources: set[str] | frozenset[str] | None = None,
    rng: random.Random | None = None,
    now: datetime | None = None,
) -> list[Item]:
    """Pick Watch rail videos, preferring curated playlist items with a shuffle.

    Playlist-sourced videos are shuffled (hour-bucket seed by default) so the
    homepage showcase cycles among Lee's curated YouTube playlists on each
    rebuild. Non-playlist media fills any remaining slots.
    """
    from src.playlists import is_playlist_source

    sources = playlist_sources or frozenset()
    media = [
        item
        for item in items
        if (item.kind or "").lower() == "video"
        or ((item.section or "").lower() == "media" and (item.kind or "").lower() != "podcast")
    ]
    playlist_items = [
        item for item in media if is_playlist_source(item.source, sources)
    ]
    other_items = [
        item for item in media if not is_playlist_source(item.source, sources)
    ]

    picker = rng if rng is not None else random.Random(watch_rail_shuffle_seed(now))

    # Prefer HQ thumbs inside the playlist pool, then shuffle for cycling.
    playlist_ranked = prioritize_media_items(playlist_items)
    with_thumb = [item for item in playlist_ranked if usable_thumbnail(item.thumbnail)]
    without_thumb = [item for item in playlist_ranked if not usable_thumbnail(item.thumbnail)]
    picker.shuffle(with_thumb)
    picker.shuffle(without_thumb)
    shuffled_playlists = with_thumb + without_thumb

    picked: list[Item] = []
    seen: set[str] = set()
    for item in shuffled_playlists:
        if item.id in seen:
            continue
        picked.append(item)
        seen.add(item.id)
        if len(picked) >= limit:
            return picked

    for item in prioritize_media_items(other_items):
        if item.id in seen:
            continue
        picked.append(item)
        seen.add(item.id)
        if len(picked) >= limit:
            break
    return picked


def pick_field_rail(items: Sequence[Item], *, limit: int = FIELD_RAIL_COUNT) -> list[Item]:
    field = [item for item in items if (item.section or "").lower() == "field"]
    field.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return field[:limit]


def pick_research_rail(
    items: Sequence[Item], *, limit: int = RESEARCH_RAIL_COUNT
) -> list[Item]:
    """OpenAlex / Crossref / journal papers rail (newest first, soft Egypt cap)."""
    research = [
        item
        for item in items
        if (item.section or "").lower() == "research"
        or (item.kind or "").lower() == "paper"
    ]
    if not research or limit <= 0:
        return []
    research = sorted(
        research,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    egypt_limit = _egypt_cap(limit)
    picked: list[Item] = []
    egypt_count = 0
    deferred: list[Item] = []
    for item in research:
        if is_egypt_heavy(item):
            if egypt_count >= egypt_limit:
                deferred.append(item)
                continue
            egypt_count += 1
        picked.append(item)
        if len(picked) >= limit:
            return picked
    for item in deferred:
        if len(picked) >= limit:
            break
        picked.append(item)
    return picked


def pick_just_in(items: Sequence[Item], *, exclude_ids: set[str], limit: int = JUST_IN_COUNT) -> list[Item]:
    """Title + kind only strip (newest first, soft Egypt cap via pick_latest_grid logic)."""
    # Prefer articles / papers so the strip reads as news, not Watch redux.
    text_items = [
        item
        for item in items
        if (item.kind or "").lower() not in {"video", "podcast"}
    ]
    pool = text_items or list(items)
    return pick_latest_grid(pool, exclude_ids=exclude_ids, limit=limit)


def pick_archive_pack(items: Sequence[Item], *, limit: int = ARCHIVE_PACK_COUNT) -> list[Item]:
    archive = [item for item in items if (item.section or "").lower() == "archive"]
    archive.sort(
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return archive[:limit]


def group_items_by_country(items: Sequence[Item]) -> dict[str, list[Item]]:
    grouped: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        slug = country_slug_for_place(place_tag(item.title, item.snippet))
        if slug:
            grouped[slug].append(item)
    for rows in grouped.values():
        rows.sort(
            key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
    return dict(grouped)


def scholar_handle(source: str | None) -> str:
    raw = (source or "").strip()
    match = re.search(r"@([^)\s]+)", raw)
    if match:
        return f"@{match.group(1)}"
    alias = display_source(raw)
    return alias[:1].upper() if alias else "?"


def _copy_static(output_dir: Path) -> None:
    dest = output_dir / "static"
    if dest.exists():
        shutil.rmtree(dest)
    if STATIC_DIR.exists():
        shutil.copytree(STATIC_DIR, dest)


def render_site(
    items: list[Item],
    output_dir: Path | None = None,
    *,
    generated_at: datetime | None = None,
    on_this_day: OnThisDay | None = None,
    site_of_the_week: SiteOfTheWeek | None = None,
    site_link: str = DEFAULT_SITE_LINK,
    feed_limit: int = 40,
    source_names: Sequence[str] | None = None,
    contact: str | None = None,
    playlist_sources: set[str] | frozenset[str] | None = None,
) -> Path:
    """Render static HTML pages and feed.xml from items into output_dir."""
    out = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    env = _jinja_env()
    stamped = generated_at or _utc_now()
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)

    grouped = group_by_section(items)

    # Weekday edition + hero carousel helpers (diverse pipeline mix).
    from src.ui_later import (
        HERO_CAROUSEL_INTERVAL_MS,
        HERO_CAROUSEL_LIMIT,
        active_country_slugs,
        atlas_pins_for_items,
        build_search_index,
        edition_section_order,
        pick_carousel,
        week_in_review_items,
    )

    carousel = pick_carousel(items, limit=HERO_CAROUSEL_LIMIT)
    featured = carousel[0] if carousel else pick_featured(items)
    # Only the primary featured slide is de-duplicated from home modules so the
    # rest of the carousel can still appear in Latest / rails (fresh mix).
    exclude_featured = {featured.id} if featured is not None else set()

    home_sections: list[dict[str, Any]] = []
    nav_sections: list[dict[str, Any]] = []
    for key in SECTION_ORDER:
        meta = SECTION_META[key]
        rows = grouped.get(key) or []
        if key == "media":
            rows = prioritize_media_items(rows)
            grouped[key] = rows
        nav_sections.append({**meta, "count": len(rows), "has_items": bool(rows)})
        if not rows:
            continue
        preview = list(rows)
        if featured is not None and key == featured.section:
            preview = [item for item in preview if item.id != featured.id]
        layout = "list" if (len(home_sections) % 2 == 1) else "grid"
        block: dict[str, Any] = {
            **meta,
            "entries": preview[:HOME_PREVIEW_COUNT],
            "total": len(rows),
            "layout": layout,
            "video_entries": (
                [item for item in preview if (item.kind or "").lower() == "video"][
                    :HOME_PREVIEW_COUNT
                ]
                if key == "media"
                else []
            ),
        }
        if key == "media":
            split = _split_media_entries(preview)
            block["watch_entries"] = split["watch"][:6]
            block["listen_entries"] = split["listen"][:6]
            block["split_media"] = bool(split["watch"] and split["listen"])
        home_sections.append(block)

    trending_strip = pick_trending_strip(
        items, exclude_ids=exclude_featured, limit=TRENDING_STRIP_COUNT
    )
    # Latest Discoveries should read as news/research scroll, not Watch redux.
    story_pool = [
        item
        for item in items
        if (item.kind or "").lower() not in {"video", "podcast"}
    ] or list(items)
    latest_grid = pick_latest_grid(
        story_pool, exclude_ids=exclude_featured, limit=HOME_LATEST_COUNT
    )
    secondary_exclude = set(exclude_featured) | {item.id for item in latest_grid[:1]}
    secondary_pack = pick_secondary_pack(items, exclude_ids=secondary_exclude)
    just_in = pick_just_in(items, exclude_ids=exclude_featured, limit=JUST_IN_COUNT)
    watch_rail = pick_watch_rail(
        items,
        playlist_sources=playlist_sources,
        now=stamped,
    )
    field_rail = pick_field_rail(items)
    research_rail = pick_research_rail(items)
    headlines_band = pick_latest_grid(
        [
            item
            for item in items
            if (item.kind or "").lower() not in {"video", "podcast"}
        ]
        or list(items),
        exclude_ids=exclude_featured,
        limit=HEADLINES_BAND_COUNT,
    )

    news_count = len(grouped.get("news") or [])
    quiet_news = news_count < QUIET_NEWS_THRESHOLD
    archive_pack = pick_archive_pack(items) if quiet_news else []
    # When breaking news is thin, lean home modules toward research + media.
    if quiet_news:
        for block in home_sections:
            if block["slug"] in {"research", "media"}:
                block["layout"] = "grid"
                block["emphasize"] = True

    order = edition_section_order(stamped)
    home_sections.sort(
        key=lambda block: order.index(block["slug"]) if block["slug"] in order else 99
    )
    edition_label = {
        0: "Media Monday",
        4: "Research Friday",
    }.get(stamped.astimezone(timezone.utc).weekday())

    region_chips = region_chip_strip(items)
    by_country = group_items_by_country(items)
    by_region = group_items_by_region(items)
    past_stories = pick_past_stories(items, now=stamped)
    atlas_pins = atlas_pins_for_items(items)
    map_active = active_country_slugs(items)
    review_groups = week_in_review_items(items)
    search_index = build_search_index(items)

    callout = coverage_callout(
        sorted(
            items,
            key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )[:40]
    )
    fresh = is_fresh_update(stamped)
    day_ago = stamped - timedelta(days=1)
    new_since_yesterday = sum(
        1
        for item in items
        if item.published and _ensure_published_utc(item.published) >= day_ago
    )

    contact_value = (contact or contact_email()).strip() or contact_email()
    default_contact = contact_email().strip().casefold()
    contact_is_placeholder = (
        "placeholder" in contact_value.casefold()
        or contact_value.casefold()
        in {default_contact, "contact@example.com", "you@example.com"}
    )

    region_nav = [
        {
            "id": meta["id"],
            "label": meta["label"].replace(" Africa", ""),
            "slug": f"{meta['slug']}.html",
        }
        for meta in (REGION_PAGE_META[rid] for rid in ("north", "east", "west", "central", "southern"))
    ]

    sitemap_links = [
        {"href": "index.html", "label": "Home"},
        *[
            {"href": f"{meta['slug']}.html", "label": meta["nav"]}
            for meta in (SECTION_META[key] for key in SECTION_ORDER)
        ],
        {"href": "regions.html", "label": "Regions"},
        {"href": "atlas.html", "label": "Atlas"},
        {"href": "about.html", "label": "About"},
        {"href": "faq.html", "label": "FAQ"},
        {"href": "contact.html", "label": "Contact"},
        {"href": "sources.html", "label": "Sources"},
        {"href": "week-review.html", "label": "Week"},
        {"href": "calendar.html", "label": "Days"},
        {"href": "feed.xml", "label": "RSS"},
    ]

    common = {
        "site_name": "Archaeology News Africa",
        "site_tagline": SITE_TAGLINE,
        "site_slogan": SITE_TAGLINE,
        "generated_at": stamped,
        "nav_sections": nav_sections,
        "section_meta": SECTION_META,
        "contact_email": contact_value,
        "contact_is_placeholder": contact_is_placeholder,
        "feed_href": "feed.xml",
        "site_link": site_link,
        "source_names": list(source_names or []),
        "updated_fresh": fresh,
        "snippet_limit_grid": SNIPPET_GRID,
        "snippet_limit_section": SNIPPET_SECTION,
        "snippet_limit_expand": SNIPPET_EXPAND,
        "search_suggestions": [
            "Egypt",
            "Kenya",
            "Mali",
            "Sudan",
            "rock art",
            "West Africa",
            "human origins",
            "Nubia",
            "Aksum",
        ],
        "regions_href": "regions.html",
        "sources_href": "sources.html",
        "about_href": "about.html",
        "faq_href": "faq.html",
        "contact_href": "contact.html",
        "calendar_href": "calendar.html",
        "region_nav": region_nav,
        "show_why": True,
        "sitemap_links": sitemap_links,
        "new_since_yesterday": new_since_yesterday,
        "brand_logo": "logo-strata-mark.png",
        "brand_logo_full": "logo-strata.png",
    }

    # Day calendar log (browse-by-day archive from 2026-12-07).
    from src.calendar_log import (
        CALENDAR_START,
        day_html_name,
        load_all_day_logs,
        seed_day_one_if_needed,
        upsert_today_log,
    )

    seed_day_one_if_needed(items, generated_at=stamped)
    upsert_today_log(items, generated_at=stamped)
    calendar_days = load_all_day_logs(through=stamped.date())

    index_html = env.get_template("index.html").render(
        **common,
        page_title=common["site_name"],
        intro=(
            "A free daily hub for African archaeology: news stories, new papers, "
            "scholar posts, video and archive material — always linking out to the original."
        ),
        featured=featured,
        on_this_day=on_this_day,
        site_of_the_week=site_of_the_week,
        trending_strip=trending_strip,
        just_in=just_in,
        secondary_pack=secondary_pack,
        watch_rail=watch_rail,
        field_rail=field_rail,
        research_rail=research_rail,
        headlines_band=headlines_band,
        region_chips=region_chips,
        archive_pack=archive_pack,
        quiet_news=quiet_news,
        latest_grid=latest_grid,
        home_sections=home_sections,
        item_count=len(items),
        coverage_callout=callout,
        card_context="grid",
        hero_bleed=bool(
            (carousel and usable_thumbnail(carousel[0].thumbnail))
            or (featured and usable_thumbnail(featured.thumbnail))
        ),
        carousel=carousel,
        hero_carousel_interval_ms=HERO_CAROUSEL_INTERVAL_MS,
        edition_label=edition_label,
        photo_break=site_of_the_week,
        map_active=sorted(map_active),
    )
    (out / "index.html").write_text(index_html, encoding="utf-8")

    section_template = env.get_template("section.html")
    for key in SECTION_ORDER:
        rows = grouped.get(key) or []
        meta = SECTION_META[key]
        video_rows = (
            [item for item in rows if (item.kind or "").lower() == "video"]
            if key == "media"
            else []
        )
        podcast_rows = (
            [item for item in rows if (item.kind or "").lower() == "podcast"]
            if key == "media"
            else []
        )
        html = section_template.render(
            **common,
            page_title=f"{meta['label']} — {common['site_name']}",
            section_key=key,
            section=meta,
            items=rows,
            video_items=video_rows,
            podcast_items=podcast_rows,
            card_context="section",
            on_this_day=on_this_day,
            site_of_the_week=site_of_the_week,
            media_filters=key == "media",
            density_toggle=True,
            section_feed_href=f"{meta['slug']}.xml",
            past_stories=past_stories if key == "archive" else [],
        )
        (out / f"{meta['slug']}.html").write_text(html, encoding="utf-8")
        write_feed(
            rows,
            out / f"{meta['slug']}.xml",
            site_title=f"{meta['label']} — {common['site_name']}",
            site_link=site_link,
            site_description=meta["blurb"],
            generated_at=stamped,
            limit=feed_limit,
        )

    # Regions index
    regions_html = env.get_template("regions.html").render(
        **common,
        page_title=f"Regions — {common['site_name']}",
        region_groups=[
            {
                "id": rid,
                "label": REGION_PAGE_META[rid]["label"],
                "href": f"{REGION_PAGE_META[rid]['slug']}.html",
                "count": len(by_region.get(rid) or []),
                "deck": REGION_PAGE_META[rid]["deck"],
                "countries": [
                    {
                        "slug": slug,
                        "name": COUNTRY_PAGES[slug],
                        "count": len(by_country.get(slug) or []),
                        "href": f"{slug}.html",
                    }
                    for slug in REGION_GROUPS.get(rid, ())
                    if slug in COUNTRY_PAGES
                ],
            }
            for rid in ("north", "east", "west", "central", "southern")
        ],
        active_countries=[
            {
                "slug": slug,
                "name": COUNTRY_PAGES[slug],
                "count": len(rows),
                "href": f"{slug}.html",
            }
            for slug, rows in sorted(by_country.items(), key=lambda kv: (-len(kv[1]), kv[0]))
            if slug in COUNTRY_PAGES
        ],
    )
    (out / "regions.html").write_text(regions_html, encoding="utf-8")

    region_template = env.get_template("region.html")
    for rid in ("north", "east", "west", "central", "southern"):
        meta = REGION_PAGE_META[rid]
        rows = by_region.get(rid) or []
        html = region_template.render(
            **common,
            page_title=f"{meta['label']} — {common['site_name']}",
            region=meta,
            region_id=rid,
            items=rows,
            countries=[
                {
                    "slug": slug,
                    "name": COUNTRY_PAGES[slug],
                    "count": len(by_country.get(slug) or []),
                    "href": f"{slug}.html",
                }
                for slug in REGION_GROUPS.get(rid, ())
                if slug in COUNTRY_PAGES
            ],
            card_context="section",
        )
        (out / f"{meta['slug']}.html").write_text(html, encoding="utf-8")

    country_template = env.get_template("country.html")
    for slug, name in COUNTRY_PAGES.items():
        rows = by_country.get(slug) or []
        parent_region = next(
            (rid for rid, countries in REGION_GROUPS.items() if slug in countries),
            None,
        )
        parent_meta = REGION_PAGE_META.get(parent_region or "")
        html = country_template.render(
            **common,
            page_title=f"{name} — {common['site_name']}",
            country_name=name,
            country_slug=slug,
            items=rows,
            parent_region=parent_meta,
            card_context="section",
        )
        (out / f"{slug}.html").write_text(html, encoding="utf-8")

    sources_html = env.get_template("sources.html").render(
        **common,
        page_title=f"Sources — {common['site_name']}",
        source_groups=[
            {
                "label": meta["label"],
                "names": sorted(
                    {
                        display_source(item.source)
                        for item in (grouped.get(key) or [])
                        if item.source
                    },
                    key=str.casefold,
                ),
            }
            for key, meta in ((k, SECTION_META[k]) for k in SECTION_ORDER)
            if grouped.get(key)
        ],
        all_source_names=list(source_names or []),
    )
    (out / "sources.html").write_text(sources_html, encoding="utf-8")

    atlas_html = env.get_template("atlas.html").render(
        **common,
        page_title=f"Research Atlas — {common['site_name']}",
        atlas_pins=atlas_pins,
    )
    (out / "atlas.html").write_text(atlas_html, encoding="utf-8")

    about_html = env.get_template("about.html").render(
        **common,
        page_title=f"About — {common['site_name']}",
        retention_days={
            "news": 90,
            "field": 90,
            "media": 180,
            "research": 365,
            "archive": "indefinite",
        },
    )
    (out / "about.html").write_text(about_html, encoding="utf-8")

    faq_html = env.get_template("faq.html").render(
        **common,
        page_title=f"FAQ — {common['site_name']}",
    )
    (out / "faq.html").write_text(faq_html, encoding="utf-8")

    contact_html = env.get_template("contact.html").render(
        **common,
        page_title=f"Contact — {common['site_name']}",
    )
    (out / "contact.html").write_text(contact_html, encoding="utf-8")

    review_html = env.get_template("week_review.html").render(
        **common,
        page_title=f"Week in review — {common['site_name']}",
        review_groups=[
            {
                "slug": key,
                "label": SECTION_META.get(key, {}).get("label", key.title()),
                "entries": rows,
            }
            for key, rows in (
                (k, review_groups[k]) for k in SECTION_ORDER if review_groups.get(k)
            )
        ],
        card_context="grid",
    )
    (out / "week-review.html").write_text(review_html, encoding="utf-8")

    calendar_html = env.get_template("calendar.html").render(
        **common,
        page_title=f"Browse by day — {common['site_name']}",
        calendar_days=calendar_days,
        calendar_start_label=CALENDAR_START.strftime("%d %b %Y"),
    )
    (out / "calendar.html").write_text(calendar_html, encoding="utf-8")

    day_template = env.get_template("day.html")
    for index, day_row in enumerate(calendar_days):
        newer = calendar_days[index - 1] if index > 0 else None
        older = calendar_days[index + 1] if index + 1 < len(calendar_days) else None
        day_html = day_template.render(
            **common,
            page_title=f"{day_row['label']} — {common['site_name']}",
            day_label=day_row["label"],
            day_iso=day_row["iso"],
            items=day_row["items"],
            item_count=day_row["count"],
            card_context="section",
            prev_day_href=older["href"] if older else None,
            prev_day_label=older["label"] if older else None,
            next_day_href=newer["href"] if newer else None,
            next_day_label=newer["label"] if newer else None,
        )
        (out / day_html_name(day_row["date"])).write_text(day_html, encoding="utf-8")

    import json

    (out / "search-index.json").write_text(
        json.dumps({"generated_at": stamped.isoformat(), "items": search_index}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    write_feed(
        items,
        out / "feed.xml",
        site_title=common["site_name"],
        site_link=site_link,
        generated_at=stamped,
        limit=feed_limit,
    )

    _copy_static(out)
    logger.info(
        "Rendered %s item(s) → %s (index + %s section page(s) + feeds)",
        len(items),
        out,
        len(SECTION_ORDER),
    )
    return out
