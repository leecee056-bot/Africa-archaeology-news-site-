"""Expand curated YouTube playlist config into free Atom RSS sources."""

from __future__ import annotations

from typing import Any

YOUTUBE_PLAYLIST_FEED = (
    "https://www.youtube.com/feeds/videos.xml?playlist_id={playlist_id}"
)

# Stable prefix so the Watch rail can prefer playlist-sourced videos.
PLAYLIST_SOURCE_PREFIX = "Playlist · "


def playlist_feed_url(playlist_id: str) -> str:
    """Build the public YouTube Atom feed URL for a playlist."""
    cleaned = (playlist_id or "").strip()
    if not cleaned:
        raise ValueError("playlist_id is required")
    return YOUTUBE_PLAYLIST_FEED.format(playlist_id=cleaned)


def playlist_source_name(title: str) -> str:
    """Display name used as Item.source for playlist videos."""
    cleaned = (title or "").strip() or "Curated playlist"
    if cleaned.startswith(PLAYLIST_SOURCE_PREFIX):
        return cleaned
    return f"{PLAYLIST_SOURCE_PREFIX}{cleaned}"


def parse_playlists(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return enabled playlist dicts from playlists.yaml."""
    playlists: list[dict[str, Any]] = []
    for entry in (doc or {}).get("playlists") or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("enabled") is False:
            continue
        playlist_id = str(entry.get("id") or entry.get("playlist_id") or "").strip()
        name = str(entry.get("name") or entry.get("title") or "").strip()
        if not playlist_id or not name:
            continue
        playlists.append(
            {
                "id": playlist_id,
                "name": name,
                "enabled": True,
                "weight": entry.get("weight"),
                "filter": entry.get("filter"),
                "section": entry.get("section"),
                "kind": entry.get("kind"),
            }
        )
    return playlists


def playlist_to_source(
    entry: dict[str, Any],
    *,
    defaults: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convert one playlist entry into a fetchable RSS source dict."""
    defaults = defaults or {}
    playlist_id = str(entry.get("id") or "").strip()
    title = str(entry.get("name") or "").strip()
    if not playlist_id:
        raise ValueError("Playlist entry has no id")
    if not title:
        raise ValueError("Playlist entry has no name")

    try:
        weight_int = int(entry.get("weight") or defaults.get("weight") or 11)
    except (TypeError, ValueError):
        weight_int = 11

    return {
        "name": playlist_source_name(title),
        "url": playlist_feed_url(playlist_id),
        "type": "rss",
        "section": str(entry.get("section") or defaults.get("section") or "media"),
        "filter": str(entry.get("filter") or defaults.get("filter") or "none"),
        "kind": str(entry.get("kind") or defaults.get("kind") or "video"),
        "weight": weight_int,
        "playlist_id": playlist_id,
    }


def expand_playlist_sources(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Expand playlists.yaml into fetchable YouTube Atom source entries."""
    defaults = dict((doc or {}).get("defaults") or {})
    return [playlist_to_source(entry, defaults=defaults) for entry in parse_playlists(doc)]


def playlist_source_names(doc: dict[str, Any] | None) -> set[str]:
    """Set of Item.source values belonging to curated Watch playlists."""
    defaults = dict((doc or {}).get("defaults") or {})
    return {
        str(playlist_to_source(entry, defaults=defaults)["name"])
        for entry in parse_playlists(doc)
    }


def merge_sources_with_playlists(
    sources_doc: dict[str, Any] | None,
    playlists_doc: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return a sources doc with curated playlist Atom feeds appended."""
    base = dict(sources_doc or {})
    existing = [
        entry for entry in (base.get("sources") or []) if isinstance(entry, dict)
    ]
    generated = expand_playlist_sources(playlists_doc)
    existing_names = {
        str(entry.get("name") or "").strip() for entry in existing if entry.get("name")
    }
    # Also skip when the same playlist_id is already wired as a raw RSS URL.
    existing_urls = {
        str(entry.get("url") or "").strip() for entry in existing if entry.get("url")
    }
    merged = list(existing)
    for entry in generated:
        name = str(entry.get("name") or "").strip()
        url = str(entry.get("url") or "").strip()
        if name and name not in existing_names and url not in existing_urls:
            merged.append(entry)
            existing_names.add(name)
            if url:
                existing_urls.add(url)
    base["sources"] = merged
    return base


def is_playlist_source(source: str | None, playlist_sources: set[str] | frozenset[str]) -> bool:
    """True when source is a curated Watch playlist feed name."""
    name = (source or "").strip()
    if not name:
        return False
    if name in playlist_sources:
        return True
    return name.startswith(PLAYLIST_SOURCE_PREFIX)
