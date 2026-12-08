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
- Dark header, featured discovery hero (real thumbnail when a feed provides one), curated On this day / Site of the week, Latest Discoveries grid, Discovery Brief footer band
- Light / dark via `prefers-color-scheme`; client-side keyword search + section filter (vanilla JS); site remains fully usable with JavaScript disabled

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional environment variables:

- `CONTACT_EMAIL` — polite contact for OpenAlex/Crossref mailto **and** the footer removal-request address (placeholder default if unset)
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

## How to propose / add a source

Edit only `config/sources.yaml` (no AI, no paid APIs, free RSS or keyless APIs only). Verify the feed returns XML before opening a PR. Prefer dig / fossil / excavation / artefact queries over soft “heritage” wording. Near East–only channels need hard Africa co-match (`africa_and_archaeology`) or should not be added.

### Tracked archaeological / historical places

Add places to `config/heritage_sites.yaml`. Each enabled site expands automatically into a dig-focused Google News RSS query (`Google News site · …`) at pipeline runtime. Optional `extra_queries` cover museum and journal link-out searches. Queries must never use soft “heritage” / tourism wording — site proper names + archaeology/excavation/fossil terms only. On this day, Site of the week, calendar, and hero rotation stay fully automatic.

### Tracked Sub-Saharan artefacts

Add or edit objects in `config/artefacts.yaml` (catalog of 100 curated SSA artefacts + dig/museum query clusters). Clusters expand automatically into `Google News artefact · …` feeds; `extra_queries` cover repatriation and museum find searches. Keep filters tight — artefact/museum/excavation terms only, never soft “heritage” wording.

### Homepage Watch playlists

Add curated YouTube playlist IDs to `config/playlists.yaml`. Each enabled playlist is fetched via the free Atom feed (`feeds/videos.xml?playlist_id=…`) during Update and deploy. The homepage Watch rail shuffles among playlist items on each rebuild (~hourly) and scrolls horizontally. Prefer lecture / dig films; keep `filter: none` so curated titles are not dropped by keyword matching.

Each entry needs:

| Field | Notes |
| --- | --- |
| `name` | Human-readable label shown on cards and in the footer |
| `type` | `rss`, `gdelt`, `openalex`, `crossref`, `zenodo`, `internet_archive`, `guardian`, … |
| `section` | `news`, `research`, `field`, `media`, or `archive` |
| `filter` | `none`, `archaeology_only`, or `africa_and_archaeology` |
| `kind` | `article`, `paper`, `post`, `video`, `podcast`, or `book` |
| `url` or `query` | Feed URL for RSS; search query for APIs |
| `weight` | Optional integer; higher wins dedupe ties and soft homepage preference (primary science / museums ~10–12) |
| `exclusions` | Optional per-source junk phrases on top of `keywords.yaml` (e.g. Ancient Origins: Atlantis) |

Example RSS news source:

```yaml
  - name: Example Dig Desk
    url: https://example.org/archaeology/rss
    type: rss
    section: news
    filter: africa_and_archaeology
    kind: article
    weight: 8
```

Tune keyword lists in `config/keywords.yaml` if a new source over- or under-matches. Bare “heritage” alone never publishes. Do not edit Python for ordinary RSS additions.

## How to add a scholar

Edit only `config/scholars.yaml`. Supported platforms:

- Bluesky: set `bluesky: handle.bsky.social`
- Mastodon: set `mastodon:` to a public profile URL or `user@instance`
- Blog / Substack: set `blog_rss:` to an RSS/Atom URL

Per-person `filter` uses the same modes as sources (`none`, `archaeology_only`, `africa_and_archaeology`). List only people who post publicly about their work.

```yaml
  - name: Example Scholar
    bluesky: example.bsky.social
    filter: archaeology_only
```

## Enable GitHub Pages (required once)

Until Pages is set to **GitHub Actions**, the deploy job will fail even though fetch/render/commit can succeed.

1. Open the repository on GitHub: `leecee056-bot/Africa-archaeology-news-site-`
2. Go to **Settings** → **Pages**
3. Under **Build and deployment** → **Source**, choose **GitHub Actions**
4. Optional: confirm **Settings** → **Environments** → **github-pages** has no unexpected required reviewer
5. Trigger **Actions** → **Update and deploy** → **Run workflow**
6. When green, open the site URL from the deploy job / environment (typically `https://leecee056-bot.github.io/Africa-archaeology-news-site-/`)

### Optional secrets and variables

Settings → Secrets and variables → Actions:

- Secret `GUARDIAN_API_KEY` — enables The Guardian source
- Variable or secret `CONTACT_EMAIL` — polite API mailto + footer contact / removal-request address

The scheduled workflow architecture (hourly news+media; every 3 hours field+media+research; daily research+archive; concurrency group; commit-back of `data/items.json`) is unchanged. If schedules look idle on a private or newly forked repo, GitHub only runs `schedule` on the default branch of public repos with Actions enabled — use **Actions → Update and deploy → Run workflow** (`workflow_dispatch`) and confirm `contents: write` / Pages permissions on the workflow.

## Removal requests

Scholars and outlets can ask to be removed. Use the footer contact address (set `CONTACT_EMAIL` to a monitored inbox; until then it is a placeholder). Removal means deleting or commenting out the matching row in `config/sources.yaml` or `config/scholars.yaml` and redeploying.

## Footer

Every generated page includes:

- Last-updated timestamp (UTC)
- Short about note
- Configured sources / scholars list
- Contact email placeholder for removal requests
- RSS link (`feed.xml`)

## License / attribution

Aggregator only: headlines, sources, dates and source-supplied snippets with outbound links. Thumbnails are hotlinked when a feed supplies them (never downloaded or rehosted). Curated On this day / Site of the week notes are short hand-written pointers with links. See `BRIEF.md` for legal and ethical notes.
