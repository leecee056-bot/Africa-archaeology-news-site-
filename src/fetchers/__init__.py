"""Source fetchers for Archaeology News Africa."""

from src.fetchers.bluesky import fetch_bluesky
from src.fetchers.common import FetchError
from src.fetchers.crossref import fetch_crossref
from src.fetchers.gdelt import fetch_gdelt
from src.fetchers.guardian import GuardianSkipped, fetch_guardian
from src.fetchers.internet_archive import fetch_internet_archive
from src.fetchers.openalex import fetch_openalex
from src.fetchers.rss import fetch_rss
from src.fetchers.scholars import fetch_scholar_entry, mastodon_rss_url
from src.fetchers.zenodo import fetch_zenodo

__all__ = [
    "FetchError",
    "GuardianSkipped",
    "fetch_bluesky",
    "fetch_crossref",
    "fetch_gdelt",
    "fetch_guardian",
    "fetch_internet_archive",
    "fetch_openalex",
    "fetch_rss",
    "fetch_scholar_entry",
    "fetch_zenodo",
    "mastodon_rss_url",
]
