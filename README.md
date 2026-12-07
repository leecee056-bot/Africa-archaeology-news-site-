# Archaeology News Africa

A free, config-driven static aggregator for African archaeology: news, research, scholar posts, media, and archive material. Every item shows a headline, source, date and short snippet, then links out to the original. The site never copies full articles.

**Brand name:** Archaeology News Africa (not Unearthed).

**Hosting target:** static [GitHub Pages](https://pages.github.com/) (no server, no database). A Python pipeline generates HTML into `output/`; GitHub Actions will deploy it in a later phase.

## Hard constraints

- No AI — plain fetching, keyword matching and sorting only
- Free to run — free tiers or keyless APIs only
- Static output — HTML files on GitHub Pages
- Config-driven — sources, keywords and scholars live under `config/`
- Resilient and respectful — broken sources are skipped; link out; rate-limit

## Design (Concept B)

Bold, discovery-led, earthy high-contrast UI:

- Palette: Earth `#1E1A17`, Bone `#E1E0DA`, Ochre `#C58A2B`, Terracotta `#9F4D2E`, Olive `#6B7452`, Rust `#8C3B2A`
- Display: Bebas Neue · Body: Manrope · Labels: IBM Plex Mono
- Dark header, featured discovery hero, Latest Discoveries grid, Discovery Brief footer band

## Phase 4 — Persistence (current)

This repository currently implements **Phase 4** from `BRIEF.md` section 13:

- `src/store.py` loads and saves `data/items.json`, merges by id / canonical URL, and applies retention (news/field 90d, media 180d, research 365d, archive indefinite)
- Every successful `python -m src.main` run merges fetched items into the store, then renders from the merged set
- Jinja2 + Concept B CSS from Phase 3; RSS pipeline from Phase 2

### Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Fetch, persist and render

```bash
python -m src.main --sections news
```

Open `output/index.html` in a browser. Useful flags:

```bash
python -m src.main --sections news --output-dir output
python -m src.main --skip-fetch --items-path data/items.json   # retention + render store only
python -m src.main --sections news --no-render                # fetch + persist, no HTML
```

### Tests

```bash
pytest
```

## Later phases

Phases 5–9 follow `BRIEF.md` section 13 (API fetchers, scholars/media, curated features + site feed, GitHub Actions + Pages deploy, polish).

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. See `BRIEF.md` for legal and ethical notes.
