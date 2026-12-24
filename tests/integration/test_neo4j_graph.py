"""Neo4j integration tests on a synthetic fixture.

Run only when NEO4J_URI and NEO4J_PASSWORD are set (CI sets them after starting
infra/local/compose.yaml). Every fixture node is namespaced ``Pytest*`` or
``pytest-*`` and cleanup deletes only those, so the tests never wipe real data.
The relationships below are invented test data, not biological claims.
"""

import os
from pathlib import Path

import pytest
from lab_biomedical import Assertion
from lab_biomedical.entities import EntityRecord
from lab_biomedical.graph import (
    apply_schema,
    delete_release,
    export_rows,
    load_rows,
    run_query,
)
from neo4j import GraphDatabase

pytestmark = pytest.mark.neo4j
if not (os.getenv("NEO4J_URI") and os.getenv("NEO4J_PASSWORD")):
    pytest.skip("NEO4J_URI and NEO4J_PASSWORD not set", allow_module_level=True)

PROJECT = Path(__file__).resolve().parents[2] / "projects/clinical-knowledge-graph"
SOURCES = ["pytest-a:r1", "pytest-b:r1"]

FIXTURE = [
    Assertion(
        "PytestGene:1",
        "up-regulates",
        "PytestGene:2",
        "pytest-a",
        "r1",
        "A1",
        '{"pmid": "1"}',
        1,
        {"pmids": ["1"], "taxon": "NCBITaxon:9606", "direct": True},
    ),
    Assertion(
        "PytestGene:2",
        "down-regulates",
        "PytestGene:3",
        "pytest-a",
        "r1",
        "A2",
        '{"pmid": "2"}',
        -1,
    ),
    Assertion(
        "PytestGene:1",
        "down-regulates",
        "PytestGene:2",
        "pytest-b",
        "r1",
        "B1",
        '{"pmid": "3"}',
        -1,
    ),
    Assertion(
        "PytestGene:4",
        "up-regulates",
        "PytestGene:1",
        "pytest-b",
        "r1",
        "B2",
        '{"pmid": "4"}',
        1,
    ),
    Assertion(
        "PytestEvidence:9", "BIOMARKER", "PytestProfile:7", "pytest-b", "r1", "B3", "{}"
    ),
]
ROWS = [assertion.row() for assertion in FIXTURE]
ROWS_WITH_DUPLICATE = ROWS + [FIXTURE[0].row()]

CLEANUP = """
MATCH (src:Source) WHERE src.name STARTS WITH 'pytest-'
OPTIONAL MATCH (a:Assertion)-[:SUPPORTED_BY]->(src)
DETACH DELETE a, src
WITH count(*) AS ignored
MATCH (e:Entity) WHERE e.id STARTS WITH 'Pytest'
DETACH DELETE e
"""
COUNTS = """
MATCH (a:Assertion) WHERE a.source STARTS WITH 'pytest-'
OPTIONAL MATCH (a)-[:SUBJECT]->(s:Entity)
OPTIONAL MATCH (a)-[:OBJECT]->(o:Entity)
OPTIONAL MATCH (a)-[r:SUPPORTED_BY]->(src:Source)
WITH a, count(DISTINCT s) AS subjects, count(DISTINCT o) AS objects, count(DISTINCT r) AS supports
RETURN count(a) AS assertions, min(subjects) AS min_s, max(subjects) AS max_s,
       min(objects) AS min_o, max(objects) AS max_o, min(supports) AS min_r, max(supports) AS max_r
"""


def query_text(name: str) -> str:
    return (PROJECT / "queries" / name).read_text()


@pytest.fixture(scope="module")
def driver():
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=("neo4j", os.environ["NEO4J_PASSWORD"])
    ) as connection:
        connection.verify_connectivity()
        yield connection


@pytest.fixture
def loaded(driver):
    driver.execute_query(CLEANUP)
    apply_schema(driver, (PROJECT / "schema.cypher").read_text())
    load_rows(
        driver,
        (PROJECT / "upsert.cypher").read_text(),
        ROWS_WITH_DUPLICATE,
        batch_size=2,
    )
    yield driver
    driver.execute_query(CLEANUP)


def counts(driver) -> dict:
    (row,) = run_query(driver, COUNTS)
    entities = run_query(
        driver, "MATCH (e:Entity) WHERE e.id STARTS WITH 'Pytest' RETURN count(e) AS n"
    )
    return row | {"entities": entities[0]["n"]}


def test_schema_constraints_exist(loaded):
    names = {row["name"] for row in run_query(loaded, "SHOW CONSTRAINTS YIELD name")}
    assert {"entity_id", "assertion_id", "source_id"} <= names


def test_each_assertion_links_one_subject_object_and_source(loaded):
    assert counts(loaded) == {
        "assertions": 5,  # the duplicate row merged into its original
        "min_s": 1,
        "max_s": 1,
        "min_o": 1,
        "max_o": 1,
        "min_r": 1,
        "max_r": 1,
        "entities": 6,
    }


def test_reingestion_is_idempotent(loaded):
    before = counts(loaded)
    load_rows(loaded, (PROJECT / "upsert.cypher").read_text(), ROWS_WITH_DUPLICATE)
    assert counts(loaded) == before


def test_neighbourhood_keeps_direction_sign_and_evidence(loaded):
    rows = run_query(
        loaded, query_text("neighbourhood.cypher"), {"entity_id": "PytestGene:1"}
    )
    summary = [
        (r["direction"], r["neighbour"], r["sign"], r["source"], r["record_id"])
        for r in rows
    ]
    assert summary == [
        ("downstream", "PytestGene:2", 1, "pytest-a:r1", "A1"),
        ("downstream", "PytestGene:2", -1, "pytest-b:r1", "B1"),
        ("upstream", "PytestGene:4", 1, "pytest-b:r1", "B2"),
    ]


def test_conflicting_signs_are_kept_and_reported(loaded):
    rows = run_query(loaded, query_text("conflicts.cypher"))
    fixture_rows = [r for r in rows if r["subject"].startswith("Pytest")]
    assert [(r["subject"], r["object"], sorted(r["signs"])) for r in fixture_rows] == [
        ("PytestGene:1", "PytestGene:2", [-1, 1])
    ]
    assert len(fixture_rows[0]["assertions"]) == 2


def test_export_round_trips_canonical_rows(loaded):
    exported = export_rows(loaded, query_text("export.cypher"), SOURCES)
    assert exported == sorted(ROWS, key=lambda row: row["id"])
    only_a = export_rows(loaded, query_text("export.cypher"), ["pytest-a:r1"])
    assert {row["record_id"] for row in only_a} == {"A1", "A2"}


def test_entity_attributes_attach_without_new_nodes(loaded):
    before = counts(loaded)
    attributes = EntityRecord(
        "PytestGene:1", "gene", "PG1", "pytest-a", "r1", synonyms=("OLD1",)
    )
    load_rows(
        loaded,
        (PROJECT / "upsert_entities.cypher").read_text(),
        [attributes.row(), attributes.row()],
    )
    assert counts(loaded) == before
    (row,) = run_query(
        loaded,
        "MATCH (e:Entity {id: 'PytestGene:1'}) "
        "RETURN e.label AS label, e.kind AS kind, e.synonyms AS synonyms",
    )
    assert row == {"label": "PG1", "kind": "gene", "synonyms": ["OLD1"]}


def test_replacing_a_release_removes_stale_assertions(loaded):
    renormalised = Assertion(
        "PytestGene:1",
        "up-regulates",
        "PytestGene:2",
        "pytest-a",
        "r1",
        "A1",
        '{"pmid": "1", "species": "9606"}',
        1,
    )
    assert delete_release(loaded, "pytest-a:r1") == 2
    load_rows(loaded, (PROJECT / "upsert.cypher").read_text(), [renormalised.row()])
    exported = export_rows(loaded, query_text("export.cypher"), ["pytest-a:r1"])
    assert exported == [renormalised.row()]
    other = export_rows(loaded, query_text("export.cypher"), ["pytest-b:r1"])
    assert len(other) == 3


def test_clinical_projection_keeps_combinations_flagged(driver):
    """CIViC-shaped fixture with every id moved into the Pytest namespace."""
    from lab_biomedical.civic import parse_civic
    from test_biomedical_adapters import ENTREZ, RELEASE, THERAPIES

    rows = []
    for assertion in parse_civic(RELEASE, THERAPIES, ENTREZ, "r1", []):
        row = assertion.row()
        row |= {"subject": "Pytest" + row["subject"], "object": "Pytest" + row["object"],
                "source": "pytest-civic"}  # fmt: skip
        rows.append(row)
    driver.execute_query(CLEANUP)
    try:
        apply_schema(driver, (PROJECT / "schema.cypher").read_text())
        load_rows(driver, (PROJECT / "upsert.cypher").read_text(), rows)
        projected = run_query(
            driver,
            query_text("clinical_projection.cypher"),
            {
                "source": "pytest-civic",
                "evidence_types": ["Predictive"],
                "levels": ["B"],
            },
        )
        assert [
            (r["therapy"], r["evidence_items"], r["in_combination"]) for r in projected
        ] == [
            ("PytestCIViC.therapy:7", 1, True),
            ("PytestCIViC.therapy:8", 1, True),
        ]
        assert projected[0]["diseases"] == ["PytestDOID:1324"]
    finally:
        driver.execute_query(CLEANUP)
