"""OpenAlex client: methods-heavy AI papers by raw author affiliation.

OpenAlex also indexes arXiv and ML conference proceedings (NeurIPS, ICML, ICLR),
where most frontier-methods work appears, which Europe PMC largely misses.

Beyond a small shared daily budget OpenAlex needs a free API key
(https://openalex.org/settings/api); without one it answers 401.
"""

import logging
import re
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date
from typing import Any

import httpx
from lab_datasets.http import default_client, get_object
from pydantic import ValidationError

from lab_publications.identifiers import Scheme, canonical_identifiers
from lab_publications.schema import Publication, Source, SourceRecord

__all__ = [
    "ADVANCED_TERMS",
    "OpenAlexClient",
    "build_filter",
    "default_client",
    "is_ml_venue",
    "parse_work",
    "rebuild_abstract",
]

log = logging.getLogger(__name__)

BASE_URL = "https://api.openalex.org/works"
SELECT = (
    "id,doi,ids,title,publication_date,cited_by_count,primary_location,type,"
    "abstract_inverted_index,authorships"
)
CITATION_BATCH = 50  # OpenAlex accepts up to 50 OR'd values per filter

ADVANCED_TERMS: tuple[str, ...] = (
    "foundation model",
    "large language model",
    "language model",
    "diffusion model",
    "flow matching",
    "generative model",
    "transformer",
    "graph neural network",
    "equivariant",
    "reinforcement learning",
    "agentic",
    "AI agent",
    "multi-agent",
    "active learning",
    "bayesian optimization",
    "federated learning",
    "self-supervised",
    "contrastive learning",
    "protein language model",
    "interpretability",
    "sparse autoencoder",
    "virtual cell",
    "multimodal",
)

ML_VENUES: tuple[str, ...] = (
    "neurips",
    "neural information processing",
    "icml",
    "international conference on machine learning",
    "iclr",
    "learning representations",
    "arxiv",
    "machine learning research",
    "aaai",
    "openreview",
)

_UNSAFE = re.compile(r'[",|]')  # these would break OpenAlex filter syntax
_HINTS = {
    401: "OpenAlex needs an API key: set OPENALEX_API_KEY "
    "(free at https://openalex.org/settings/api)",
    403: "OpenAlex refused the API key; check OPENALEX_API_KEY",
}


def _phrase(text: str) -> str:
    return '"' + " ".join(_UNSAFE.sub(" ", text).split()) + '"'


def build_filter(
    affiliations: Sequence[str],
    start: date,
    end: date,
    terms: Sequence[str] = ADVANCED_TERMS,
) -> str:
    """OpenAlex `filter` value: any affiliation AND any term AND published in range."""
    if not affiliations:
        raise ValueError("at least one affiliation phrase is required")
    if not terms:
        raise ValueError("at least one search term is required")
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    return ",".join(
        [
            "raw_affiliation_strings.search:"
            + "|".join(_phrase(a) for a in affiliations),
            "title_and_abstract.search:" + " OR ".join(_phrase(t) for t in terms),
            f"from_publication_date:{start.isoformat()}",
            f"to_publication_date:{end.isoformat()}",
        ]
    )


def rebuild_abstract(inverted: Mapping[str, Sequence[int]] | None) -> str:
    """OpenAlex stores abstracts as {word: [positions]}; put the words back in order."""
    if not inverted:
        return ""
    positioned = sorted(
        (pos, word) for word, positions in inverted.items() for pos in positions
    )
    return " ".join(word for _, word in positioned)


def is_ml_venue(venue: str) -> bool:
    v = venue.lower()
    return any(name in v for name in ML_VENUES)


def _short_id(openalex_id: str) -> str:
    return openalex_id.rstrip("/").rsplit("/", 1)[-1]


def parse_identifiers(work: Mapping[str, Any]) -> dict[Scheme, str]:
    return canonical_identifiers(
        {Scheme.DOI: work.get("doi"), Scheme.OPENALEX: _short_id(work.get("id", ""))}
    )


def _last_segment(url: str | None) -> str | None:
    """OpenAlex gives PMIDs and PMCIDs as URLs; keep the identifier."""
    return url.rstrip("/").rsplit("/", 1)[-1] if url else None


def parse_work(work: Mapping[str, Any]) -> SourceRecord | None:
    """Map one OpenAlex work to a SourceRecord; None if unusable. Pure."""
    raw_id, title, published = (
        work.get("id"),
        work.get("title"),
        work.get("publication_date"),
    )
    if not (raw_id and title and published):
        return None
    source_id = _short_id(raw_id)
    doi = work.get("doi")
    ids = work.get("ids") or {}
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    venue = source.get("display_name") or ""
    authorships = work.get("authorships") or []
    affiliations = [
        aff.strip()
        for authorship in authorships
        for aff in authorship.get("raw_affiliation_strings") or []
        if aff and aff.strip()
    ]
    authors = [
        name.strip()
        for authorship in authorships
        if (name := (authorship.get("author") or {}).get("display_name"))
    ]
    try:
        return SourceRecord(
            source=Source.OPENALEX,
            source_id=source_id,
            identifiers={
                Scheme.DOI: doi,
                Scheme.PMID: _last_segment(ids.get("pmid")),
                Scheme.PMCID: _last_segment(ids.get("pmcid")),
                Scheme.OPENALEX: source_id,
            },
            title=" ".join(title.split()),
            abstract=rebuild_abstract(work.get("abstract_inverted_index")),
            published=date.fromisoformat(published),
            venue=venue,
            cited_by=int(work.get("cited_by_count") or 0),
            url=doi or raw_id,
            is_preprint=work.get("type") == "preprint"
            or source.get("type") == "repository",
            ml_venue=is_ml_venue(venue),
            authors=authors,
            affiliations=list(dict.fromkeys(affiliations)),
            raw=dict(work),
        )
    except (ValidationError, ValueError) as e:
        log.warning("skipping OpenAlex work %s: %s", source_id, e)
        return None


class OpenAlexClient:
    """Searches OpenAlex through an injected httpx client.

    The API key is passed in rather than read from the environment here, so
    configuration stays in one place (the CLI) and tests never need a real key.
    """

    def __init__(
        self,
        http: httpx.Client,
        *,
        api_key: str | None,
        base_url: str = BASE_URL,
        per_page: int = 200,
        max_attempts: int = 6,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not 1 <= per_page <= 200:
            raise ValueError("per_page must be between 1 and 200")
        self._http = http
        self._api_key = api_key or None
        self._base_url = base_url
        self._per_page = per_page
        self._max_attempts = max_attempts
        self._sleep = sleep

    def search(
        self,
        affiliations: Sequence[str],
        start: date,
        end: date,
        *,
        terms: Sequence[str] = ADVANCED_TERMS,
        max_results: int | None = None,
    ) -> Iterator[SourceRecord]:
        """Yield matching records, most cited first, using OpenAlex cursor paging."""
        flt = build_filter(affiliations, start, end, terms)
        cursor: str | None = "*"
        seen = 0
        while cursor:
            data = self._get(
                {
                    "filter": flt,
                    "per-page": self._per_page,
                    "cursor": cursor,
                    "select": SELECT,
                    "sort": "cited_by_count:desc",
                }
            )
            results = data.get("results") or []
            for work in results:
                seen += 1
                parsed = parse_work(work)
                if parsed is not None:
                    yield parsed
                if max_results is not None and seen >= max_results:
                    return
            if not results:
                return
            cursor = (data.get("meta") or {}).get("next_cursor")

    def citation_counts(self, publications: Sequence[Publication]) -> dict[str, int]:
        """Current citation counts for stored publications, looked up in batches.

        Uses each publication's DOI, else its OpenAlex id; publications with
        neither are skipped. Returns {publication id: cited_by_count}.
        """
        by_field: dict[str, dict[str, str]] = {"doi": {}, "openalex": {}}
        for p in publications:
            if doi := p.identifiers.get(Scheme.DOI):
                by_field["doi"][doi] = p.id
            elif work := p.identifiers.get(Scheme.OPENALEX):
                by_field["openalex"][work] = p.id
        counts: dict[str, int] = {}
        for field, wanted in by_field.items():
            values = list(wanted)
            for i in range(0, len(values), CITATION_BATCH):
                batch = values[i : i + CITATION_BATCH]
                data = self._get(
                    {
                        "filter": f"{field}:" + "|".join(batch),
                        "per-page": CITATION_BATCH,
                        "select": "id,doi,cited_by_count",
                    }
                )
                for work in data.get("results") or []:
                    found = parse_identifiers(work)
                    scheme = Scheme.DOI if field == "doi" else Scheme.OPENALEX
                    key = found.get(scheme)
                    if key in wanted:
                        counts[wanted[key]] = int(work.get("cited_by_count") or 0)
        return counts

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        if self._api_key:
            params = {**params, "api_key": self._api_key}
        return get_object(
            self._http,
            self._base_url,
            params,
            name="OpenAlex",
            max_attempts=self._max_attempts,
            sleep=self._sleep,
            hints=_HINTS,
        )
