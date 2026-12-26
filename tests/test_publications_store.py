import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from lab_publications import Publication, Scheme, Source, SourceRecord, merge
from lab_publications.identifiers import (
    canonical_identifiers,
    normalize_arxiv,
    normalize_doi,
    normalize_pmcid,
    normalize_pmid,
    parse_identifier,
)
from lab_publications.store import PublicationStore, restore

# --- identifiers (pure) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("doi", "expected"),
    [
        ("https://doi.org/10.1038/ABC", "10.1038/abc"),
        ("http://dx.doi.org/10.1038/abc", "10.1038/abc"),
        ("doi:10.1038/Abc ", "10.1038/abc"),
        ("10.1038/abc", "10.1038/abc"),
        ("10.1000.10/123", "10.1000.10/123"),
        ("", None),
        ("not a doi", None),
        ("10.12/too-short-registrant", None),
    ],
)
def test_doi_normalisation(doi: str, expected: str | None) -> None:
    assert normalize_doi(doi) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2401.01234v3", "2401.01234"),
        ("arXiv:2401.01234", "2401.01234"),
        ("http://arxiv.org/abs/2401.01234v1", "2401.01234"),
        ("https://arxiv.org/pdf/2401.01234v2.pdf", "2401.01234"),
        ("hep-th/9901001v2", "hep-th/9901001"),
        ("math.GT/0309136", "math.gt/0309136"),
        ("solv-int/9901001", "solv-int/9901001"),  # a 'v' inside the archive name
        ("1234", None),
    ],
)
def test_arxiv_normalisation(value: str, expected: str | None) -> None:
    assert normalize_arxiv(value) == expected


def test_pubmed_identifiers() -> None:
    assert normalize_pmid("PMID: 0012345") == "12345"
    assert normalize_pmid(12345) == "12345"
    assert normalize_pmid("0") is None and normalize_pmid("12a") is None
    assert normalize_pmcid("pmc0012345") == "PMC12345"
    assert normalize_pmcid("12345") == "PMC12345"


def test_arxiv_doi_implies_the_arxiv_id() -> None:
    ids = canonical_identifiers({Scheme.DOI: "10.48550/arXiv.2401.01234"})
    assert ids == {Scheme.DOI: "10.48550/arxiv.2401.01234", Scheme.ARXIV: "2401.01234"}


def test_malformed_identifiers_are_dropped() -> None:
    assert (
        canonical_identifiers({Scheme.DOI: "n/a", Scheme.PMID: "x", Scheme.S2: "z"})
        == {}
    )


def test_parse_identifier_round_trip_and_errors() -> None:
    assert parse_identifier("DOI:10.1038/ABC") == (Scheme.DOI, "10.1038/abc")
    with pytest.raises(ValueError, match="scheme prefix"):
        parse_identifier("10.1038/abc")
    with pytest.raises(ValueError, match="unknown"):
        parse_identifier("isbn:123")
    with pytest.raises(ValueError, match="malformed"):
        parse_identifier("pmid:abc")


def test_record_without_any_valid_identifier_is_rejected() -> None:
    with pytest.raises(ValueError, match="no identifier"):
        record(identifiers={Scheme.DOI: "garbage"})


# --- fixtures ---------------------------------------------------------------------------


def record(**overrides: Any) -> SourceRecord:
    data: dict[str, Any] = {
        "source": Source.EUROPEPMC,
        "source_id": "MED/41000001",
        "identifiers": {
            Scheme.DOI: "10.1038/s41586-026-0001",
            Scheme.PMID: "41000001",
            Scheme.EUROPEPMC: "MED/41000001",
        },
        "title": "A virtual cell model",
        "abstract": "short",
        "published": date(2026, 3, 1),
        "venue": "Nature Methods",
        "cited_by": 3,
        "url": "https://doi.org/10.1038/s41586-026-0001",
        "affiliations": ["GSK, Stevenage"],
        "retrieved_at": datetime(2026, 12, 1, tzinfo=UTC),
        "raw": {"id": "41000001", "source": "MED"},
    }
    data.update(overrides)
    return SourceRecord(**data)


def pubmed(pmid: str = "41000001", **overrides: Any) -> SourceRecord:
    return record(
        source=Source.PUBMED,
        source_id=pmid,
        identifiers={Scheme.PMID: pmid},
        venue="Nat Methods",
        abstract="",
        raw={"uid": pmid},
        **overrides,
    )


@pytest.fixture
def store(tmp_path: Path) -> PublicationStore:
    return PublicationStore(tmp_path / "databases" / "publications.sqlite")


# --- merge policy (pure) ----------------------------------------------------------------


def test_merge_keeps_most_informative_fields() -> None:
    existing = Publication(
        id="doi:10.1/x",
        identifiers={Scheme.DOI: "10.1/x"},
        title="T",
        abstract="short",
        cited_by=3,
        is_preprint=True,
        affiliations=["GSK"],
        published=date(2026, 3, 1),
    )
    new = record(
        source=Source.OPENALEX,
        source_id="W9",
        identifiers={Scheme.OPENALEX: "W9"},
        abstract="a much longer abstract",
        cited_by=10,
        venue="NeurIPS",
        ml_venue=True,
        published=date(2026, 2, 1),
        affiliations=["GSK", "Oxford"],
        is_preprint=False,
    )
    m = merge(existing, new)
    assert m.abstract == "a much longer abstract"
    assert m.cited_by == 10
    assert m.venue == "NeurIPS"  # OpenAlex venue preferred
    assert m.ml_venue
    assert m.published == date(2026, 2, 1)  # earliest
    assert m.affiliations == ["GSK", "Oxford"]  # union, order kept, no duplicates
    assert not m.is_preprint  # published version wins
    assert m.id == "doi:10.1/x"  # identity is never changed by a merge


# --- store: identity and deduplication ----------------------------------------------


def test_first_record_creates_a_publication_under_its_strongest_identifier(
    store: PublicationStore,
) -> None:
    [result] = store.upsert([record()])
    assert result.created and result.publication_id == "doi:10.1038/s41586-026-0001"
    p = store.get(result.publication_id)
    assert p is not None and p.title == "A virtual cell model"
    assert p.identifiers[Scheme.PMID] == "41000001"


def test_records_sharing_a_pmid_are_one_publication(store: PublicationStore) -> None:
    [first] = store.upsert([record()])
    [second] = store.upsert([pubmed()])
    assert not second.created and second.publication_id == first.publication_id
    assert store.count() == 1
    assert store.sources_of(first.publication_id) == {Source.EUROPEPMC, Source.PUBMED}


def test_later_record_can_bridge_to_an_earlier_one(store: PublicationStore) -> None:
    # PubMed first (PMID only), then Europe PMC adds the DOI to the same work.
    [first] = store.upsert([pubmed()])
    assert first.publication_id == "pmid:41000001"
    [second] = store.upsert([record()])
    assert second.publication_id == "pmid:41000001"  # the id never changes
    found = store.resolve("doi:10.1038/S41586-026-0001")
    assert found is not None and found.id == "pmid:41000001"


def test_preprint_and_journal_version_stay_separate(store: PublicationStore) -> None:
    arxiv = record(
        source=Source.ARXIV,
        source_id="2401.01234",
        identifiers={Scheme.ARXIV: "2401.01234"},
        title="A virtual cell model",  # same title: titles are never used to merge
    )
    store.upsert([arxiv, record()])
    assert store.count() == 2


def test_identifiers_owned_elsewhere_are_reported_not_merged(
    store: PublicationStore,
) -> None:
    store.upsert([pubmed("111"), pubmed("222", title="Another work")])
    bridge = record(
        source=Source.SEMANTIC_SCHOLAR,
        source_id="a" * 40,
        identifiers={Scheme.PMID: "111", Scheme.PMCID: "PMC222", Scheme.S2: "a" * 40},
    )
    store.upsert([record(source_id="MED/x", identifiers={Scheme.PMCID: "PMC222"})])
    [result] = store.upsert([bridge])
    assert result.publication_id == "pmid:111"
    assert result.conflicts == ("pmcid:PMC222",)
    assert store.count() == 3  # nothing was merged


def test_a_second_different_doi_is_a_conflict(store: PublicationStore) -> None:
    store.upsert([record()])
    other_doi = record(
        source=Source.OPENALEX,
        source_id="W1",
        identifiers={
            Scheme.PMID: "41000001",
            Scheme.DOI: "10.1101/2025.01.01.000001",
            Scheme.OPENALEX: "W1",
        },
    )
    [result] = store.upsert([other_doi])
    assert result.conflicts == ("doi:10.1101/2025.01.01.000001",)
    p = store.get(result.publication_id)
    assert p is not None and p.identifiers[Scheme.DOI] == "10.1038/s41586-026-0001"
    assert p.identifiers[Scheme.OPENALEX] == "W1"
    assert store.resolve("doi:10.1101/2025.01.01.000001") is None


def test_refetching_a_record_is_idempotent(store: PublicationStore) -> None:
    store.upsert([record()])
    later = datetime(2026, 12, 8, tzinfo=UTC)
    [again] = store.upsert([record(cited_by=7, retrieved_at=later)])
    assert not again.created and store.count() == 1
    p = store.get(again.publication_id)
    assert p is not None and p.cited_by == 7
    [prov] = store.source_records(again.publication_id)
    assert prov["first_retrieved"] == "2026-12-01T00:00:00+00:00"
    assert prov["last_retrieved"] == "2026-12-08T00:00:00+00:00"


def test_raw_payload_is_kept_for_provenance(store: PublicationStore) -> None:
    [r] = store.upsert([record(), pubmed()])[:1]
    records = store.source_records(r.publication_id)
    assert [(x["source"], x["raw"]) for x in records] == [
        ("europepmc", {"id": "41000001", "source": "MED"}),
        ("pubmed", {"uid": "41000001"}),
    ]


def test_failed_batch_writes_nothing(store: PublicationStore) -> None:
    def batch() -> Any:
        yield record()
        raise RuntimeError("network dropped mid-batch")

    with pytest.raises(RuntimeError):
        store.upsert(batch())
    assert store.count() == 0


def test_search_and_citations(store: PublicationStore) -> None:
    store.upsert(
        [
            record(),
            pubmed(
                "5", title="Graph learning for toxicity", published=date(2024, 1, 1)
            ),
        ]
    )
    assert [p.id for p in store.search("virtual cell")] == [
        "doi:10.1038/s41586-026-0001"
    ]
    assert [p.id for p in store.search(start=date(2025, 1, 1))] == [
        "doi:10.1038/s41586-026-0001"
    ]
    changed = store.update_citations({"pmid:5": 9, "doi:10.1038/s41586-026-0001": 1})
    assert changed == 1  # a lagging source never lowers a count
    assert sorted(store.ids()) == ["doi:10.1038/s41586-026-0001", "pmid:5"]


# --- persistence, backup, restore ---------------------------------------------------


def test_store_persists_across_connections(tmp_path: Path) -> None:
    path = tmp_path / "publications.sqlite"
    with PublicationStore(path) as s:
        s.upsert([record()])
    with PublicationStore(path) as s:
        assert s.resolve("pmid:41000001") is not None


def test_backup_rotation_and_restore(tmp_path: Path) -> None:
    db = tmp_path / "publications.sqlite"
    backups = tmp_path / "backups"
    with PublicationStore(db) as s:
        s.upsert([record()])
        for day in range(1, 5):
            snap = s.backup(backups, now=datetime(2026, 11, day, 9), keep=2)
        s.upsert([pubmed("999", title="Later")])
    assert sorted(p.name for p in backups.iterdir()) == [
        "publications-20261103-090000.sqlite",
        "publications-20261104-090000.sqlite",
    ]
    restore(snap, db)
    with PublicationStore(db) as s:
        assert s.count() == 1 and s.resolve("pmid:999") is None


def test_restore_refuses_incompatible_or_missing_files(tmp_path: Path) -> None:
    bogus = tmp_path / "bogus.sqlite"
    sqlite3.connect(str(bogus)).close()
    target = tmp_path / "publications.sqlite"
    with pytest.raises(ValueError, match="not a compatible"):
        restore(bogus, target)
    assert not target.exists()
    with pytest.raises(FileNotFoundError):
        restore(tmp_path / "missing.sqlite", target)


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "publications.sqlite"
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA user_version = 99")
    conn.close()
    with pytest.raises(RuntimeError, match="newer"):
        PublicationStore(path)
