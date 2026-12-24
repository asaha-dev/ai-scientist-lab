"""graph_shape on a small synthetic graph with known measures."""

import importlib.util
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "projects/biomedical-knowledge-graph/graph_shape.py"
)
spec = importlib.util.spec_from_file_location("graph_shape", SCRIPT)
assert spec and spec.loader
graph_shape = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph_shape)

# a - b - c (a-b asserted twice), d - e, f acting on itself
ROWS = [
    {"subject": "a", "object": "b"},
    {"subject": "b", "object": "a"},
    {"subject": "b", "object": "c"},
    {"subject": "d", "object": "e"},
    {"subject": "f", "object": "f"},
]


def test_build_counts_pairs_and_self_links():
    graph, counts = graph_shape.build(ROWS)
    assert graph["b"] == {"a", "c"} and graph["f"] == set()
    assert counts == {
        "assertions": 5,
        "self_links": 1,
        "pairs_with_several_assertions": 1,
    }


def test_shape_measures():
    graph, _ = graph_shape.build(ROWS)
    report = graph_shape.shape(graph, entities=7, focus="a", samples=10, seed=0)
    assert report["isolated_entities"] == 1  # g has no assertion
    assert report["entity_pairs"] == 3
    assert report["components"] == 3 and report["largest_component"] == 3
    assert report["degree"]["max"] == 2
    assert report["shortest_path"]["max_observed"] == 2
    assert report["within_hops_of_focus"] == {1: 1, 2: 2, 3: 2, 4: 2}
