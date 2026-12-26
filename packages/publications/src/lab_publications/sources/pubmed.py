"""PubMed client using the NCBI E-utilities (esearch, then esummary).

NCBI allows three requests a second without an API key and ten with one, and
asks for a contact address; both are passed in rather than read here.
esummary carries no abstract, so records hold the title, journal and ids.
"""

import logging
import time
from collections.abc import Callable, Iterator
from datetime import date, datetime
from typing import Any

import httpx
from lab_datasets.http import RateLimiter, get_object
from pydantic import ValidationError

from lab_publications.identifiers import Scheme
from lab_publications.schema import Source, SourceRecord

log = logging.getLogger(__name__)

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def build_query(mesh_terms: list[str], keywords: list[str]) -> str:
    """All MeSH terms AND any keyword in the title or abstract."""
    mesh_q = " AND ".join(f'"{t}"[MeSH]' for t in mesh_terms)
    kw_q = " OR ".join(f'"{k}"[Title/Abstract]' for k in keywords)
    if mesh_q and kw_q:
        return f"({mesh_q}) AND ({kw_q})"
    if not (mesh_q or kw_q):
        raise ValueError("a PubMed query needs MeSH terms or keywords")
    return mesh_q or kw_q


def _published(summary: dict[str, Any]) -> date | None:
    # sortpubdate is machine-readable ("2026/05/18 00:00"); pubdate is free text.
    value = summary.get("sortpubdate", "")
    try:
        return datetime.strptime(value[:10], "%Y/%m/%d").date()
    except ValueError:
        return None


def parse_summary(summary: dict[str, Any]) -> SourceRecord | None:
    pmid = summary.get("uid", "")
    title = (summary.get("title") or "").strip()
    if not (pmid and title):
        return None
    ids = {a.get("idtype"): a.get("value") for a in summary.get("articleids", [])}
    try:
        return SourceRecord(
            source=Source.PUBMED,
            source_id=pmid,
            identifiers={
                Scheme.PMID: pmid,
                Scheme.DOI: ids.get("doi"),
                Scheme.PMCID: ids.get("pmc"),
            },
            title=title,
            published=_published(summary),
            venue=summary.get("fulljournalname", ""),
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            authors=[a["name"] for a in summary.get("authors", []) if a.get("name")],
            raw=summary,
        )
    except (ValidationError, ValueError) as e:
        log.warning("skipping PubMed record %s: %s", pmid, e)
        return None


class PubMedClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        email: str | None = None,
        api_key: str | None = None,
        base_url: str = BASE_URL,
        max_attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http
        self._base_url = base_url
        self._contact = {k: v for k, v in (("email", email), ("api_key", api_key)) if v}
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._limiter = RateLimiter(0.11 if api_key else 0.34, sleep=sleep)

    def search(
        self, query: str, since: date, until: date, *, max_results: int = 50
    ) -> Iterator[SourceRecord]:
        """Records first published in [since, until], newest first."""
        found = self._get(
            "esearch.fcgi",
            {
                "db": "pubmed",
                "term": query,
                "datetype": "pdat",
                "mindate": since.strftime("%Y/%m/%d"),
                "maxdate": until.strftime("%Y/%m/%d"),
                "retmax": max_results,
                "sort": "pub_date",
                "retmode": "json",
            },
        )
        pmids = (found.get("esearchresult") or {}).get("idlist") or []
        if not pmids:
            return
        result = self._get(
            "esummary.fcgi", {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}
        ).get("result", {})
        for pmid in pmids:
            if pmid in result and (record := parse_summary(result[pmid])) is not None:
                yield record

    def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        return get_object(
            self._http,
            f"{self._base_url}/{endpoint}",
            {**params, **self._contact},
            name="PubMed",
            max_attempts=self._max_attempts,
            sleep=self._sleep,
            limiter=self._limiter,
        )
