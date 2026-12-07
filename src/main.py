"""Entry point for Archaeology News Africa (Phase 3: fetch + render)."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from src.config import load_all_configs
from src.dedupe import dedupe_items
from src.fetchers.rss import FetchError, fetch_rss
from src.filters import matches_keywords
from src.models import Item
from src.render import DEFAULT_OUTPUT_DIR, render_site
from src.store import load_items


VALID_SECTIONS = ("news", "research", "field", "media", "archive")
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ITEMS_PATH = REPO_ROOT / "data" / "items.json"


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
            logging.info("Skipping non-RSS source (later phase): %s (%s)", name, source_type)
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
            logging.info("Source %s returned 0 entries", name)
        stats.append(row)
        collected.extend(kept_items)

    deduped = dedupe_items(collected)
    return stats, deduped


def items_for_render(fetched: list[Item], items_path: Path) -> tuple[list[Item], str]:
    """Prefer non-empty persisted items; otherwise use freshly fetched items.

    Full merge/retention is Phase 4 — Phase 3 only needs a render input list.
    """
    stored = load_items(items_path)
    if stored:
        return stored, f"loaded {len(stored)} item(s) from {items_path}"
    return fetched, f"data store empty/missing; using {len(fetched)} freshly fetched item(s)"


def format_summary(
    sections: list[str],
    stats: list[SourceStats],
    deduped: list[Item],
    *,
    before_dedupe_count: int,
    render_note: str | None = None,
    output_dir: Path | None = None,
) -> str:
    """Build a clear console summary of the run."""
    attempted = len(stats)
    failed = sum(1 for row in stats if row.failed)
    fetched_total = sum(row.fetched for row in stats)
    kept_total = sum(row.kept for row in stats)
    removed_total = sum(row.removed for row in stats)
    duplicates_removed = max(0, before_dedupe_count - len(deduped))

    lines = [
        "Archaeology News Africa — Phase 3 fetch + render",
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
        preview = deduped[:20]
        for item in preview:
            published = item.published.strftime("%Y-%m-%d")
            lines.append(
                f"  - [{item.section}/{item.source}] {published} | {item.title}"
            )
            lines.append(f"    {item.url}")
        if len(deduped) > len(preview):
            lines.append(f"  … {len(deduped) - len(preview)} more")

    if render_note:
        lines.append("")
        lines.append(f"Render input: {render_note}")
    if output_dir is not None:
        lines.append(f"Wrote site to: {output_dir / 'index.html'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archaeology News Africa aggregator (Phase 3: fetch + render)"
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
        help="Skip network fetch and render from --items-path only "
        "(falls back to empty site if the store is empty)",
    )
    parser.add_argument(
        "--no-render",
        action="store_true",
        help="Fetch and print summary only (Phase 2-style console output)",
    )
    args = parser.parse_args(argv)
    _configure_logging()

    configs = load_all_configs()
    stats: list[SourceStats] = []
    deduped: list[Item] = []

    if not args.skip_fetch:
        stats, deduped = run_news_pipeline(configs, args.sections)
        before = sum(len(row.items or []) for row in stats)
        successful = [row for row in stats if not row.failed]
        if stats and not successful:
            logging.error("All sources failed; nothing to report")
            print(format_summary(args.sections, stats, deduped, before_dedupe_count=before))
            return 1
    else:
        before = 0

    render_items, render_note = items_for_render(deduped, args.items_path)
    output_dir: Path | None = None
    if not args.no_render:
        output_dir = render_site(render_items, args.output_dir)

    print(
        format_summary(
            args.sections,
            stats,
            deduped,
            before_dedupe_count=before,
            render_note=render_note,
            output_dir=output_dir,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
