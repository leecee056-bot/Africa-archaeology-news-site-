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
        "blurb": "Video lectures, excavation films and a few curated archaeology podcasts.",
    },
    "archive": {
        "label": "From the Archive",
        "nav": "Archive",
        "slug": "archive",
        "blurb": "Expedition reports, out-of-copyright books and older finds.",
    },
}

HOME_PREVIEW_COUNT = 9
TRENDING_STRIP_COUNT = 12
LATEST_GRID_COUNT = 6
# Soft cap so Egypt remains present but not the default home face.
EGYPT_HOME_SHARE = 0.34
SECTION_ORDER = ("news", "research", "field", "media", "archive")

# Hosts / URL marks that routinely hotlink-block, are outlet logos, or placeholders.
_THUMB_BLOCK_HOSTS = (
    "lh3.googleusercontent.com",  # Google News channel logos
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
    "favicon",
    "scidaily-logo",
    "logo-rss",
    "?.jpg",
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

    Skip Google News logos, favicon/logo RSS marks, placeholder URLs, and
    known hotlink-blocked hosts so hero and discovery cards omit the image
    instead of rendering empty or broken media.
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
    return value


def is_egypt_heavy(item: Item) -> bool:
    """Heuristic: title/source/snippet lean Egypt-only (Egypt still allowed elsewhere)."""
    text = f"{item.title} {item.source} {item.snippet}".casefold()
    return any(term in text for term in _EGYPT_TERMS)


def _egypt_cap(limit: int) -> int:
    return max(1, int(limit * EGYPT_HOME_SHARE))


def pick_featured(items: list[Item]) -> Item | None:
    """Prefer a recent usable-thumbnail item; favour non-Egypt when choices exist."""
    if not items:
        return None
    sorted_items = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    usable = [item for item in sorted_items if usable_thumbnail(item.thumbnail)]
    pools = [usable, sorted_items]
    for pool in pools:
        non_egypt_media = [
            item
            for item in pool
            if not is_egypt_heavy(item)
            and (
                (item.section or "").lower() == "media"
                or (item.kind or "").lower() == "video"
            )
        ]
        if non_egypt_media:
            return non_egypt_media[0]
        non_egypt = [item for item in pool if not is_egypt_heavy(item)]
        if non_egypt:
            return non_egypt[0]
        if pool:
            return pool[0]
    return sorted_items[0]


def pick_trending_strip(
    items: list[Item],
    *,
    exclude_ids: set[str] | None = None,
    limit: int = TRENDING_STRIP_COUNT,
) -> list[Item]:
    """Build a diverse Latest/Trending strip across sections (round-robin).

    Soft-caps Egypt-heavy items so the home strip stays continent-wide.
    """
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
            # Put deferred Egypt-heavy items back if we still need fillers later.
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
    """Newest home-grid items, preferring non-Egypt stories when available.

    Egypt stays present up to a soft share; only if the continent-wide pool is
    exhausted do extra Egypt items fill remaining slots.
    """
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
    non_egypt = [item for item in sorted_items if not is_egypt_heavy(item)]
    egypt = [item for item in sorted_items if is_egypt_heavy(item)]
    egypt_limit = _egypt_cap(limit)

    picked: list[Item] = []
    seen: set[str] = set()

    def _take(rows: list[Item], max_take: int | None = None) -> None:
        taken = 0
        for item in rows:
            if len(picked) >= limit:
                return
            if max_take is not None and taken >= max_take:
                return
            if item.id in seen:
                continue
            seen.add(item.id)
            picked.append(item)
            taken += 1

    # Prefer continent-wide items first (still newest-first within that pool).
    _take(non_egypt)
    _take(egypt, max_take=egypt_limit)
    # Backfill beyond the soft cap only when the whole pool is Egypt-heavy.
    if len(picked) < limit and not non_egypt:
        _take(egypt)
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
        # Newest first within each tier.
        return (tier, -published.timestamp())

    return sorted(items, key=sort_key)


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
    exclude_featured = {featured.id} if featured is not None else set()

    # Home preview blocks in canonical order; skip empty sections.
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
                "video_entries": (
                    [item for item in preview if (item.kind or "").lower() == "video"][
                        :HOME_PREVIEW_COUNT
                    ]
                    if key == "media"
                    else []
                ),
            }
        )

    # Horizontal Latest / Trending strip: diverse across sections.
    trending_strip = pick_trending_strip(
        items, exclude_ids=exclude_featured, limit=TRENDING_STRIP_COUNT
    )

    # Latest Discoveries: newest across all sections for the home grid.
    latest_grid = pick_latest_grid(
        items, exclude_ids=exclude_featured, limit=LATEST_GRID_COUNT
    )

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
        trending_strip=trending_strip,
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
