"""arXiv API client: recent preprints by category and keyword.

The API answers with an Atom feed. arXiv asks clients to wait three seconds
between requests, so the client carries a rate limiter.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import date
from typing import Any

import feedparser
import httpx
from lab_datasets.http import RateLimiter, get_text
from pydantic import ValidationError

from lab_publications.identifiers import Scheme, normalize_arxiv
from lab_publications.schema import Source, SourceRecord

log = logging.getLogger(__name__)

BASE_URL = "https://export.arxiv.org/api/query"
REQUEST_INTERVAL_S = 3.0


def build_query(categories: Sequence[str], keywords: Sequence[str]) -> str:
    """Any listed category AND any keyword in the title or abstract."""
    cat_q = " OR ".join(f"cat:{c}" for c in categories)
    kw_q = " OR ".join(f'ti:"{k}" OR abs:"{k}"' for k in keywords)
    if cat_q and kw_q:
        return f"({cat_q}) AND ({kw_q})"
    if not (cat_q or kw_q):
        raise ValueError("an arXiv query needs categories or keywords")
    return cat_q or kw_q


def parse_entry(entry: Any) -> SourceRecord | None:
    """Map one Atom entry to a SourceRecord; None if it has no usable arXiv id."""
    arxiv_id = normalize_arxiv(entry.get("id", ""))
    title = " ".join(entry.get("title", "").split())
    if not (arxiv_id and title):
        return None
    published = entry.get("published", "")[:10]
    try:
        return SourceRecord(
            source=Source.ARXIV,
            source_id=arxiv_id,
            identifiers={Scheme.ARXIV: arxiv_id, Scheme.DOI: entry.get("arxiv_doi")},
            title=title,
            abstract=" ".join(entry.get("summary", "").split()),
            published=date.fromisoformat(published) if published else None,
            venue=entry.get("arxiv_journal_ref", "") or "arXiv",
            url=f"https://arxiv.org/abs/{arxiv_id}",
            # A journal DOI means a published version exists.
            is_preprint=not entry.get("arxiv_doi"),
            ml_venue=True,
            authors=[
                a.get("name", "") for a in entry.get("authors", []) if a.get("name")
            ],
            raw={k: entry.get(k) for k in _RAW_FIELDS if entry.get(k) is not None},
        )
    except (ValidationError, ValueError) as e:
        log.warning("skipping arXiv entry %s: %s", arxiv_id, e)
        return None


# Feed entries are feedparser dicts with derived keys; keep the source fields.
# The versioned entry id (…v2) stays in "id". "updated" is left out: reading it
# when absent triggers feedparser's deprecated published fallback.
_RAW_FIELDS = (
    "id",
    "title",
    "summary",
    "published",
    "authors",
    "arxiv_doi",
    "arxiv_journal_ref",
    "arxiv_primary_category",
    "tags",
    "link",
)


class ArxivClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        base_url: str = BASE_URL,
        max_attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
        limiter: RateLimiter | None = None,
    ) -> None:
        self._http = http
        self._base_url = base_url
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._limiter = limiter or RateLimiter(REQUEST_INTERVAL_S, sleep=sleep)

    def search(
        self,
        categories: Sequence[str],
        keywords: Sequence[str],
        *,
        max_results: int = 50,
    ) -> Iterator[SourceRecord]:
        """Newest submissions first."""
        text = get_text(
            self._http,
            self._base_url,
            {
                "search_query": build_query(categories, keywords),
                "max_results": max_results,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            },
            name="arXiv",
            max_attempts=self._max_attempts,
            sleep=self._sleep,
            limiter=self._limiter,
        )
        for entry in feedparser.parse(text).entries:
            record = parse_entry(entry)
            if record is not None:
                yield record
