"""Jinja2 HTML rendering for Archaeology News Africa (UI pack)."""

from __future__ import annotations

import logging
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
        "nav": "Media",
        "slug": "media",
        "blurb": "Lectures, excavation films and archaeology podcasts.",
    },
    "archive": {
        "label": "From the Archive",
        "nav": "Archive",
        "slug": "archive",
        "blurb": "Expedition reports, out-of-copyright books and older finds.",
    },
}

HOME_PREVIEW_COUNT = 9
HOME_LATEST_COUNT = 6
SECTION_ORDER = ("news", "research", "field", "media", "archive")

SOURCE_ALIASES: dict[str, str] = {
    "Google News Egypt archaeology": "Google News · Egypt",
    "Google News Ethiopia archaeology": "Google News · Ethiopia",
    "Google News African archaeology": "Google News · Africa",
    "GDELT African archaeology": "GDELT",
    "OpenAlex African archaeology": "OpenAlex",
    "Internet Archive African archaeology": "Internet Archive",
    "Phys.org Archaeology": "Phys.org",
    "ScienceDaily Archaeology": "ScienceDaily",
    "Ancient Egypt Research Associates": "AERA",
}

# Ordered place detectors: first match wins (more specific before generic).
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
    ("Nigeria", ("nigeria", "nolie", "nok culture", "ife", "benin city")),
    ("Ghana", ("ghana", "ashanti", "asante")),
    ("Morocco", ("morocco", "moroccan", "jebel irhoud")),
    ("Algeria", ("algeria", "algerian", "tassili")),
    ("Tunisia", ("tunisia", "carthage", "carthaginian")),
    ("Libya", ("libya", "libyan", "cyrene")),
    ("Senegal", ("senegal", "senegambian")),
    ("Namibia", ("namibia", "namibian")),
    ("Botswana", ("botswana", "kgalagadi")),
    ("Uganda", ("uganda", "ugandan")),
    ("Rwanda", ("rwanda",)),
    ("Madagascar", ("madagascar",)),
    ("Congo", ("congo", "kinshasa", "brazzaville")),
    ("Cameroon", ("cameroon",)),
    ("Mozambique", ("mozambique",)),
    ("Angola", ("angola",)),
    ("Chad", (" chad", "lake chad")),
    ("Niger", (" niger ", "air mountains")),
    ("Sahara", ("sahara", "sahel")),
    ("Maghreb", ("maghreb", "north africa")),
    ("West Africa", ("west africa", "west african")),
    ("East Africa", ("east africa", "east african", "horn of africa")),
    ("Southern Africa", ("southern africa", "southern african")),
    ("Central Africa", ("central africa", "central african")),
]

REGION_NAV = (
    {"id": "north", "label": "North", "slug": "regions.html#north"},
    {"id": "east", "label": "East", "slug": "regions.html#east"},
    {"id": "west", "label": "West", "slug": "regions.html#west"},
    {"id": "central", "label": "Central", "slug": "regions.html#central"},
    {"id": "southern", "label": "Southern", "slug": "regions.html#southern"},
)

EGYPT_SHARE_THRESHOLD = 0.45
COVERAGE_ALSO_LIMIT = 5
SNIPPET_GRID = 120
SNIPPET_SECTION = 280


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
    env.filters["display_source"] = display_source
    env.filters["display_title"] = display_title
    env.filters["card_snippet"] = card_snippet
    env.filters["place_tag"] = place_tag
    env.filters["snippet_lang"] = snippet_lang
    env.filters["kind_class"] = kind_class
    return env


def format_date(value: datetime | None) -> str:
    """Format a datetime for display (e.g. 07 DEC 2026)."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%d %b %Y").upper()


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
    # Collapse repeated Google News country suffixes.
    if raw.startswith("Google News "):
        rest = raw[len("Google News ") :].replace(" archaeology", "").strip()
        if rest:
            return f"Google News · {rest.title()}"
    # Scholar handles: keep short handle if present.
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


def card_snippet(snippet: str | None, title: str | None = None, limit: int = SNIPPET_GRID) -> str | None:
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


def place_tag(title: str | None = None, snippet: str | None = None) -> str | None:
    """Return a country/region tag when title/snippet matches a known place."""
    hay = f" {title or ''} {snippet or ''} ".casefold()
    for label, needles in PLACE_PATTERNS:
        for needle in needles:
            if needle in hay:
                return label
    return None


def snippet_lang(text: str | None) -> str | None:
    """Heuristic lang for snippets when French/Arabic/Portuguese cues appear."""
    value = text or ""
    if re.search(r"[\u0600-\u06FF]", value):
        return "ar"
    lower = value.casefold()
    fr_hits = sum(1 for w in (" le ", " la ", " les ", " des ", " une ", " archéologie", " fouille") if w in f" {lower} ")
    pt_hits = sum(1 for w in (" de ", " do ", " da ", " uma ", " arqueologia", " escavação") if w in f" {lower} ")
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
        rows.sort(key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        grouped[key] = rows
    return dict(grouped)


def usable_thumbnail(url: str | None) -> str | None:
    """Return a hotlink thumbnail URL only when it looks displayable.

    Google News often supplies tiny outlet logos via googleusercontent ``=w256``
    marks. Those are skipped so the hero and cards can fall back gracefully.
    """
    if not url:
        return None
    value = str(url).strip()
    if not value:
        return None
    lower = value.lower()
    if "lh3.googleusercontent.com" in lower and (
        "=w256" in lower or "=s64" in lower or "=s128" in lower or "=s256" in lower
    ):
        return None
    # Skip obvious logo / mark paths.
    if any(token in lower for token in ("/logo", "favicon", "google_news", "gn_logo")):
        return None
    return value


def pick_featured(items: list[Item]) -> Item | None:
    """Prefer recent usable thumbs; lecture/video before repeated podcast art."""
    if not items:
        return None
    sorted_items = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    usable = [item for item in sorted_items if usable_thumbnail(item.thumbnail)]

    def _is_video(item: Item) -> bool:
        return (item.kind or "").lower() == "video" or (
            (item.section or "").lower() == "media" and (item.kind or "").lower() != "podcast"
        )

    videos = [item for item in usable if _is_video(item)]
    if videos:
        return videos[0]
    non_podcast = [item for item in usable if (item.kind or "").lower() != "podcast"]
    if non_podcast:
        return non_podcast[0]
    if usable:
        return usable[0]
    for item in sorted_items:
        if item.thumbnail:
            return item
    return sorted_items[0]


def coverage_callout(items: Sequence[Item]) -> dict[str, Any] | None:
    """When Egypt dominates, surface other places in today's mix."""
    if len(items) < 6:
        return None
    egypt = 0
    other_places: list[str] = []
    for item in items:
        tag = place_tag(item.title, item.snippet)
        if not tag:
            continue
        if tag == "Egypt":
            egypt += 1
        else:
            other_places.append(tag)
    if egypt / max(len(items), 1) < EGYPT_SHARE_THRESHOLD:
        return None
    also = [name for name, _ in Counter(other_places).most_common(COVERAGE_ALSO_LIMIT)]
    if not also:
        return None
    return {"egypt_share": egypt, "also": also}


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
    # Prefer videos in Watch; fold unclassified media into Watch when no videos.
    if not watch and other:
        watch = list(other)
        other = []
    elif other:
        watch = list(watch) + list(other)
    return {"watch": watch, "listen": listen}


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
) -> Path:
    """Render static HTML pages and feed.xml from items into output_dir.

    Writes index.html, one page per populated section, feed.xml, and copies static/.
    """
    out = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    env = _jinja_env()
    stamped = generated_at or _utc_now()
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)

    grouped = group_by_section(items)
    featured = pick_featured(items)

    home_sections: list[dict[str, Any]] = []
    nav_sections: list[dict[str, Any]] = []
    for key in SECTION_ORDER:
        meta = SECTION_META[key]
        rows = grouped.get(key) or []
        nav_sections.append({**meta, "count": len(rows), "has_items": bool(rows)})
        if not rows:
            continue
        preview = list(rows)
        if featured is not None and key == featured.section:
            preview = [item for item in preview if item.id != featured.id]
        block: dict[str, Any] = {
            **meta,
            "entries": preview[:HOME_PREVIEW_COUNT],
            "total": len(rows),
            "layout": "grid",
        }
        if key == "media":
            split = _split_media_entries(preview)
            block["watch_entries"] = split["watch"][:6]
            block["listen_entries"] = split["listen"][:6]
            block["split_media"] = bool(split["watch"] and split["listen"])
        home_sections.append(block)

    latest = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    latest_grid = [item for item in latest if featured is None or item.id != featured.id][
        :HOME_LATEST_COUNT
    ]

    callout = coverage_callout(latest[:40])
    fresh = is_fresh_update(stamped)

    contact_value = (contact or contact_email()).strip() or contact_email()
    default_contact = contact_email().strip().casefold()
    contact_is_placeholder = (
        "placeholder" in contact_value.casefold()
        or contact_value.casefold() in {default_contact, "contact@example.com", "you@example.com"}
    )

    common = {
        "site_name": "Archaeology News Africa",
        "site_tagline": "Africa's archaeology news, research and discoveries — updated automatically.",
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
        "search_suggestions": ["Egypt", "Kenya", "Mali", "Sudan", "rock art"],
        # Populated by later packs when those pages are generated.
        "regions_href": None,
        "sources_href": None,
        "region_nav": [],
    }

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
        latest_grid=latest_grid,
        home_sections=home_sections,
        item_count=len(items),
        coverage_callout=callout,
        card_context="grid",
    )
    (out / "index.html").write_text(index_html, encoding="utf-8")

    section_template = env.get_template("section.html")
    for key in SECTION_ORDER:
        rows = grouped.get(key) or []
        if not rows:
            continue
        meta = SECTION_META[key]
        html = section_template.render(
            **common,
            page_title=f"{meta['label']} — {common['site_name']}",
            section_key=key,
            section=meta,
            items=rows,
            card_context="section",
            on_this_day=on_this_day,
            site_of_the_week=site_of_the_week,
        )
        (out / f"{meta['slug']}.html").write_text(html, encoding="utf-8")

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
        "Rendered %s item(s) → %s (index + %s section page(s) + feed.xml)",
        len(items),
        out,
        sum(1 for key in SECTION_ORDER if grouped.get(key)),
    )
    return out
