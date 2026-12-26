import hashlib
import time

import feedparser

from .base import Item


def _parse_date(entry) -> str:
    """Use feedparser's pre-parsed time structs — handles all RSS/Atom date formats."""
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        val = getattr(entry, attr, None)
        if val:
            try:
                return time.strftime("%Y-%m-%d", val)
            except Exception:
                continue
    return ""


def fetch(axis: str, feeds: list[dict]) -> list[Item]:
    """
    feeds: list of {url: str, source: str, type: str (optional)}
    Covers RSS, Atom, Substack, journal feeds — feedparser handles all formats.
    """
    items = []
    for feed_cfg in feeds:
        feed_url = feed_cfg["url"]
        source = feed_cfg["source"]
        item_type = feed_cfg.get("type", "blog")

        feed = feedparser.parse(feed_url)
        for entry in feed.entries:
            link = entry.get("link", "")
            uid = hashlib.sha1(link.encode()).hexdigest()[:16]
            date = _parse_date(entry)

            text = ""
            if hasattr(entry, "summary"):
                text = entry.summary
            elif hasattr(entry, "content"):
                text = entry.content[0].get("value", "")

            items.append(
                Item(
                    id=f"rss:{uid}",
                    title=entry.get("title", "").strip(),
                    url=link,
                    source=source,
                    date=date,
                    axis=axis,
                    text=text,
                    item_type=item_type,
                )
            )
    return items
