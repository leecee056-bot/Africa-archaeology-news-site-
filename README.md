# Archaeology News Africa

A free, config-driven static aggregator for African archaeology: news, research, scholar posts, media, and archive material. Every item shows a headline, source, date and short snippet, then links out to the original. The site never copies full articles.

**Brand name:** Archaeology News Africa (not Unearthed).

**Hosting target:** static [GitHub Pages](https://pages.github.com/) (no server, no database). A Python pipeline will generate HTML; GitHub Actions will deploy it in a later phase.

## Hard constraints

- No AI — plain fetching, keyword matching and sorting only
- Free to run — free tiers or keyless APIs only
- Static output — HTML files on GitHub Pages
- Config-driven — sources, keywords and scholars live under `config/`
- Resilient and respectful — broken sources are skipped; link out; rate-limit

## Design direction (later phases)

UI follows Concept B / Option B: bold, discovery-led, earthy high-contrast. Planned palette includes Earth, Bone, Ochre, Terracotta, Olive and Rust; display type Bebas Neue; body Manrope; labels IBM Plex Mono. Full design notes live in the Project store (`internal/design-concept-b.md` and `media/design/`). CSS is not part of Phase 1.

## Phase 1 — Skeleton (current)

This repository currently implements **Phase 1 only** from `BRIEF.md` section 13:

- Repository layout matching the brief
- Pinned `requirements.txt`
- `Item` dataclass (`src/models.py`)
- Starter YAML under `config/`
- Config loading helpers (`src/config.py`)
- Minimal entry point that loads configs and prints a summary (no fetching)
- Empty `data/items.json`
- Basic tests for config load and `Item` construction

Fetcher, filter, render, store and workflow modules exist as stubs for later phases.

### Local setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run the Phase 1 entry point

```bash
python -m src.main --sections news
```

Multiple sections:

```bash
python -m src.main --sections news,research
```

### Tests

```bash
pytest
```

## Later phases

Phases 2–9 follow `BRIEF.md` section 13 (RSS pipeline, Jinja2/CSS rendering, persistence, API fetchers, scholars/media, curated features + site feed, GitHub Actions + Pages deploy, polish). Build one phase at a time and pause for approval before the next.

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. See `BRIEF.md` for legal and ethical notes.
