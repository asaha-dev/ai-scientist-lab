"""RSS and Atom feeds: blogs, Substack, journal tables of contents.

Feeds are fetched through the shared HTTP client (timeouts, retries) and parsed
with feedparser, which handles every common feed format and date style.
A feed that fails is logged and skipped; its items are picked up on a later run.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import feedparser
import httpx
from lab_datasets.http import SourceError, TransientSourceError, get_text

from lab_releases import Release, ReleaseSource, rss_id

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Feed:
    url: str
    source: str  # display label, e.g. "Nature Medicine"
    kind: str = "blog"


def _published(entry: Any) -> date | None:
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        value = entry.get(attr)
        if value:
            try:
                return date(value.tm_year, value.tm_mon, value.tm_mday)
            except (AttributeError, ValueError):
                continue
    return None


def _summary(entry: Any) -> str:
    if entry.get("summary"):
        return str(entry["summary"])
    content = entry.get("content") or []
    return str(content[0].get("value", "")) if content else ""


def parse_entry(entry: Any, feed: Feed) -> Release | None:
    link = entry.get("link", "")
    if not link:
        return None
    return Release(
        id=rss_id(link),
        source=ReleaseSource.RSS,
        kind=feed.kind,
        title=(entry.get("title") or "").strip(),
        url=link,
        publisher=feed.source,
        published=_published(entry),
        summary=_summary(entry),
        authors=[a.get("name", "") for a in entry.get("authors", []) if a.get("name")],
        raw={
            "feed": feed.url,
            **{k: entry.get(k) for k in ("id", "title", "link", "published")},
        },
    )


class FeedClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        max_attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http
        self._max_attempts = max_attempts
        self._sleep = sleep

    def entries(self, feeds: Sequence[Feed]) -> Iterator[Release]:
        for feed in feeds:
            try:
                text = get_text(
                    self._http,
                    feed.url,
                    name=f"feed {feed.source}",
                    max_attempts=self._max_attempts,
                    sleep=self._sleep,
                )
            except TransientSourceError as e:
                log.warning("skipping feed %s until the next run: %s", feed.url, e)
                continue
            except SourceError as e:
                log.warning("skipping feed %s: %s", feed.url, e)
                continue
            parsed = feedparser.parse(
                text, response_headers={"content-location": feed.url}
            )
            for entry in parsed.entries:
                try:
                    release = parse_entry(entry, feed)
                except (ValueError, TypeError, AttributeError) as e:
                    # pydantic's ValidationError is a ValueError.
                    log.warning("skipping malformed entry in %s: %s", feed.url, e)
                    continue
                if release is not None:
                    yield release
