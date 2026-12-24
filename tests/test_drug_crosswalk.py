"""Drug crosswalk: identifier routes only, graph-bounded, ambiguity rejected.

Identifiers below are synthetic test values, not clinical facts.
"""

import importlib.util
import json
from pathlib import Path
from urllib.request import Request

import pytest
from lab_biomedical import Reject
from lab_biomedical.drug_crosswalk import parse_drug_crosswalk, therapy_ncit

SNAPSHOT = {
    "ncit": {
        "concepts": {
            "C1": {"name": "A", "CHEBI_ID": "CHEBI:10", "FDA_UNII_Code": "U1"},
            "C2": {"name": "B", "FDA_UNII_Code": "U2"},
            "C3": {"name": "C", "FDA_UNII_Code": "U3"},
            "C4": {"name": "D", "CHEBI_ID": "CHEBI:40", "FDA_UNII_Code": "U4"},
            "C5": {"name": "E"},
        }
    },
    "wikidata": {
        "rows": [
            {"unii": "U1", "item": "Q1", "chebi": "10", "drugbank": "DB1"},
            {"unii": "U2", "item": "Q2", "pubchem": "20"},
            {"unii": "U3", "item": "Q3", "chebi": "30"},
            {"unii": "U4", "item": "Q4", "drugbank": "DB4"},
        ]
    },
}
SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "projects/biomedical-knowledge-graph/fetch_drug_crosswalk.py"
)
spec = importlib.util.spec_from_file_location("fetch_drug_crosswalk", SCRIPT)
assert spec and spec.loader
fetch_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_module)
THERAPIES = {f"CIViC.therapy:{n}": f"C{n}" for n in range(1, 6)}


def run(known: set[str]) -> tuple[list, list[Reject]]:
    rejects: list[Reject] = []
    rows = list(parse_drug_crosswalk(SNAPSHOT, THERAPIES, known, "2026-12-24", rejects))
    return rows, rejects


def test_routes_are_recorded_and_agreement_is_one_link():
    rows, rejects = run({"CHEBI:10", "PubChem.compound:20"})
    by_subject = {r.subject: r for r in rows}
    assert by_subject["CIViC.therapy:1"].object == "CHEBI:10"
    assert by_subject["CIViC.therapy:1"].attributes["routes"] == ["ncit", "wikidata"]
    assert by_subject["CIViC.therapy:2"].attributes["routes"] == ["wikidata"]
    assert by_subject["CIViC.therapy:2"].attributes["via"] == ["wikidata:Q2"]
    assert all(r.predicate == "SAME_AS" and r.sign is None for r in rows)
    assert rejects == []


def test_links_only_to_entities_already_in_the_graph():
    rows, _ = run({"CHEBI:10"})
    assert [r.object for r in rows] == ["CHEBI:10"]  # DB1 is reachable but absent


def test_two_graph_entities_for_one_therapy_is_rejected_not_guessed():
    rows, rejects = run({"CHEBI:40", "DrugBank:DB4"})
    assert rows == []
    assert rejects[0].record_id == "CIViC.therapy:4"
    assert "CHEBI:40, DrugBank:DB4" in rejects[0].reason


def test_record_id_and_release_make_assertions_reproducible():
    first, _ = run({"CHEBI:30"})
    second, _ = run({"CHEBI:30"})
    assert first[0].record_id == "NCIt:C3"
    assert [r.id for r in first] == [r.id for r in second]


def test_therapy_ncit_reads_only_therapy_xrefs():
    entities = [
        {"id": "CIViC.therapy:9", "kind": "therapy", "xrefs": ["NCIt:C9"]},
        {"id": "CIViC.therapy:8", "kind": "therapy", "xrefs": []},
        {"id": "CIViC.variant:7", "kind": "variant", "xrefs": ["NCIt:C7"]},
    ]
    assert therapy_ncit(entities) == {"CIViC.therapy:9": "C9"}


def test_snapshot_fetchers_parse_service_responses(monkeypatch):
    monkeypatch.setattr(fetch_module.time, "sleep", lambda _: None)

    def evs(request: Request):
        assert "list=C1" in request.full_url
        return [{"code": "C1", "name": "A", "properties": [
            {"type": "CHEBI_ID", "value": "CHEBI:10"},
            {"type": "Synonym", "value": "ignored"}]}]  # fmt: skip

    assert fetch_module.ncit_concepts(["C1"], fetch=evs) == {
        "C1": {"name": "A", "CHEBI_ID": "CHEBI:10"}
    }
    with pytest.raises(RuntimeError, match="no concept"):
        fetch_module.ncit_concepts(["C1", "C2"], fetch=evs)

    def sparql(request: Request):
        assert b"U1" in request.data
        return {"results": {"bindings": [{
            "unii": {"value": "U1"},
            "item": {"value": "http://www.wikidata.org/entity/Q1"},
            "chebi": {"value": "10"}}]}}  # fmt: skip

    assert fetch_module.wikidata_rows(["U1"], fetch=sparql) == [
        {"unii": "U1", "item": "Q1", "chebi": "10"}
    ]
    json.dumps(SNAPSHOT)  # the fixture matches the stored, JSON-serialisable shape
