"""Site RSS feed generation (Phase 7)."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

from src.models import Item

DEFAULT_FEED_LIMIT = 40
DEFAULT_SITE_TITLE = "Archaeology News Africa"
DEFAULT_SITE_LINK = "https://leecee056-bot.github.io/Africa-archaeology-news-site-/"
DEFAULT_SITE_DESCRIPTION = (
    "Latest African archaeology news, research, field notes, media and archive "
    "items aggregated by Archaeology News Africa. Headlines and snippets only — "
    "always linking out to the original."
)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _rfc822(value: datetime) -> str:
    return format_datetime(_ensure_utc(value))


def select_feed_items(
    items: list[Item],
    *,
    limit: int = DEFAULT_FEED_LIMIT,
) -> list[Item]:
    """Newest-first selection of items for the site feed."""
    sorted_items = sorted(
        items,
        key=lambda item: item.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    if limit <= 0:
        return sorted_items
    return sorted_items[:limit]


def build_feed_xml(
    items: list[Item],
    *,
    site_title: str = DEFAULT_SITE_TITLE,
    site_link: str = DEFAULT_SITE_LINK,
    site_description: str = DEFAULT_SITE_DESCRIPTION,
    generated_at: datetime | None = None,
    limit: int = DEFAULT_FEED_LIMIT,
) -> str:
    """Build an RSS 2.0 document for the latest site items.

    Returns an XML string with an XML declaration. Item links point at the
    original sources (aggregator policy: link out, never rehost full text).
    """
    stamped = generated_at or datetime.now(timezone.utc)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)

    selected = select_feed_items(items, limit=limit)

    rss = Element("rss", {"version": "2.0"})
    channel = SubElement(rss, "channel")
    SubElement(channel, "title").text = site_title
    SubElement(channel, "link").text = site_link
    SubElement(channel, "description").text = site_description
    SubElement(channel, "language").text = "en"
    SubElement(channel, "lastBuildDate").text = _rfc822(stamped)
    SubElement(channel, "generator").text = "Archaeology News Africa"

    for item in selected:
        entry = SubElement(channel, "item")
        SubElement(entry, "title").text = item.title
        SubElement(entry, "link").text = item.url
        SubElement(entry, "guid", {"isPermaLink": "false"}).text = item.id or item.url
        SubElement(entry, "pubDate").text = _rfc822(item.published)
        # Keep description to the source-supplied snippet only.
        description = item.snippet or item.title
        source_bit = f"Source: {item.source}" if item.source else ""
        section_bit = f"Section: {item.section}" if item.section else ""
        meta = " · ".join(part for part in (source_bit, section_bit) if part)
        body = description if not meta else f"{description}\n\n{meta}"
        SubElement(entry, "description").text = body
        if item.source:
            SubElement(entry, "author").text = item.source

    xml_bytes = tostring(rss, encoding="utf-8", method="xml")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_bytes.decode("utf-8") + "\n"


def write_feed(
    items: list[Item],
    output_path: Path,
    *,
    site_title: str = DEFAULT_SITE_TITLE,
    site_link: str = DEFAULT_SITE_LINK,
    site_description: str = DEFAULT_SITE_DESCRIPTION,
    generated_at: datetime | None = None,
    limit: int = DEFAULT_FEED_LIMIT,
) -> Path:
    """Write feed.xml to output_path and return the path."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    xml = build_feed_xml(
        items,
        site_title=site_title,
        site_link=site_link,
        site_description=site_description,
        generated_at=generated_at,
        limit=limit,
    )
    output_path.write_text(xml, encoding="utf-8")
    return output_path
