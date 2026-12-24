"""Structural measures of the entity graph built from processed releases.

Each assertion is collapsed to an undirected link between its two entities.
Reports linked and isolated entities, degree distribution, density,
connected components, sampled shortest paths and reach from a focus entity.

    uv run python projects/biomedical-knowledge-graph/graph_shape.py \
        processed/hgnc/2026-10-06 processed/signor/Oct2026 \
        processed/civic/01-Dec-2026 processed/drug-crosswalk/2026-12-24 \
        --focus UniProt:P00533
"""

import argparse
import json
import random
import statistics
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from lab_storage import LocalStorage

Graph = dict[str, set[str]]


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            yield from (json.loads(line) for line in stream if line.strip())


def build(assertions: Iterable[dict[str, Any]]) -> tuple[Graph, dict[str, int]]:
    """Adjacency sets, with self-links (an entity acting on itself) kept out of
    degree and pairs but counted, and the number of assertions per pair."""
    graph: Graph = defaultdict(set)
    per_pair: Counter[frozenset[str]] = Counter()
    counts = {"assertions": 0, "self_links": 0}
    for row in assertions:
        counts["assertions"] += 1
        subject, obj = row["subject"], row["object"]
        graph[subject]
        graph[obj]
        if subject == obj:
            counts["self_links"] += 1
            continue
        graph[subject].add(obj)
        graph[obj].add(subject)
        per_pair[frozenset((subject, obj))] += 1
    counts["pairs_with_several_assertions"] = sum(1 for n in per_pair.values() if n > 1)
    return dict(graph), counts


def distances(graph: Graph, source: str, cutoff: int | None = None) -> dict[str, int]:
    seen = {source: 0}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        if cutoff is not None and seen[node] >= cutoff:
            continue
        for neighbour in graph[node]:
            if neighbour not in seen:
                seen[neighbour] = seen[node] + 1
                queue.append(neighbour)
    return seen


def components(graph: Graph) -> list[set[str]]:
    remaining = set(graph)
    found = []
    while remaining:
        component = set(distances(graph, next(iter(remaining))))
        remaining -= component
        found.append(component)
    return sorted(found, key=len, reverse=True)


def percentile(values: list[int], share: float) -> int:
    ordered = sorted(values)
    return ordered[int(share * len(ordered))]


def shape(
    graph: Graph, entities: int, focus: str | None, samples: int, seed: int
) -> dict[str, Any]:
    degree = [len(neighbours) for neighbours in graph.values()]
    pairs = sum(degree) // 2
    parts = components(graph)
    largest = parts[0]
    rng = random.Random(seed)
    sources = rng.sample(sorted(largest), min(samples, len(largest)))
    lengths = [d for s in sources for d in distances(graph, s).values() if d > 0]
    result: dict[str, Any] = {
        "entities": entities,
        "linked_entities": len(graph),
        "isolated_entities": entities - len(graph),
        "entity_pairs": pairs,
        "degree": {
            "median": statistics.median(degree),
            "mean": round(statistics.mean(degree), 2),
            "p90": percentile(degree, 0.9),
            "p99": percentile(degree, 0.99),
            "max": max(degree),
        },
        "single_link_entities": sum(1 for d in degree if d == 1),
        "density": pairs / (len(graph) * (len(graph) - 1) / 2),
        "components": len(parts),
        "largest_component": len(largest),
        "second_component": len(parts[1]) if len(parts) > 1 else 0,
        "shortest_path": {
            "median": statistics.median(lengths),
            "mean": round(statistics.mean(lengths), 2),
            "max_observed": max(lengths),
            "sampled_sources": len(sources),
            "seed": seed,
        },
        "top_degree": sorted(graph, key=lambda n: -len(graph[n]))[:8],
    }
    if focus:
        reach = distances(graph, focus, cutoff=4)
        result["within_hops_of_focus"] = {
            k: sum(1 for d in reach.values() if 0 < d <= k) for k in range(1, 5)
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", help="processed/<source>/<release>")
    parser.add_argument("--focus", help="entity id for the reach measure")
    parser.add_argument("--samples", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    storage = LocalStorage()
    directories = [storage.path(key) for key in args.inputs]
    graph, counts = build(
        row for d in directories for row in read_jsonl(d / "assertions.jsonl")
    )
    entities = set(graph)
    for directory in directories:
        entities |= {e["id"] for e in read_jsonl(directory / "entities.jsonl")}
    report = counts | shape(graph, len(entities), args.focus, args.samples, args.seed)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
