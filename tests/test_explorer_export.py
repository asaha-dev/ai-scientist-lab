import importlib.util
from pathlib import Path

import pytest
from lab_biomedical import Assertion
from lab_biomedical.subgraph import conflicting_pairs, neighbourhood

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "projects/biomedical-knowledge-graph/export_explorer.py"
)
spec = importlib.util.spec_from_file_location("export_explorer", SCRIPT)
export_explorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export_explorer)

HUMAN = {"taxon": "NCBITaxon:9606"}
MOUSE = {"taxon": "NCBITaxon:10090"}
ROWS = [
    Assertion("UniProt:P1", "up-regulates", "UniProt:F", "s", "r", "1", sign=1, attributes=HUMAN).row(),
    Assertion("UniProt:P1", "down-regulates", "UniProt:F", "s", "r", "2", sign=-1).row(),
    Assertion("UniProt:F", "up-regulates", "UniProt:P2", "s", "r", "3", sign=1, attributes=MOUSE).row(),
    Assertion("UniProt:X", "up-regulates", "UniProt:Y", "s", "r", "4", sign=1).row(),
]  # fmt: skip


def test_neighbourhood_selects_by_identifier_and_keeps_unrecorded_species():
    assert len(neighbourhood(ROWS, {"UniProt:F"})) == 3
    human = neighbourhood(ROWS, {"UniProt:F"}, taxa={"NCBITaxon:9606"})
    assert [r["record_id"] for r in human] == [
        "1",
        "2",
    ]  # mouse dropped, unrecorded kept


def test_conflicting_pairs_need_both_signs():
    assert conflicting_pairs(ROWS) == {("UniProt:P1", "UniProt:F")}


def test_elements_carry_labels_focus_and_conflicts():
    labels = {"UniProt:F": {"label": "FOCUS", "kind": "protein"}}
    elements = export_explorer.to_elements(ROWS[:3], labels, {"UniProt:F"})
    nodes = {e["data"]["id"]: e["data"] for e in elements if "source" not in e["data"]}
    edges = [e["data"] for e in elements if "source" in e["data"]]
    assert nodes["UniProt:F"] == {
        "id": "UniProt:F",
        "label": "FOCUS",
        "kind": "protein",
        "focus": True,
    }
    assert nodes["UniProt:P1"]["label"] == "UniProt:P1"  # falls back to the id
    assert [e["conflict"] for e in edges] == [True, True, False]
    assert edges[0]["taxon"] == "NCBITaxon:9606" and "taxon" not in edges[1]
    assert edges[0]["provenance"] == "s:r"


def test_only_pinned_redistributable_releases_are_exported():
    registry = {"datasets": [
        {"id": "signor", "storage_key": "raw/signor/Oct2026", "redistribution": "permitted with attribution"},
        {"id": "omnipath", "storage_key": "raw/omnipath/w1", "redistribution": "local research use only"},
    ]}  # fmt: skip
    assert (
        export_explorer.permitted_release(registry, "signor", "Oct2026")["id"]
        == "signor"
    )
    with pytest.raises(SystemExit, match="may not be redistributed"):
        export_explorer.permitted_release(registry, "omnipath", "w1")
    with pytest.raises(SystemExit, match="not the pinned release"):
        export_explorer.permitted_release(registry, "signor", "Jul2026")
    with pytest.raises(SystemExit, match="not in datasets/registry.json"):
        export_explorer.permitted_release(registry, "civic", "x")


def test_clinical_layer_projects_evidence_and_skips_excluded_variants():
    from lab_biomedical.civic import parse_civic
    from lab_biomedical.subgraph import clinical_layer
    from test_biomedical_adapters import ENTREZ, RELEASE, THERAPIES

    rows = [a.row() for a in parse_civic(RELEASE, THERAPIES, ENTREZ, "r", [])]
    structure, projected = clinical_layer(rows, "HGNC:3236")
    profiles = {r["subject"] for r in structure if r["predicate"] == "HAS_VARIANT"}
    assert "CIViC.molecular_profile:11" not in profiles  # 'AND NOT EGFR L858R'
    assert profiles == {"CIViC.molecular_profile:10", "CIViC.molecular_profile:12"}
    assert sorted((e["therapy"], e["evidence"]) for e in projected) == [
        ("CIViC.therapy:7", ["1"]),
        ("CIViC.therapy:8", ["1"]),
    ]
    assert all(e["combination"] and e["diseases"] == ["DOID:1324"] for e in projected)
    assert not any(e["conflict"] for e in projected)


def test_projected_edges_join_without_duplicate_nodes():
    projected = [{"profile": "CIViC.molecular_profile:1", "therapy": "CIViC.therapy:2",
                  "significance": "Resistance", "direction": "Supports", "evidence": ["9", "10"],
                  "levels": ["B", "A"], "diseases": ["DOID:1"], "pmids": ["5"],
                  "combination": False, "conflict": False, "provenance": "CIViC:r"}] * 2  # fmt: skip
    labels = {"DOID:1": {"label": "Lung cancer", "kind": "disease"}}
    elements = export_explorer.unique_nodes(
        export_explorer.projected_elements(projected, labels, set())
    )
    node_ids = [e["data"]["id"] for e in elements if "source" not in e["data"]]
    assert len(node_ids) == len(set(node_ids)) == 2
    edge = next(e["data"] for e in elements if "source" in e["data"])
    assert edge["evidence_ids"] == ["9", "10"] and edge["levels"] == ["A", "B"]
    assert edge["diseases"] == ["Lung cancer"] and edge["layer"] == "clinical"


def test_civic_snapshot_follows_cursor_and_surfaces_api_errors():
    spec = importlib.util.spec_from_file_location(
        "fetch_civic_therapies", SCRIPT.parent / "fetch_civic_therapies.py"
    )
    fetcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetcher)
    pages = iter([
        {"data": {"evidenceItems": {"pageInfo": {"hasNextPage": True, "endCursor": "c1"},
                                    "nodes": [{"id": 1}]}}},
        {"data": {"evidenceItems": {"pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [{"id": 2}]}}},
    ])  # fmt: skip
    cursors = []

    def post(payload):
        cursors.append(payload["variables"]["after"])
        return next(pages)

    assert fetcher.fetch_items(post) == [{"id": 1}, {"id": 2}]
    assert cursors == [None, "c1"]
    with pytest.raises(RuntimeError, match="CIViC API error"):
        fetcher.fetch_items(lambda payload: {"errors": ["boom"]})


def test_linked_drug_is_one_node_only_when_both_are_exported():
    elements = [
        {"data": {"id": "CHEBI:1", "label": "drug"}},
        {"data": {"id": "CIViC.therapy:9", "label": "Drug"}},
        {"data": {"id": "CIViC.profile:5", "label": "profile"}},
        {
            "data": {
                "id": "e1",
                "source": "CIViC.profile:5",
                "target": "CIViC.therapy:9",
            }
        },
    ]
    links = [
        {"subject": "CIViC.therapy:9", "predicate": "SAME_AS", "object": "CHEBI:1"},
        {"subject": "CIViC.therapy:8", "predicate": "SAME_AS", "object": "CHEBI:2"},
    ]
    merged = export_explorer.merge_linked(elements, links)
    nodes = {e["data"]["id"]: e["data"] for e in merged if "source" not in e["data"]}
    edge = next(e["data"] for e in merged if "source" in e["data"])
    assert set(nodes) == {"CHEBI:1", "CIViC.profile:5"}
    assert nodes["CHEBI:1"]["same_as"] == ["CIViC.therapy:9"]
    assert edge["target"] == "CHEBI:1"
    assert elements[1]["data"]["id"] == "CIViC.therapy:9"  # input left unmodified
