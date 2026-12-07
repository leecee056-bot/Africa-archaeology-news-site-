# Archaeology News Africa

A free, config-driven static aggregator for African archaeology: news, research, scholar posts, media, and archive material. Every item shows a headline, source, date and short snippet, then links out to the original. The site never copies full articles.

**Brand name:** Archaeology News Africa (not Unearthed).

**Hosting target:** static [GitHub Pages](https://pages.github.com/) (no server, no database). The Python pipeline writes HTML into `output/`; GitHub Actions deploys that folder via the official Pages artifact actions.

## Hard constraints

- No AI — plain fetching, keyword matching and sorting only
- Free to run — free tiers or keyless APIs only
- Static output — HTML files on GitHub Pages
- Config-driven — sources, keywords, scholars and curated features live under `config/`
- Resilient and respectful — broken sources are skipped; link out; rate-limit

## Design (Concept B)

Bold, discovery-led, earthy high-contrast UI:

- Palette: Earth `#1E1A17`, Bone `#E1E0DA`, Ochre `#C58A2B`, Terracotta `#9F4D2E`, Olive `#6B7452`, Rust `#8C3B2A`
- Display: Bebas Neue · Body: Manrope · Labels: IBM Plex Mono
- Dark header, featured discovery hero, curated On this day / Site of the week, Latest Discoveries grid, Discovery Brief footer band

## Phase 8 — Automation (current)

This repository currently implements **Phase 8** from `BRIEF.md` section 13:

- `.github/workflows/update.yml` with schedule + `workflow_dispatch`
- Hourly `news`; every 3 hours `field,media`; daily `research,archive` (curated rotation runs on every render)
- Concurrency group so two runs never commit or deploy at once
- Commits `data/items.json` back only when it changed (github-actions[bot])
- Builds `output/` and deploys it to GitHub Pages (`upload-pages-artifact` + `deploy-pages`)

### Enable GitHub Pages (required once)

Lee has not turned Pages on yet. Until this is done, the deploy job will fail even though the fetch/render/commit steps can succeed.

1. Open the repository on GitHub: `leecee056-bot/Africa-archaeology-news-site-`
2. Go to **Settings** → **Pages** (left sidebar under “Code and automation”)
3. Under **Build and deployment** → **Source**, choose **GitHub Actions** (not “Deploy from a branch”)
4. Save if prompted. GitHub may create a `github-pages` environment automatically on the first successful deploy
5. Optional: open **Settings** → **Environments** → **github-pages** and confirm there is no unexpected required reviewer blocking deploys
6. Trigger a manual run: **Actions** → **Update and deploy** → **Run workflow** (use the default sections, or leave blank for all)
7. When the workflow is green, open the site URL from the workflow’s deploy job / environment (typically `https://leecee056-bot.github.io/Africa-archaeology-news-site-/`)

Optional secrets / variables (Settings → Secrets and variables → Actions):

- Secret `GUARDIAN_API_KEY` — enables The Guardian source; omitted cleanly when unset
- Variable or secret `CONTACT_EMAIL` — polite contact for OpenAlex/Crossref mailto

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

Open `output/index.html` in a browser. Subscribe via `output/feed.xml`. Useful flags:

```bash
python -m src.main --sections field,media --output-dir output
python -m src.main --skip-fetch --items-path data/items.json   # retention + render store only
python -m src.main --sections field,media --no-render         # fetch + persist, no HTML
```

`output/` is gitignored; Pages serves the uploaded artifact from that directory, not a committed branch folder.

### Tests

```bash
pytest
```

## Later phases

Phase 9 (polish: search box a11y, dark mode pass, README source/scholar how-to) follows `BRIEF.md` section 13.

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. Curated On this day / Site of the week notes are short hand-written pointers with links. See `BRIEF.md` for legal and ethical notes.
