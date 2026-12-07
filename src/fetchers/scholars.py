"""Helpers for Field-section scholar sources (Bluesky, Mastodon, blogs)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from src.fetchers.bluesky import fetch_bluesky
from src.fetchers.common import FetchError
from src.fetchers.rss import fetch_rss
from src.models import Item

logger = logging.getLogger(__name__)


def mastodon_rss_url(value: str) -> str:
    """Normalize a Mastodon profile address into a public ``.rss`` feed URL.

    Accepts:
    - ``https://instance/@user`` / ``https://instance/@user.rss``
    - ``@user@instance`` / ``user@instance``
    """
    raw = (value or "").strip()
    if not raw:
        raise FetchError("Mastodon address is empty")

    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        if not parsed.netloc:
            raise FetchError(f"Invalid Mastodon URL: {value!r}")
        path = (parsed.path or "").rstrip("/")
        if path.endswith(".rss"):
            path = path[: -len(".rss")]
        if not path.startswith("/@"):
            raise FetchError(
                f"Mastodon URL must be a public profile (/@user): {value!r}"
            )
        return f"{parsed.scheme}://{parsed.netloc}{path}.rss"

    addr = raw.lstrip("@")
    if "@" not in addr:
        raise FetchError(
            f"Mastodon address must look like user@instance or a profile URL: {value!r}"
        )
    user, _, instance = addr.partition("@")
    user = user.strip()
    instance = instance.strip().lstrip("@")
    if not user or not instance:
        raise FetchError(f"Invalid Mastodon address: {value!r}")
    return f"https://{instance}/@{user}.rss"


def fetch_scholar_entry(entry: dict[str, Any]) -> list[Item]:
    """Fetch all configured platforms for one scholars.yaml entry.

    Returns a combined list. Per-platform failures are logged and skipped so one
    broken handle never drops the rest of that scholar's sources.
    """
    name = str(entry.get("name") or "Scholar").strip() or "Scholar"
    section = str(entry.get("section") or "field")
    items: list[Item] = []
    errors: list[str] = []

    bluesky = entry.get("bluesky")
    if bluesky:
        handle = str(bluesky).strip()
        try:
            items.extend(
                fetch_bluesky(
                    handle,
                    source=f"{name} (@{handle.lstrip('@')})",
                    section=section,
                    kind="post",
                )
            )
        except FetchError as exc:
            errors.append(f"bluesky:{exc}")
            logger.warning("Scholar %s Bluesky failed: %s", name, exc)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"bluesky:{exc}")
            logger.warning("Scholar %s Bluesky failed unexpectedly: %s", name, exc)

    mastodon = entry.get("mastodon")
    if mastodon:
        try:
            rss_url = mastodon_rss_url(str(mastodon))
            items.extend(
                fetch_rss(
                    rss_url,
                    source=name,
                    section=section,
                    kind="post",
                )
            )
        except FetchError as exc:
            errors.append(f"mastodon:{exc}")
            logger.warning("Scholar %s Mastodon failed: %s", name, exc)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"mastodon:{exc}")
            logger.warning("Scholar %s Mastodon failed unexpectedly: %s", name, exc)

    blog_rss = entry.get("blog_rss")
    if blog_rss:
        try:
            items.extend(
                fetch_rss(
                    str(blog_rss).strip(),
                    source=name,
                    section=section,
                    kind="post",
                )
            )
        except FetchError as exc:
            errors.append(f"blog:{exc}")
            logger.warning("Scholar %s blog RSS failed: %s", name, exc)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"blog:{exc}")
            logger.warning("Scholar %s blog RSS failed unexpectedly: %s", name, exc)

    if not any([bluesky, mastodon, blog_rss]):
        raise FetchError(f"Scholar {name!r} has no bluesky, mastodon, or blog_rss")

    # If every configured platform failed and we have nothing, surface a FetchError
    # so the pipeline marks the scholar source as failed.
    configured = sum(1 for value in (bluesky, mastodon, blog_rss) if value)
    if configured and not items and errors and len(errors) >= configured:
        raise FetchError(
            f"Scholar {name!r} failed on all platforms: {'; '.join(errors)}"
        )
    return items
