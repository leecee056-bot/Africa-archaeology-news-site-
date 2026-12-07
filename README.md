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

## Phase 6 — Scholars and media (current)

This repository currently implements **Phase 6** from `BRIEF.md` section 13:

- Field scholars from `config/scholars.yaml` (Bluesky public author-feed API, Mastodon profile `.rss`, blog/Substack RSS)
- Per-scholar filter mode (`none` / `archaeology_only` / `africa_and_archaeology`)
- Watch & Listen media from YouTube channel feeds and archaeology podcast RSS in `config/sources.yaml`
- Video thumbnails hotlinked; items link out (no autoplay embeds)
- Persistence + Jinja2 rendering from Phases 3–4; RSS + API fetchers from Phases 2 and 5

### Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional env:

- `CONTACT_EMAIL` — polite contact for OpenAlex/Crossref mailto (default placeholder)
- `GUARDIAN_API_KEY` — enables The Guardian source; skipped cleanly when unset

### Fetch, persist and render

```bash
python -m src.main --sections news,research,field,media,archive
```

Open `output/index.html` in a browser. Useful flags:

```bash
python -m src.main --sections field,media --output-dir output
python -m src.main --skip-fetch --items-path data/items.json   # retention + render store only
python -m src.main --sections field,media --no-render         # fetch + persist, no HTML
```

### Tests

```bash
pytest
```

## Later phases

Phases 7–9 follow `BRIEF.md` section 13 (curated features + site feed, GitHub Actions + Pages deploy, polish).

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. See `BRIEF.md` for legal and ethical notes.
