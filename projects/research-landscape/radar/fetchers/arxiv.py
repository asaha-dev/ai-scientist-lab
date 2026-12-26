import hashlib

import feedparser

from .base import Item

ARXIV_FEED = "https://export.arxiv.org/api/query"


def fetch(axis: str, config: dict) -> list[Item]:
    cats = config.get("categories", [])
    keywords = config.get("keywords", [])

    cat_q = " OR ".join(f"cat:{c}" for c in cats)
    kw_q = " OR ".join(f'ti:"{k}" OR abs:"{k}"' for k in keywords)

    if cat_q and kw_q:
        query = f"({cat_q}) AND ({kw_q})"
    elif cat_q:
        query = cat_q
    else:
        query = kw_q

    url = (
        f"{ARXIV_FEED}?search_query={query}"
        f"&max_results=50&sortBy=submittedDate&sortOrder=descending"
    )
    feed = feedparser.parse(url)

    items = []
    for entry in feed.entries:
        arxiv_id = entry.get("id", "").split("/abs/")[-1].split("v")[0]
        if not arxiv_id:
            arxiv_id = hashlib.sha1(entry.get("link", "").encode()).hexdigest()[:12]

        authors = [a.get("name", "") for a in entry.get("authors", [])]
        date = ""
        if hasattr(entry, "published"):
            date = entry.published[:10]

        items.append(
            Item(
                id=f"arxiv:{arxiv_id}",
                title=entry.get("title", "").replace("\n", " ").strip(),
                url=entry.get("link", ""),
                source="arXiv",
                date=date,
                axis=axis,
                text=entry.get("summary", ""),
                authors=authors,
                item_type="preprint",
            )
        )
    return items
