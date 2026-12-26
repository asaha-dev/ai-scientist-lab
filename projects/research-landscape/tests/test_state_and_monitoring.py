from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from lab_datasets.http import TransientSourceError
from lab_industry.schemas import Org
from lab_publications import PublicationStore, Scheme, Source, SourceRecord
from lab_releases import Release, ReleaseSource, ReleaseStore
from research_landscape.monitoring import Axis, Clients, load_profiles, passes, run
from research_landscape.publications import refresh
from research_landscape.state import Candidate, LandscapeState, window_start

TODAY = date(2026, 12, 26)


def rec(
    source: Source, source_id: str, ids: dict[Scheme, str], **kw: Any
) -> SourceRecord:
    return SourceRecord(
        source=source,
        source_id=source_id,
        identifiers=ids,
        title=kw.pop("title", "A foundation model for cells"),
        published=kw.pop("published", date(2026, 12, 20)),
        **kw,
    )


def release(rid: str, title: str = "Post") -> Release:
    return Release(
        id=rid,
        source=ReleaseSource.RSS,
        title=title,
        url="https://x.example",
        publisher="X",
    )


@pytest.fixture
def stores(
    tmp_path: Path,
) -> Iterator[tuple[PublicationStore, ReleaseStore, LandscapeState]]:
    with (
        PublicationStore(tmp_path / "publications.sqlite") as p,
        ReleaseStore(tmp_path / "releases.sqlite") as r,
        LandscapeState(tmp_path / "landscape.sqlite") as s,
    ):
        yield p, r, s


# --- state ------------------------------------------------------------------------


def test_window_start() -> None:
    assert window_start(None, date(2024, 11, 1), 14) == date(2024, 11, 1)
    assert window_start(date(2026, 11, 8), date(2024, 11, 1), 14) == date(2026, 10, 25)
    assert window_start(date(2024, 11, 5), date(2024, 11, 1), 14) == date(2024, 11, 1)


def test_fetch_runs_and_org_links(stores: Any) -> None:
    publications, _, state = stores
    [a, b] = publications.upsert(
        [
            rec(
                Source.OPENALEX,
                "W1",
                {Scheme.OPENALEX: "W1"},
                published=date(2025, 6, 1),
            ),
            rec(
                Source.OPENALEX,
                "W2",
                {Scheme.OPENALEX: "W2"},
                published=date(2023, 1, 1),
            ),
        ]
    )
    state.link_orgs("gsk", Source.OPENALEX, [a.publication_id, b.publication_id])
    state.link_orgs("roche", Source.OPENALEX, [a.publication_id])
    assert state.orgs_of(a.publication_id) == {"gsk", "roche"}
    window = state.papers_for(publications, "gsk", date(2024, 11, 1), date(2026, 11, 8))
    assert [p.id for p in window] == ["openalex:W1"]
    assert state.fetched_to("gsk", Source.EUROPEPMC) is None
    state.record_run("gsk", Source.EUROPEPMC, date(2026, 11, 8))
    state.record_run("gsk", Source.EUROPEPMC, date(2026, 12, 8))
    assert state.fetched_to("gsk", Source.EUROPEPMC) == date(2026, 12, 8)


def test_candidate_review_history_survives_re_adding(stores: Any) -> None:
    _, _, state = stores
    c = Candidate(
        "rss:0000000000000001", "technology-releases", "leadership_craft", "2026-05-25"
    )
    assert state.add_candidates([c]) == 1
    state.set_reviewed(c.item_id, True, now=datetime(2026, 6, 1, tzinfo=UTC))
    state.set_note(c.item_id, "read")
    assert state.add_candidates([c]) == 0
    [got] = state.candidates()
    assert got.reviewed and got.note == "read"
    assert got.reviewed_at == "2026-06-01T00:00:00+00:00"


# --- monitoring -------------------------------------------------------------------


class FakeArxiv:
    def search(
        self, categories: list[str], keywords: list[str]
    ) -> Iterator[SourceRecord]:
        yield rec(
            Source.ARXIV,
            "2612.00001",
            {Scheme.ARXIV: "2612.00001"},
            title="Agentic planning",
            abstract="tool use",
        )


class FakeS2:
    def papers_by_authors(self, ids: list[str], since: date) -> Iterator[SourceRecord]:
        # The same preprint as arXiv, found through Semantic Scholar.
        yield rec(
            Source.SEMANTIC_SCHOLAR,
            "a" * 40,
            {Scheme.S2: "a" * 40, Scheme.ARXIV: "2612.00001"},
            title="Agentic planning",
        )


class FakeFeeds:
    def entries(self, feeds: list[Any]) -> Iterator[Release]:
        yield release("rss:00000000000000aa", "GPU pricing")
        yield release("rss:00000000000000bb", "Gardening")


class Failing:
    def search(self, *a: Any) -> Iterator[SourceRecord]:
        raise TransientSourceError("PubMed still failing after 4 attempts (HTTP 503)")


def clients(**overrides: Any) -> Clients:
    base: dict[str, Any] = {
        "arxiv": FakeArxiv(),
        "pubmed": Failing(),
        "semantic_scholar": FakeS2(),
        "github": None,
        "feeds": FakeFeeds(),
    }
    return Clients(**(base | overrides))


AXES = {
    "agentic_systems": Axis.model_validate(
        {"arxiv": {"categories": ["cs.AI"]}, "semantic_scholar": {"author_ids": [1]}}
    ),
    "strategic_landscape": Axis.model_validate(
        {"rss": [{"url": "https://x.example/rss", "source": "X"}], "keywords": ["gpu"]}
    ),
    "healthcare_onco_ai": Axis.model_validate({"pubmed": {"keywords": ["oncology"]}}),
}


def test_keyword_filter() -> None:
    assert passes("New FOUNDATION MODEL", ["foundation model"])
    assert not passes("Unrelated", ["gpu"])
    assert passes("anything", [])


def test_profiles_validate() -> None:
    axes = load_profiles()
    assert "healthcare_onco_ai" in axes
    with pytest.raises(ValueError):
        load_profiles("axes:\n  x:\n    arxiv: {categories: [a]}\n    unknown: 1\n")


def test_run_deduplicates_filters_and_records(stores: Any) -> None:
    publications, releases, state = stores
    report = run(AXES, clients(), publications, releases, state, TODAY)
    # arXiv and Semantic Scholar found the same preprint: one publication.
    assert publications.count() == 1
    assert publications.sources_of("arxiv:2612.00001") == {
        Source.ARXIV,
        Source.SEMANTIC_SCHOLAR,
    }
    assert releases.count() == 2
    assert report.errors.keys() == {"healthcare_onco_ai"}
    assert report.new == 3
    candidates = {c.item_id: c for c in state.candidates()}
    assert candidates.keys() == {"arxiv:2612.00001", "rss:00000000000000aa"}
    assert candidates["arxiv:2612.00001"].product == "publications"
    # Filtered-out items are seen too, so they are not fetched as new again.
    assert "rss:00000000000000bb" in state.seen()

    again = run(AXES, clients(), publications, releases, state, TODAY)
    assert again.new == 0 and again.candidates == 0


def test_legacy_seen_ids_still_deduplicate(stores: Any) -> None:
    publications, releases, state = stores
    state.mark_seen(["rss:00000000000000aa"])
    report = run(AXES, clients(), publications, releases, state, TODAY)
    assert "rss:00000000000000aa" not in {c.item_id for c in state.candidates()}
    assert report.new == 2


# --- organisation refresh ---------------------------------------------------------


class FakeAffiliationSource:
    def __init__(self, records: list[SourceRecord]) -> None:
        self.records = records
        self.windows: list[tuple[date, date]] = []

    def search(
        self, affiliations: list[str], start: date, end: date
    ) -> Iterator[SourceRecord]:
        self.windows.append((start, end))
        yield from self.records


def test_refresh_links_orgs_and_advances_watermarks(stores: Any) -> None:
    publications, _, state = stores
    org = Org(
        id="gsk",
        name="GSK",
        short="GSK",
        group="pharma",
        segment="x",
        affiliations=["GSK"],
    )
    epmc = FakeAffiliationSource(
        [rec(Source.EUROPEPMC, "MED/1", {Scheme.PMID: "1", Scheme.DOI: "10.1000/a"})]
    )
    oa = FakeAffiliationSource(
        [rec(Source.OPENALEX, "W1", {Scheme.DOI: "10.1000/a", Scheme.OPENALEX: "W1"})]
    )
    clients = {Source.EUROPEPMC: epmc, Source.OPENALEX: oa}
    first = refresh(
        [org], clients, publications, state, default_start=date(2025, 1, 1), today=TODAY
    )
    assert [(r.source, r.new) for r in first] == [
        (Source.EUROPEPMC, 1),
        (Source.OPENALEX, 0),
    ]
    assert publications.count() == 1
    assert state.publication_ids("gsk") == {"doi:10.1000/a"}
    refresh(
        [org], clients, publications, state, default_start=date(2025, 1, 1), today=TODAY
    )
    assert epmc.windows[1][0] == date(2026, 12, 12)  # last run less the overlap


def test_shared_item_goes_to_the_first_axis_whose_filter_it_passes(stores: Any) -> None:
    publications, releases, state = stores
    axes = {
        "ai_for_science": Axis.model_validate(
            {"arxiv": {"categories": ["q-bio"]}, "keywords": ["protein"]}
        ),
        "agentic_systems": Axis.model_validate({"arxiv": {"categories": ["cs.AI"]}}),
    }
    run(axes, clients(feeds=FakeFeeds()), publications, releases, state, TODAY)
    [c] = [c for c in state.candidates() if c.product == "publications"]
    assert c.item_id == "arxiv:2612.00001" and c.axis == "agentic_systems"


def test_items_seen_under_another_identifier_are_not_proposed(stores: Any) -> None:
    publications, releases, state = stores
    state.mark_seen(["s2:" + "a" * 40])  # seen earlier through Semantic Scholar
    axes = {"agentic_systems": AXES["agentic_systems"]}
    report = run(axes, clients(), publications, releases, state, TODAY)
    assert report.new == 0 and state.candidates() == []


def test_axis_queries_are_validated_when_profiles_load() -> None:
    with pytest.raises(ValueError, match="PubMed"):
        load_profiles("axes:\n  x:\n    pubmed: {mesh_terms: []}\n")
    with pytest.raises(ValueError, match="arXiv"):
        load_profiles("axes:\n  x:\n    arxiv: {}\n")
