"""Jinja2 HTML rendering for Archaeology News Africa (Phase 9)."""

from __future__ import annotations

import logging
import shutil
from collections import defaultdict
from datetime import datetime, timezone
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
SECTION_ORDER = ("news", "research", "field", "media", "archive")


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
    return value


def pick_featured(items: list[Item]) -> Item | None:
    """Prefer a recent item with a usable thumbnail; otherwise the newest item."""
    if not items:
        return None
    sorted_items = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    usable = [item for item in sorted_items if usable_thumbnail(item.thumbnail)]
    for item in usable:
        if (item.section or "").lower() == "media" or (item.kind or "").lower() in {
            "video",
            "podcast",
        }:
            return item
    if usable:
        return usable[0]
    for item in sorted_items:
        if item.thumbnail:
            return item
    return sorted_items[0]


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
    # Stable unique list, case-insensitive.
    deduped: dict[str, str] = {}
    for name in names:
        deduped.setdefault(name.casefold(), name)
    return sorted(deduped.values(), key=str.casefold)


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

    # Home preview blocks in canonical order; skip empty sections.
    home_sections: list[dict[str, Any]] = []
    nav_sections: list[dict[str, Any]] = []
    for key in SECTION_ORDER:
        meta = SECTION_META[key]
        rows = grouped.get(key) or []
        nav_sections.append({**meta, "count": len(rows), "has_items": bool(rows)})
        if not rows:
            continue
        # Exclude the featured item from the first news preview to reduce duplication.
        preview = list(rows)
        if featured is not None and key == featured.section:
            preview = [item for item in preview if item.id != featured.id]
        home_sections.append(
            {
                **meta,
                # Use "entries" (not "items") so Jinja does not hit dict.items.
                "entries": preview[:HOME_PREVIEW_COUNT],
                "total": len(rows),
            }
        )

    # Latest Discoveries: newest across all sections for the home grid.
    latest = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    latest_grid = [item for item in latest if featured is None or item.id != featured.id][:6]

    common = {
        "site_name": "Archaeology News Africa",
        "site_tagline": "Africa's archaeology news, research and discoveries — updated automatically.",
        "generated_at": stamped,
        "nav_sections": nav_sections,
        "section_meta": SECTION_META,
        "contact_email": (contact or contact_email()).strip() or contact_email(),
        "feed_href": "feed.xml",
        "site_link": site_link,
        "source_names": list(source_names or []),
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
