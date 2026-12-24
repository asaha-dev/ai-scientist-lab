"""Export a bounded, licence-checked neighbourhood for the static explorer.

Reads processed assertion and entity JSONL from shared storage. Each input
release must be pinned in datasets/registry.json with redistribution permitted;
anything else (OmniPath, for instance) is refused rather than silently dropped.
The output carries each source's licence and citation for attribution. No
patient data is involved, and nothing here is clinical guidance.
"""

import argparse
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lab_biomedical.subgraph import clinical_layer, conflicting_pairs, neighbourhood
from lab_storage import LocalStorage

REGISTRY = Path(__file__).resolve().parents[2] / "datasets/registry.json"
EDGE_ATTRIBUTES = (
    "evidence_class",
    "mechanism",
    "residue",
    "taxon",
    "taxon_raw",
    "cell_bto",
    "tissue_bto",
    "pmids",
    "other_references",
    "direct",
    "role",
    "profile_logic",
    "fusion_end",
)


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            yield from (json.loads(line) for line in stream if line.strip())


def permitted_release(registry: dict[str, Any], source: str, release: str) -> dict:
    """The registry entry for a pinned, redistributable release, or an error."""
    for entry in registry["datasets"]:
        if entry["id"] == source.lower():
            if Path(entry["storage_key"]).name != release:
                raise SystemExit(f"{source} {release} is not the pinned release")
            if not entry.get("redistribution", "").startswith("permitted"):
                raise SystemExit(
                    f"{source} may not be redistributed: {entry.get('redistribution')}"
                )
            return entry
    raise SystemExit(f"{source} is not in datasets/registry.json")


def node(identifier: str, labels: dict[str, dict[str, Any]], focus: set[str]) -> dict:
    entity = labels.get(identifier, {})
    return {
        "data": {
            "id": identifier,
            "label": entity.get("label") or identifier,
            "kind": entity.get("kind") or identifier.partition(":")[0],
            "focus": identifier in focus,
        }
    }


def to_elements(
    rows: list[dict[str, Any]], labels: dict[str, dict[str, Any]], focus: set[str]
) -> list[dict[str, Any]]:
    conflicts = conflicting_pairs(rows)
    nodes = {}
    edges = []
    for row in rows:
        for identifier in (row["subject"], row["object"]):
            nodes[identifier] = node(identifier, labels, focus)
        attributes = row.get("attributes", {})
        edges.append(
            {
                "data": {
                    "id": "assertion:" + row["id"],
                    "source": row["subject"],
                    "target": row["object"],
                    "predicate": row["predicate"],
                    "sign": row.get("sign"),
                    "provenance": f"{row['source']}:{row['release']}",
                    "record_id": row["record_id"],
                    "conflict": (row["subject"], row["object"]) in conflicts,
                    "layer": "clinical" if row["source"] == "CIViC" else "molecular",
                    **{k: attributes[k] for k in EDGE_ATTRIBUTES if k in attributes},
                }
            }
        )
    return list(nodes.values()) + edges


def projected_elements(
    projected: list[dict[str, Any]], labels: dict[str, dict[str, Any]], focus: set[str]
) -> list[dict[str, Any]]:
    """Profile -> therapy edges, each aggregating its CIViC evidence items."""
    elements = []
    for edge in projected:
        key = "|".join(
            (edge["profile"], edge["therapy"], edge["significance"], edge["direction"])
        )
        levels = sorted(edge["levels"])
        elements += [
            node(edge["profile"], labels, focus),
            node(edge["therapy"], labels, focus),
        ]
        elements.append({"data": {
            "id": "projection:" + hashlib.sha256(key.encode()).hexdigest()[:16],
            "source": edge["profile"], "target": edge["therapy"],
            "predicate": edge["significance"], "direction": edge["direction"], "sign": None,
            "layer": "clinical", "evidence_class": "clinical", "projected": True,
            "provenance": edge["provenance"], "record_id": f"{len(edge['evidence'])} evidence items",
            "evidence_ids": sorted(edge["evidence"], key=int), "levels": levels,
            "diseases": [labels.get(d, {}).get("label", d) for d in edge["diseases"]],
            "pmids": edge["pmids"], "combination": edge["combination"],
            "conflict": edge["conflict"],
        }})  # fmt: skip
    return elements


def merge_linked(
    elements: list[dict[str, Any]], links: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Show a CIViC therapy and its SAME_AS molecular drug as one node.

    Only when both are in the export: the molecular id is kept, the therapy id
    is listed under same_as, and edges are re-pointed. The graph itself keeps
    the two entities and the SAME_AS assertion; this is a display choice.
    """
    present = {e["data"]["id"] for e in elements if "source" not in e["data"]}
    merged = {
        row["subject"]: row["object"]
        for row in links
        if row["predicate"] == "SAME_AS"
        and row["subject"] in present
        and row["object"] in present
    }
    aliases: dict[str, list[str]] = {}
    for therapy, drug in sorted(merged.items()):
        aliases.setdefault(drug, []).append(therapy)
    result = []
    for element in elements:
        data = dict(element["data"])
        if "source" in data:
            data["source"] = merged.get(data["source"], data["source"])
            data["target"] = merged.get(data["target"], data["target"])
        elif data["id"] in merged:
            continue
        elif data["id"] in aliases:
            data["same_as"] = aliases[data["id"]]
        result.append({**element, "data": data})
    return result


def unique_nodes(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first element per node id; Cytoscape rejects duplicate ids."""
    seen: set[str] = set()
    result = []
    for element in elements:
        data = element["data"]
        if "source" not in data:
            if data["id"] in seen:
                continue
            seen.add(data["id"])
        result.append(element)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", help="JSON path relative to the shared data root")
    parser.add_argument(
        "--input",
        action="append",
        required=True,
        help="processed/<source>/<release> directory; repeatable",
    )
    parser.add_argument(
        "--focus",
        action="append",
        required=True,
        help="entity id to centre on; repeatable",
    )
    parser.add_argument(
        "--taxon",
        action="append",
        help="keep only these species (assertions without one are kept)",
    )
    parser.add_argument(
        "--clinical",
        help="processed/civic/<release>: add the clinical layer for the focus genes",
    )
    parser.add_argument(
        "--crosswalk",
        help="processed/drug-crosswalk/<release>: show linked drugs as one node",
    )
    parser.add_argument("--limit", type=int, default=2000)
    args = parser.parse_args()
    storage = LocalStorage()
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    focus = set(args.focus)
    rows: list[dict[str, Any]] = []
    labels: dict[str, dict[str, Any]] = {}
    sources = []
    for key in args.input:
        _, source, release = Path(key).parts[-3:]
        entry = permitted_release(registry, source, release)
        directory = storage.path(key)
        rows += neighbourhood(
            read_jsonl(directory / "assertions.jsonl"),
            focus,
            set(args.taxon) if args.taxon else None,
        )
        for entity in read_jsonl(directory / "entities.jsonl"):
            labels.setdefault(entity["id"], entity)  # first input wins for labels
        sources.append(
            {
                "source": source,
                "release": release,
                "licence": entry["license"],
                "citation": entry["citation"],
                "homepage": entry["source"],
            }
        )
    clinical: list[dict[str, Any]] = []
    if args.clinical:
        _, source, release = Path(args.clinical).parts[-3:]
        entry = permitted_release(registry, source, release)
        directory = storage.path(args.clinical)
        civic_rows = list(read_jsonl(directory / "assertions.jsonl"))
        for entity in read_jsonl(directory / "entities.jsonl"):
            labels.setdefault(entity["id"], entity)
        for gene in sorted(f for f in focus if f.startswith("HGNC:")):
            structure, projected = clinical_layer(civic_rows, gene)
            rows += structure
            clinical += projected
        sources.append(
            {"source": source, "release": release, "licence": entry["license"],
             "citation": entry["citation"], "homepage": entry["source"]}
        )  # fmt: skip
    links: list[dict[str, Any]] = []
    if args.crosswalk:
        _, source, release = Path(args.crosswalk).parts[-3:]
        entry = permitted_release(registry, source, release)
        links = list(read_jsonl(storage.path(args.crosswalk) / "assertions.jsonl"))
        sources.append(
            {"source": source, "release": release, "licence": entry["license"],
             "citation": entry["citation"], "homepage": entry["source"]}
        )  # fmt: skip
    if len(rows) + len(clinical) > args.limit:
        raise SystemExit(
            f"{len(rows)} assertions exceed --limit {args.limit}; narrow the focus"
        )
    document = {
        "notice": "Bounded export of public, redistributable sources. Molecular edges "
        "are single curated assertions; clinical edges summarise CIViC evidence items "
        "for a profile and therapy, in the diseases listed. Neither is clinical "
        "guidance.",
        "focus": sorted(focus),
        "sources": sources,
        "elements": unique_nodes(
            merge_linked(
                to_elements(rows, labels, focus)
                + projected_elements(clinical, labels, focus),
                links,
            )
        ),
    }
    target = storage.path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows)} assertions and {len(clinical)} projected clinical edges")


if __name__ == "__main__":
    main()
