# African Archaeology Aggregator: Build Brief

Work through the build phases in section 13 one at a time, and pause after each phase to confirm it works before continuing.

**Brand name:** Archaeology News Africa (not Unearthed). UI follows Concept B / Option B (bold, discovery-led, earthy high-contrast). Design references live in the Project store under `media/design/`.

## 1. The ambition

Build a free, fully automatic website that acts as a single daily destination for everything happening in African archaeology. It should pull together news stories, new academic research, posts from working scholars, videos and podcasts, and older archive material, then present them as one clean, browsable page that updates itself without anyone touching it.

The topic is niche, so there will be quiet news days. The site stays interesting on those days by mixing several kinds of content: fresh news, new papers, scholar posts, video, and a rotating archive section. The goal is a reliable, good-looking, low-maintenance hub that a researcher, student or enthusiast would bookmark.

This is an aggregator, not a publisher. Every item shows a headline, source, date and short snippet, then links out to the original. The site never copies full articles.

## 2. Hard constraints

- No AI. No LLMs, no generated summaries, no AI ranking. Everything is plain fetching, keyword matching and sorting. Snippets come from the source itself.
- Free to run. No paid APIs. Use only free tiers or keyless APIs. Any key needed must be free and stored as a GitHub Actions secret, never committed.
- Static output. No server and no database. A Python script generates plain HTML files, and GitHub Pages hosts them.
- Config-driven. Sources, keywords and scholars live in config files, so adding a source never requires editing code.
- Resilient. One broken source must never break the build. Skip it, log it, and carry on.
- Respectful. Link out to originals, use a descriptive User-Agent, rate-limit requests, and follow each service terms.

## 3. Architecture overview

The whole system is one pipeline that runs on a schedule:

1. Fetch from every configured source (RSS feeds and APIs).
2. Normalize every entry into one shared item format.
3. Filter by keywords (Africa and archaeology terms, with exclusions).
4. Deduplicate by canonical URL and normalized title.
5. Merge with previously stored items and apply retention rules.
6. Render static HTML pages (plus a feed of the site itself).
7. Deploy to GitHub Pages via GitHub Actions.

Because every source is converted to the same item format in step 2, steps 3 to 7 do not care where an item came from. Adding a new source later means writing one small fetcher function (or just adding a URL, for RSS).

## 4. Repository layout

```
/
  BRIEF.md
  README.md
  requirements.txt
  config/
    sources.yaml        # every RSS feed and API source, grouped by section
    keywords.yaml       # africa terms, archaeology terms, exclusions
    scholars.yaml       # Bluesky handles, Mastodon addresses, blogs
    curated.yaml        # hand-written on-this-day and site-of-the-week entries
  src/
    main.py             # entry point, accepts --sections news,research,...
    models.py           # the Item dataclass
    fetchers/
      rss.py            # generic RSS/Atom fetcher (feedparser)
      gdelt.py
      openalex.py
      crossref.py
      bluesky.py
      zenodo.py
      internet_archive.py
      guardian.py       # optional, needs a free key
    filters.py          # keyword matching
    dedupe.py
    store.py            # load/save data/items.json, retention
    render.py           # Jinja2 templates to HTML
  templates/
    base.html
    index.html
    section.html
  static/
    style.css
  data/
    items.json          # persisted items (committed back by the workflow)
  tests/
  .github/workflows/
    update.yml
```

Use only well-known libraries: feedparser, requests, PyYAML, Jinja2, python-dateutil, pytest.

## 5. The unified item format

Every fetcher returns a list of items with these fields:

- id: stable hash of the canonical URL
- title
- url: canonical link to the original
- source: human-readable name (for example, Journal of African Archaeology)
- section: news, research, field, media or archive
- published: UTC datetime (fall back to fetch time if the source gives none)
- snippet: short plain-text excerpt supplied by the source, trimmed to about 280 characters with HTML stripped
- thumbnail: optional image URL supplied by the source (hotlink only, never download or rehost)
- kind: article, paper, post, video, podcast or book

## 6. Sections and sources

Each source in `sources.yaml` has a name, url or query, type (rss or a named API), section, and a filter mode (see section 7). For RSS sources whose feed URL is not given below, find the official feed on the site, test that it returns entries, and drop it if it does not.

### 6.1 Latest News (refresh hourly)

- General archaeology outlets: Archaeology News Network, HeritageDaily, Past Horizons, Archaeology Magazine, Live Science archaeology, Smithsonian archaeology. These need the africa and archaeology filter.
- Africa-focused outlets: Ahram Online (Egypt heritage), Sudan Tribune, and similar regional papers. Use the archaeology only filter where the outlet is clearly African.
- Google News search feeds, built from this pattern, with several queries (archaeology plus Egypt, Nubia, Sudan, Ethiopia, and so on): `https://news.google.com/rss/search?q=QUERY`
- GDELT DOC 2.0 (free, no key): `https://api.gdeltproject.org/api/v2/doc/doc?query=QUERY&mode=artlist&format=json&timespan=1d&maxrecords=75`. Respect its limit of one request every 5 seconds.
- The Guardian Open Platform (optional, free key via GitHub secret) filtered to archaeology.
- University and museum press release feeds, and EurekAlert.

### 6.2 New Research (refresh daily)

- OpenAlex API (free, no key): `https://api.openalex.org/works` with a search query, a from_publication_date filter, and sort by publication date descending. Add a mailto parameter with a contact email.
- Crossref API (free): `https://api.crossref.org/works` with a query, from-pub-date filter and sort by published descending. Add a mailto parameter.
- Journal RSS or table-of-contents feeds: Journal of African Archaeology, Azania, African Archaeological Review, Antiquity, Journal of Field Archaeology, Journal of Archaeological Science: Reports. Locate and verify each feed.
- DOAJ and AJOL (African Journals Online) for open-access and African-published journals.
- Zenodo records API (sort by most recent) and SocArXiv/OSF preprints.
- Show kind as paper, and link to the DOI or landing page. Do not rehost PDFs.

### 6.3 From the Field: scholars (refresh every few hours)

- Bluesky: for each handle in `scholars.yaml`, call the public author-feed endpoint: `https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=HANDLE&limit=30`. No login needed for public posts. Build post links as `https://bsky.app/profile/HANDLE/post/RKEY`. Verify this endpoint works before relying on it.
- Mastodon: add `.rss` to a public profile URL and parse it with the generic RSS fetcher.
- Blogs and Substacks: `scholars.yaml` can also list RSS URLs.
- Each scholar entry has a per-person setting: filter on archaeology keywords (for people who post about many topics) or show everything.
- Display snippet text truncated, always attributed with name and handle, always linking to the original post.
- Do not use X/Twitter. Its API has no free read access and scraping breaks its terms.

### 6.4 Watch & Listen (refresh every few hours)

- YouTube channel feeds (museums, universities, excavation projects, lecture series): `https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID`
- Archaeology podcast RSS feeds.
- Show video thumbnails (hotlinked), titles and channel names. Link to YouTube rather than embedding autoplay players.

### 6.5 From the Archive (refresh daily)

- Internet Archive advanced search API: `https://archive.org/advancedsearch.php` with an `output=json` parameter, querying out-of-copyright books and expedition reports on African archaeology.
- Wikipedia/Wikimedia Commons (free APIs): pull the summary and a freely licensed image for the Site of the Week, with attribution and license shown.
- Optional: Europeana and museum open-data APIs for African artifact collections.
- Archive items are older, so they use a rotating selection rather than newest-first.

### 6.6 Curated features (hand-written, auto-rotated)

`curated.yaml` holds two lists the script rotates through automatically by date (for example, by day of year), so the site always has something fresh even when nobody edits it:

- On this day: entries with a month, day, short text, and a link (for example, famous discoveries).
- Site of the week: a site name, country, short description, link and image credit.

## 7. Filtering rules (keywords.yaml)

- Three lists: africa terms (Africa, African, Egypt, Egyptian, Nubia, Nubian, Sudan, Ethiopia, Kenya, Tanzania, Zimbabwe, Mali, Sahara, Sahel, Nile, Great Zimbabwe, Meroe, Aksum, Timbuktu, Olduvai, Swahili, and country names across the continent), archaeology terms (archaeology, archaeological, excavation, artifact, tomb, burial, fossil, hominin, rock art, ancient, prehistoric, stone age, heritage site, and similar), and exclusions (terms that signal irrelevant matches, such as football, election, and stock market).
- Match whole words only, case-insensitive, using word-boundary matching, so that Mali does not match Somalia and Chad does not match chaddar. Be aware that some terms are ambiguous (Georgia, Guinea pig, Niger as a name part, Chad as a first name). Require supporting context for those, or leave them out.
- Check both title and snippet.
- Filter modes per source:
  - none: keep everything (tightly focused sources).
  - archaeology_only: must match an archaeology term (Africa-specific sources).
  - africa_and_archaeology: must match at least one term from each list (general sources).
- Drop any item matching an exclusion term.
- Log how many items each source contributed and how many each filter removed, so tuning is easy.

## 8. Processing details

- Canonical URLs: strip tracking parameters (utm_*, fbclid, and similar) and fragments, lowercase the host.
- Dedupe by canonical URL first, then by normalized title (lowercase, punctuation removed). Keep the item from the more authoritative or earlier source.
- Dates: parse feed dates into UTC. If missing or in the future, use fetch time.
- Snippets: strip HTML, collapse whitespace, truncate on a word boundary.
- Sorting: newest first within each section, except Archive, which rotates.

## 9. Persistence and retention

- Save all kept items to `data/items.json` on every run, then merge new items with the stored ones. This means items stay on the site after they fall out of a feed.
- Retention: news and field items for 90 days, media for 180 days, research for 365 days, archive items indefinitely.
- The workflow commits updated `data/items.json` back to the repo only when it changed. Use a concurrency group so two runs never commit at once.

## 10. Site design

- Clean, fast, readable, mobile-first. Plain HTML and CSS. At most a small amount of vanilla JavaScript for a client-side keyword search box and section filter. The site must still work fully without JavaScript.
- Light and dark modes via `prefers-color-scheme`. Accessible: semantic HTML, good contrast, visible focus states, alt text where images are used.
- Home page: a short intro, then a block for each section showing the latest items (for example, 8 to 10 each), with a See all link to a full section page. Include the On this day and Site of the week features near the top.
- Each item card: title (link), source, date, kind icon or label, snippet, optional thumbnail.
- Footer: a last-updated timestamp, a list of sources, a short about note, and a contact email for removal requests.
- Also generate `feed.xml`, an RSS feed of the latest items across the whole site, so people can subscribe.

**Brand / UI (Concept B, renamed):** Archaeology News Africa. Bold, dynamic, discovery-led. Earthy high-contrast palette (Earth `#1E1A17`, Bone `#E1E0DA`, Ochre `#C58A2B`, Terracotta `#9F4D2E`, Olive `#6B7452`, Rust `#8C3B2A`). Display headlines in a bold condensed all-caps sans (Bebas Neue or equivalent). Body: clean modern sans (Manrope preferred over Inter). Labels/dates: IBM Plex Mono. Motifs: strata/discovery lines, subtle dot grid. Dark header; featured discovery hero; Latest Discoveries grid; newsletter-style Discovery Brief block. See Project store `media/design/` for the Option B / Concept B boards.

## 11. Automation (GitHub Actions)

One workflow file (`update.yml`) with several cron triggers plus manual dispatch, running `src/main.py` with a sections argument:

- Hourly: news
- Every 3 hours: field and media
- Daily: research and archive, plus curated rotation

Each run: check out, set up Python, install requirements, run the script, commit `data/items.json` if changed, then build and deploy to GitHub Pages using the official Pages actions. Pass any API keys as repository secrets. Use a concurrency group.

## 12. Error handling and politeness

- Wrap every source fetch in try/except with a 15 to 20 second timeout and one or two retries with backoff.
- On failure, log the source name and error, skip it, and continue. The build only fails if zero sources succeed.
- Send a descriptive User-Agent with a contact URL or email.
- Respect rate limits (GDELT: one request per 5 seconds). Add a small delay between requests to the same host.
- Write a run summary at the end: sources attempted, sources failed, items fetched, kept, new.

## 13. Build phases

Complete one phase at a time, run it, show the results, and wait for approval before the next.

1. Skeleton: repo layout, requirements, Item model, config loading, README.
2. Generic RSS pipeline: RSS fetcher, filters, dedupe, a handful of news feeds, and unit tests for filtering and dedupe. Print results to the console.
3. Rendering: Jinja2 templates and CSS, generate `index.html` from the stored items, preview locally.
4. Persistence: `items.json` merge and retention.
5. API fetchers: GDELT, OpenAlex, Crossref, Zenodo, Internet Archive, one at a time, each tested alone.
6. Scholars and media: Bluesky, Mastodon, blogs, YouTube channels, podcasts.
7. Curated features and `feed.xml`: rotation logic, On this day, Site of the week, the site RSS feed.
8. Automation: GitHub Actions workflow with schedules, secrets, commit-back and Pages deploy.
9. Polish: search box, dark mode, accessibility pass, README with instructions for adding sources and scholars.

## 14. Legal and ethical notes

- Show only headline, source, date and a short snippet supplied by the source. Never reproduce full articles, and never rehost images or PDFs. Link out.
- Check the terms of each API and source, especially for any commercial use or ads later.
- Scholars: list only people who post publicly about their work, attribute clearly, and provide a simple way to request removal.
- Do not scrape sites that forbid it, and do not scrape X/Twitter or Instagram.

## 15. Acceptance criteria

- Running the script locally produces a working site in an output folder.
- Adding a new RSS source requires editing only `sources.yaml`.
- A deliberately broken feed URL does not break the build.
- Keyword filtering is whole-word and has unit tests (for example, Mali matches, Somalia does not).
- No AI or paid services anywhere in the code.
- The workflow updates and deploys the site on schedule with no manual steps.
- The page works with JavaScript disabled and looks good on a phone.
