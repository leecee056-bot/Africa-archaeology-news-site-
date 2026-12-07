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

UI follows Concept B / Option B: bold, discovery-led, earthy high-contrast. Planned palette includes Earth, Bone, Ochre, Terracotta, Olive and Rust; display type Bebas Neue; body Manrope; labels IBM Plex Mono. Full design notes live in the Project store (`internal/design-concept-b.md` and `media/design/`). CSS is not part of Phase 2.

## Phase 2 — Generic RSS pipeline (current)

This repository currently implements **Phase 2** from `BRIEF.md` section 13:

- Real RSS/Atom fetcher (`src/fetchers/rss.py`) with timeout, retries/backoff and a descriptive User-Agent
- Whole-word keyword filters (`src/filters.py`) with modes `none`, `archaeology_only`, `africa_and_archaeology`
- URL/title dedupe (`src/dedupe.py`)
- A handful of verified news feeds in `config/sources.yaml`
- `python -m src.main --sections news` fetches, filters, dedupes and prints a console summary
- Unit tests for filters, dedupe and broken-feed resilience

HTML rendering, `items.json` merge/retention, API fetchers and GitHub Actions land in later phases.

### Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run the Phase 2 RSS pipeline

```bash
python -m src.main --sections news
```

### Tests

```bash
pytest
```

## Later phases

Phases 3–9 follow `BRIEF.md` section 13 (Jinja2/CSS rendering, persistence, API fetchers, scholars/media, curated features + site feed, GitHub Actions + Pages deploy, polish). Build one phase at a time and pause for approval before the next.

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. See `BRIEF.md` for legal and ethical notes.
