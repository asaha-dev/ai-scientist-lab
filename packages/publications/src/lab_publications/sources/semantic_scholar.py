"""Semantic Scholar Graph API client: recent papers by author.

An optional API key raises the rate limit; it is passed in, never read here.
An author that fails is logged and skipped so one bad id does not stop the
others; its papers are picked up on a later run.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import date
from typing import Any

import httpx
from lab_datasets.http import RateLimiter, SourceError, TransientSourceError, get_object
from pydantic import ValidationError

from lab_publications.identifiers import Scheme
from lab_publications.schema import Source, SourceRecord

log = logging.getLogger(__name__)

BASE_URL = "https://api.semanticscholar.org/graph/v1"
FIELDS = (
    "paperId,title,authors,year,publicationDate,externalIds,abstract,venue,"
    "citationCount"
)


def parse_paper(paper: dict[str, Any]) -> SourceRecord | None:
    pid, title = paper.get("paperId", ""), (paper.get("title") or "").strip()
    if not (pid and title):
        return None
    ext = paper.get("externalIds") or {}
    doi, arxiv = ext.get("DOI"), ext.get("ArXiv")
    published = paper.get("publicationDate") or ""
    url = (
        f"https://doi.org/{doi}"
        if doi
        else f"https://arxiv.org/abs/{arxiv}"
        if arxiv
        else f"https://www.semanticscholar.org/paper/{pid}"
    )
    try:
        return SourceRecord(
            source=Source.SEMANTIC_SCHOLAR,
            source_id=pid,
            identifiers={
                Scheme.S2: pid,
                Scheme.DOI: doi,
                Scheme.ARXIV: arxiv,
                Scheme.PMID: ext.get("PubMed"),
                Scheme.PMCID: ext.get("PubMedCentral"),
            },
            title=title,
            abstract=paper.get("abstract") or "",
            published=date.fromisoformat(published[:10]) if published else None,
            venue=paper.get("venue") or "",
            cited_by=paper.get("citationCount"),
            url=url,
            authors=[a["name"] for a in paper.get("authors", []) if a.get("name")],
            raw=paper,
        )
    except (ValidationError, ValueError) as e:
        log.warning("skipping Semantic Scholar paper %s: %s", pid, e)
        return None


class SemanticScholarClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        api_key: str | None = None,
        base_url: str = BASE_URL,
        max_attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http
        self._base_url = base_url
        self._headers = {"x-api-key": api_key} if api_key else None
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._limiter = RateLimiter(1.0, sleep=sleep)

    def papers_by_authors(
        self, author_ids: Sequence[str], since: date, *, limit: int = 20
    ) -> Iterator[SourceRecord]:
        """Each author's recent papers published on or after ``since``, once each."""
        seen: set[str] = set()
        for author_id in author_ids:
            try:
                data = get_object(
                    self._http,
                    f"{self._base_url}/author/{author_id}/papers",
                    {"fields": FIELDS, "limit": limit},
                    name="Semantic Scholar",
                    max_attempts=self._max_attempts,
                    sleep=self._sleep,
                    headers=self._headers,
                    limiter=self._limiter,
                )
            except TransientSourceError as e:
                log.warning(
                    "skipping Semantic Scholar author %s until the next run: %s",
                    author_id,
                    e,
                )
                continue
            except SourceError as e:
                log.warning("skipping Semantic Scholar author %s: %s", author_id, e)
                continue
            for paper in data.get("data", []):
                record = parse_paper(paper)
                if record is None or record.source_id in seen:
                    continue
                if record.published is None or record.published < since:
                    continue
                seen.add(record.source_id)
                yield record
