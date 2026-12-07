"""Entry point for Archaeology News Africa (Phase 1: config summary only)."""

from __future__ import annotations

import argparse
import sys

from src.config import load_all_configs


VALID_SECTIONS = ("news", "research", "field", "media", "archive")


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


def summarize_configs(configs: dict, sections: list[str]) -> str:
    """Build a short human-readable summary of loaded configs."""
    sources = configs.get("sources") or {}
    keywords = configs.get("keywords") or {}
    scholars = configs.get("scholars") or {}
    curated = configs.get("curated") or {}

    source_entries = sources.get("sources") or []
    matched_sources = [
        entry
        for entry in source_entries
        if isinstance(entry, dict) and entry.get("section") in sections
    ]

    lines = [
        "Archaeology News Africa — Phase 1 skeleton",
        f"Requested sections: {', '.join(sections)}",
        f"Sources configured: {len(source_entries)} "
        f"({len(matched_sources)} match requested sections)",
        f"Keyword lists: africa={len(keywords.get('africa') or [])}, "
        f"archaeology={len(keywords.get('archaeology') or [])}, "
        f"exclusions={len(keywords.get('exclusions') or [])}",
        f"Scholars configured: {len(scholars.get('scholars') or [])}",
        f"Curated on-this-day: {len(curated.get('on_this_day') or [])}, "
        f"site-of-the-week: {len(curated.get('site_of_the_week') or [])}",
        "Fetching is not enabled in Phase 1.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archaeology News Africa aggregator (Phase 1: config load only)"
    )
    parser.add_argument(
        "--sections",
        type=parse_sections,
        default=parse_sections("news"),
        help="Comma-separated sections to include "
        f"(default: news). Valid: {', '.join(VALID_SECTIONS)}",
    )
    args = parser.parse_args(argv)

    configs = load_all_configs()
    print(summarize_configs(configs, args.sections))
    return 0


if __name__ == "__main__":
    sys.exit(main())
