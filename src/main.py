"""Entry point for Archaeology News Africa (Phase 9 polish)."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from src.config import load_all_configs
from src.curated import select_curated_features
from src.dedupe import dedupe_items
from src.feed import DEFAULT_SITE_LINK
from src.fetchers.bluesky import fetch_bluesky
from src.fetchers.common import FetchError
from src.fetchers.crossref import fetch_crossref
from src.fetchers.gdelt import fetch_gdelt
from src.fetchers.guardian import GuardianSkipped, fetch_guardian
from src.fetchers.internet_archive import fetch_internet_archive
from src.fetchers.openalex import fetch_openalex
from src.fetchers.rss import fetch_rss
from src.fetchers.scholars import fetch_scholar_entry
from src.fetchers.zenodo import fetch_zenodo
from src.filters import (
    build_source_exclusion_overlays,
    build_source_filter_modes,
    build_source_weights,
    matches_keywords,
    merged_exclusions,
)
from src.artefacts import merge_sources_with_artefacts
from src.heritage_sites import merge_sources_with_heritage
from src.models import Item
from src.playlists import merge_sources_with_playlists, playlist_source_names
from src.render import DEFAULT_OUTPUT_DIR, collect_source_names, render_site
from src.store import update_store


VALID_SECTIONS = ("news", "research", "field", "media", "archive")
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ITEMS_PATH = REPO_ROOT / "data" / "items.json"

Fetcher = Callable[..., list[Item]]


@dataclass
class SourceStats:
    name: str
    fetched: int = 0
    kept: int = 0
    removed: int = 0
    failed: bool = False
    skipped: bool = False
    items: list[Item] | None = None

    def __post_init__(self) -> None:
        if self.items is None:
            self.items = []


def parse_sections(raw: str) -> list[str]:
    """Parse a comma-separated --sections value into a cleaned list."""
    sections = [part.strip().lower() for part in raw.split(",") if part.strip()]
    if not sections:
        raise argparse.ArgumentTypeError("Provide at least one section")
    unknown = [section for section in sections if section not in VALID_SECTIONS]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"Unknown section(s): {', '.join(unknown)}. "
            f"Valid: {', '.join(VALID_SECTIONS)}"
        )
    return sections


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )


def _fetch_source_items(entry: dict[str, Any]) -> list[Item]:
    """Dispatch one config entry to the matching fetcher."""
    name = str(entry.get("name") or entry.get("url") or entry.get("query") or "unknown")
    section = str(entry.get("section") or "news")
    source_type = str(entry.get("type") or "rss").lower()
    kind = str(entry.get("kind") or "article")
    url = str(entry.get("url") or "").strip()
    query = str(entry.get("query") or "").strip()

    if source_type == "rss":
        if not url:
            raise FetchError(f"Source {name!r} has no url")
        return fetch_rss(url, source=name, section=section, kind=kind)

    if source_type == "bluesky":
        handle = str(entry.get("handle") or entry.get("actor") or url).strip()
        if not handle:
            raise FetchError(f"Source {name!r} has no Bluesky handle")
        return fetch_bluesky(
            handle,
            source=name,
            section=section,
            kind=kind or "post",
            limit=int(entry.get("limit") or 30),
        )

    if source_type == "gdelt":
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_gdelt(
            query,
            source=name,
            section=section,
            kind=kind,
            timespan=str(entry.get("timespan") or "1d"),
            maxrecords=int(entry.get("maxrecords") or 75),
        )

    if source_type == "openalex":
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_openalex(
            query,
            source=name,
            section=section,
            kind=kind,
            from_publication_date=(
                str(entry["from_publication_date"])
                if entry.get("from_publication_date")
                else None
            ),
            per_page=int(entry.get("per_page") or 50),
        )

    if source_type == "crossref":
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_crossref(
            query,
            source=name,
            section=section,
            kind=kind,
            from_pub_date=(
                str(entry["from_pub_date"]) if entry.get("from_pub_date") else None
            ),
            rows=int(entry.get("rows") or 50),
        )

    if source_type == "zenodo":
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_zenodo(
            query,
            source=name,
            section=section,
            kind=kind,
            size=int(entry.get("size") or 50),
        )

    if source_type in {"internet_archive", "archive"}:
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_internet_archive(
            query,
            source=name,
            section=section,
            kind=kind,
            rows=int(entry.get("rows") or 25),
        )

    if source_type == "guardian":
        if not query:
            raise FetchError(f"Source {name!r} has no query")
        return fetch_guardian(
            query,
            source=name,
            section=section,
            kind=kind,
            page_size=int(entry.get("page_size") or 25),
        )

    raise FetchError(f"Unsupported source type {source_type!r} for {name}")


def _process_entry(
    name: str,
    filter_mode: str,
    fetched_items: list[Item],
    africa: list[str],
    archaeology: list[str],
    exclusions: list[str],
    *,
    exclusion_overlays: dict[str, list[str]] | None = None,
) -> SourceStats:
    row = SourceStats(name=name)
    row.fetched = len(fetched_items)
    kept_items: list[Item] = []
    effective = merged_exclusions(exclusions, name, exclusion_overlays)
    for item in fetched_items:
        if matches_keywords(item, africa, archaeology, effective, filter_mode):
            kept_items.append(item)
        else:
            row.removed += 1
    row.kept = len(kept_items)
    row.items = kept_items
    if row.fetched == 0:
        logging.info("Source %s returned 0 entries", name)
    return row


def _sources_doc_with_auto_feeds(configs: dict) -> dict:
    """Merge static sources.yaml with generated heritage, artefact, playlist feeds."""
    with_heritage = merge_sources_with_heritage(
        configs.get("sources") or {},
        configs.get("heritage_sites") or {},
    )
    with_artefacts = merge_sources_with_artefacts(
        with_heritage,
        configs.get("artefacts") or {},
    )
    return merge_sources_with_playlists(
        with_artefacts,
        configs.get("playlists") or {},
    )


def run_pipeline(configs: dict, sections: list[str]) -> tuple[list[SourceStats], list[Item]]:
    """Fetch, filter and dedupe configured sources for the requested sections."""
    sources_doc = _sources_doc_with_auto_feeds(configs)
    scholars_doc = configs.get("scholars") or {}
    keywords = configs.get("keywords") or {}
    africa = list(keywords.get("africa") or [])
    archaeology = list(keywords.get("archaeology") or [])
    exclusions = list(keywords.get("exclusions") or [])
    exclusion_overlays = build_source_exclusion_overlays(sources_doc, scholars_doc)
    source_weights = build_source_weights(sources_doc, scholars_doc)

    source_entries = [
        entry
        for entry in (sources_doc.get("sources") or [])
        if isinstance(entry, dict) and entry.get("section") in sections
    ]
    # Prefer higher-weight outlets earlier so even weightless dedupe paths
    # and logging see primary science / museum feeds first.
    source_entries = sorted(
        source_entries,
        key=lambda entry: (
            -int(source_weights.get(str(entry.get("name") or "").strip(), 0) or 0),
            str(entry.get("name") or ""),
        ),
    )

    stats: list[SourceStats] = []
    collected: list[Item] = []

    for entry in source_entries:
        name = str(entry.get("name") or entry.get("url") or entry.get("query") or "unknown")
        filter_mode = str(entry.get("filter") or "africa_and_archaeology")

        try:
            fetched_items = _fetch_source_items(entry)
        except GuardianSkipped as exc:
            logging.info("Source %s skipped: %s", name, exc)
            row = SourceStats(name=name, skipped=True)
            stats.append(row)
            continue
        except FetchError as exc:
            logging.warning("Source %s failed: %s", name, exc)
            row = SourceStats(name=name, failed=True)
            stats.append(row)
            continue
        except Exception as exc:  # noqa: BLE001 — never crash the run on one source
            logging.warning("Source %s failed unexpectedly: %s", name, exc)
            row = SourceStats(name=name, failed=True)
            stats.append(row)
            continue

        row = _process_entry(
            name,
            filter_mode,
            fetched_items,
            africa,
            archaeology,
            exclusions,
            exclusion_overlays=exclusion_overlays,
        )
        stats.append(row)
        collected.extend(row.items or [])

    # Field scholars live in scholars.yaml (Bluesky / Mastodon / blogs).
    if "field" in sections:
        scholar_entries = [
            entry
            for entry in (scholars_doc.get("scholars") or [])
            if isinstance(entry, dict)
        ]
        for entry in scholar_entries:
            name = str(entry.get("name") or "Scholar")
            filter_mode = str(entry.get("filter") or "archaeology_only")
            try:
                fetched_items = fetch_scholar_entry(entry)
            except FetchError as exc:
                logging.warning("Scholar %s failed: %s", name, exc)
                stats.append(SourceStats(name=name, failed=True))
                continue
            except Exception as exc:  # noqa: BLE001
                logging.warning("Scholar %s failed unexpectedly: %s", name, exc)
                stats.append(SourceStats(name=name, failed=True))
                continue

            row = _process_entry(
                name,
                filter_mode,
                fetched_items,
                africa,
                archaeology,
                exclusions,
                exclusion_overlays=exclusion_overlays,
            )
            stats.append(row)
            collected.extend(row.items or [])

    deduped = dedupe_items(collected, source_weights=source_weights)
    return stats, deduped


# Back-compat alias used by older tests / callers.
run_news_pipeline = run_pipeline


def format_summary(
    sections: list[str],
    stats: list[SourceStats],
    deduped: list[Item],
    *,
    before_dedupe_count: int,
    store_note: str | None = None,
    stored_count: int | None = None,
    output_dir: Path | None = None,
) -> str:
    """Build a clear console summary of the run."""
    attempted = len(stats)
    failed = sum(1 for row in stats if row.failed)
    skipped = sum(1 for row in stats if row.skipped)
    fetched_total = sum(row.fetched for row in stats)
    kept_total = sum(row.kept for row in stats)
    removed_total = sum(row.removed for row in stats)
    duplicates_removed = max(0, before_dedupe_count - len(deduped))

    lines = [
        "Archaeology News Africa — Phase 7 curated features + feed",
        f"Requested sections: {', '.join(sections)}",
        f"Sources attempted: {attempted} (failed: {failed}, skipped: {skipped})",
        f"Items fetched: {fetched_total}, kept after filter: {kept_total}, "
        f"removed by filter: {removed_total}, duplicates removed: {duplicates_removed}, "
        f"final fetched: {len(deduped)}",
        "",
        "Per source:",
    ]
    for row in stats:
        if row.skipped:
            status = "SKIPPED"
        elif row.failed:
            status = "FAILED"
        else:
            status = "ok"
        lines.append(
            f"  - {row.name}: fetched={row.fetched}, kept={row.kept}, "
            f"removed={row.removed} [{status}]"
        )

    lines.append("")
    lines.append(f"Items after dedupe ({len(deduped)}):")
    if not deduped:
        lines.append("  (none)")
    else:
        preview = deduped[:20]
        for item in preview:
            published = item.published.strftime("%Y-%m-%d")
            lines.append(
                f"  - [{item.section}/{item.source}] {published} | {item.title}"
            )
            lines.append(f"    {item.url}")
        if len(deduped) > len(preview):
            lines.append(f"  … {len(deduped) - len(preview)} more")

    if store_note:
        lines.append("")
        lines.append(f"Store: {store_note}")
    if stored_count is not None:
        lines.append(f"Items after merge + retention: {stored_count}")
    if output_dir is not None:
        lines.append(f"Wrote site to: {output_dir / 'index.html'}")
        lines.append(f"Wrote feed to: {output_dir / 'feed.xml'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archaeology News Africa aggregator (Phase 9 polish)"
    )
    parser.add_argument(
        "--sections",
        type=parse_sections,
        default=parse_sections("news"),
        help="Comma-separated sections to include "
        f"(default: news). Valid: {', '.join(VALID_SECTIONS)}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for generated HTML (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--items-path",
        type=Path,
        default=DEFAULT_ITEMS_PATH,
        help=f"Persisted items JSON (default: {DEFAULT_ITEMS_PATH})",
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip network fetch; merge nothing new, re-filter stored items, "
        "apply retention, and render from the store",
    )
    parser.add_argument(
        "--no-render",
        action="store_true",
        help="Fetch and persist only (no HTML output)",
    )
    args = parser.parse_args(argv)
    _configure_logging()

    configs = load_all_configs()
    stats: list[SourceStats] = []
    deduped: list[Item] = []

    if not args.skip_fetch:
        stats, deduped = run_pipeline(configs, args.sections)
        before = sum(len(row.items or []) for row in stats)
        # Skipped optional sources (e.g. Guardian without a key) do not count as failures.
        actionable = [row for row in stats if not row.skipped]
        successful = [row for row in actionable if not row.failed]
        if actionable and not successful:
            logging.error("All sources failed; store left unchanged")
            print(format_summary(args.sections, stats, deduped, before_dedupe_count=before))
            return 1
    else:
        before = 0

    # Every successful run merges fetched items (possibly empty on --skip-fetch),
    # re-applies current keyword filters to the whole store (purging stale junk),
    # applies retention, then renders from the kept set.
    keywords = configs.get("keywords") or {}
    africa = list(keywords.get("africa") or [])
    archaeology = list(keywords.get("archaeology") or [])
    exclusions = list(keywords.get("exclusions") or [])
    sources_doc = _sources_doc_with_auto_feeds(configs)
    source_modes = build_source_filter_modes(
        sources_doc,
        configs.get("scholars") or {},
    )
    exclusion_overlays = build_source_exclusion_overlays(
        sources_doc,
        configs.get("scholars") or {},
    )
    stored = update_store(
        args.items_path,
        deduped,
        africa_terms=africa,
        archaeology_terms=archaeology,
        exclusions=exclusions,
        source_modes=source_modes,
        exclusion_overlays=exclusion_overlays,
    )
    store_note = (
        f"merged {len(deduped)} fetched into {args.items_path} "
        f"(re-filtered stored items)"
        if not args.skip_fetch
        else f"re-filter + retention update of {args.items_path}"
    )

    curated = select_curated_features(configs.get("curated") or {})
    on_this_day = curated.get("on_this_day")
    site_of_the_week = curated.get("site_of_the_week")
    if on_this_day is not None:
        logging.info("On this day: %s", on_this_day.text[:80])
    if site_of_the_week is not None:
        logging.info(
            "Site of the week: %s (%s)",
            site_of_the_week.name,
            site_of_the_week.country,
        )

    output_dir: Path | None = None
    if not args.no_render:
        source_names = collect_source_names(
            sources_doc,
            configs.get("scholars") or {},
        )
        output_dir = render_site(
            stored,
            args.output_dir,
            on_this_day=on_this_day,
            site_of_the_week=site_of_the_week,
            site_link=DEFAULT_SITE_LINK,
            source_names=source_names,
            playlist_sources=playlist_source_names(configs.get("playlists") or {}),
        )

    print(
        format_summary(
            args.sections,
            stats,
            deduped,
            before_dedupe_count=before,
            store_note=store_note,
            stored_count=len(stored),
            output_dir=output_dir,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
