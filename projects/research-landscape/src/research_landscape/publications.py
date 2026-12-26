"""Incremental publication refresh for organisation profiles.

For each organisation with affiliation phrases, Europe PMC and OpenAlex are
queried from where the last successful run stopped (less a short overlap).
Records go into the shared publications product; the organisation links and
fetch watermarks stay in the application state.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from lab_industry.schemas import Org
from lab_publications import PublicationStore, Source, SourceRecord

from research_landscape.state import LandscapeState, window_start

OVERLAP_DAYS = 14


class AffiliationSearch(Protocol):
    def search(
        self, affiliations: list[str], start: date, end: date
    ) -> Iterator[SourceRecord]: ...


@dataclass(frozen=True)
class Refreshed:
    org: str
    source: Source
    start: date
    fetched: int
    new: int


def refresh(
    orgs: Iterable[Org],
    clients: dict[Source, AffiliationSearch],
    publications: PublicationStore,
    state: LandscapeState,
    *,
    default_start: date,
    today: date,
) -> list[Refreshed]:
    """Fetch each (organisation, source) window and store it; raises on failure.

    A watermark advances only after its whole window is stored, so a failed
    run resumes from the same point.
    """
    results = []
    for org in orgs:
        if not org.affiliations:
            continue
        for source, client in clients.items():
            start = window_start(
                state.fetched_to(org.id, source), default_start, OVERLAP_DAYS
            )
            records = list(client.search(org.affiliations, start, today))
            stored = publications.upsert(records)
            state.link_orgs(org.id, source, (s.publication_id for s in stored))
            state.record_run(org.id, source, today)
            results.append(
                Refreshed(
                    org.id, source, start, len(stored), sum(s.created for s in stored)
                )
            )
    return results
