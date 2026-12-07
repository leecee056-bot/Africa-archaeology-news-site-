"""Entry point for Archaeology News Africa (Phase 2: RSS pipeline)."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass

from src.config import load_all_configs
from src.dedupe import dedupe_items
from src.fetchers.rss import FetchError, fetch_rss
from src.filters import matches_keywords
from src.models import Item


VALID_SECTIONS = ("news", "research", "field", "media", "archive")


@dataclass
class SourceStats:
    name: str
    fetched: int = 0
    kept: int = 0
    removed: int = 0
    failed: bool = False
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


def run_news_pipeline(configs: dict, sections: list[str]) -> tuple[list[SourceStats], list[Item]]:
    """Fetch, filter and dedupe RSS sources for the requested sections."""
    sources_doc = configs.get("sources") or {}
    keywords = configs.get("keywords") or {}
    africa = list(keywords.get("africa") or [])
    archaeology = list(keywords.get("archaeology") or [])
    exclusions = list(keywords.get("exclusions") or [])

    source_entries = [
        entry
        for entry in (sources_doc.get("sources") or [])
        if isinstance(entry, dict) and entry.get("section") in sections
    ]

    stats: list[SourceStats] = []
    collected: list[Item] = []

    for entry in source_entries:
        name = str(entry.get("name") or entry.get("url") or "unknown")
        url = str(entry.get("url") or "").strip()
        section = str(entry.get("section") or "news")
        source_type = str(entry.get("type") or "rss").lower()
        filter_mode = str(entry.get("filter") or "africa_and_archaeology")
        kind = str(entry.get("kind") or "article")
        row = SourceStats(name=name)

        if source_type != "rss":
            logging.info("Skipping non-RSS source in Phase 2: %s (%s)", name, source_type)
            row.failed = True
            stats.append(row)
            continue
        if not url:
            logging.warning("Source %s has no url; skipping", name)
            row.failed = True
            stats.append(row)
            continue

        try:
            fetched_items = fetch_rss(url, source=name, section=section, kind=kind)
        except FetchError as exc:
            logging.warning("Source %s failed: %s", name, exc)
            row.failed = True
            stats.append(row)
            continue
        except Exception as exc:  # noqa: BLE001 — never crash the run on one source
            logging.warning("Source %s failed unexpectedly: %s", name, exc)
            row.failed = True
            stats.append(row)
            continue

        row.fetched = len(fetched_items)
        kept_items: list[Item] = []
        for item in fetched_items:
            if matches_keywords(item, africa, archaeology, exclusions, filter_mode):
                kept_items.append(item)
            else:
                row.removed += 1
        row.kept = len(kept_items)
        row.items = kept_items
        if row.fetched == 0:
            # Distinguish "feed returned nothing" from total failure; still OK for run.
            logging.info("Source %s returned 0 entries", name)
        stats.append(row)
        collected.extend(kept_items)

    deduped = dedupe_items(collected)
    return stats, deduped


def format_summary(
    sections: list[str],
    stats: list[SourceStats],
    deduped: list[Item],
    *,
    before_dedupe_count: int,
) -> str:
    """Build a clear console summary of the RSS run."""
    attempted = len(stats)
    failed = sum(1 for row in stats if row.failed)
    fetched_total = sum(row.fetched for row in stats)
    kept_total = sum(row.kept for row in stats)
    removed_total = sum(row.removed for row in stats)
    duplicates_removed = max(0, before_dedupe_count - len(deduped))

    lines = [
        "Archaeology News Africa — Phase 2 RSS pipeline",
        f"Requested sections: {', '.join(sections)}",
        f"Sources attempted: {attempted} (failed/skipped: {failed})",
        f"Items fetched: {fetched_total}, kept after filter: {kept_total}, "
        f"removed by filter: {removed_total}, duplicates removed: {duplicates_removed}, "
        f"final: {len(deduped)}",
        "",
        "Per source:",
    ]
    for row in stats:
        status = "FAILED" if row.failed else "ok"
        lines.append(
            f"  - {row.name}: fetched={row.fetched}, kept={row.kept}, "
            f"removed={row.removed} [{status}]"
        )

    lines.append("")
    lines.append(f"Items after dedupe ({len(deduped)}):")
    if not deduped:
        lines.append("  (none)")
    else:
        # Cap console noise while still showing a useful sample.
        preview = deduped[:40]
        for item in preview:
            published = item.published.strftime("%Y-%m-%d")
            lines.append(
                f"  - [{item.section}/{item.source}] {published} | {item.title}"
            )
            lines.append(f"    {item.url}")
        if len(deduped) > len(preview):
            lines.append(f"  … {len(deduped) - len(preview)} more")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archaeology News Africa aggregator (Phase 2: RSS pipeline)"
    )
    parser.add_argument(
        "--sections",
        type=parse_sections,
        default=parse_sections("news"),
        help="Comma-separated sections to include "
        f"(default: news). Valid: {', '.join(VALID_SECTIONS)}",
    )
    args = parser.parse_args(argv)
    _configure_logging()

    configs = load_all_configs()

    if "news" in args.sections or any(
        s in args.sections for s in VALID_SECTIONS
    ):
        stats, deduped = run_news_pipeline(configs, args.sections)
        before = sum(len(row.items or []) for row in stats)
        print(format_summary(args.sections, stats, deduped, before_dedupe_count=before))

        successful = [row for row in stats if not row.failed]
        # Build fails only if every configured source failed hard.
        if stats and not successful:
            logging.error("All sources failed; nothing to report")
            return 1
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
