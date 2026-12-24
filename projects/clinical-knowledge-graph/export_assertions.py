"""Normalize staged releases into shared graph-ready JSONL.

Most sources are a single file: `export_assertions.py signor Oct2026 Oct2026_release.txt`.
CIViC reads its whole release directory plus a therapy snapshot and HGNC's
Entrez cross-references:
`export_assertions.py civic 01-Dec-2026 --therapies raw/civic/api-2026-12-19/evidence-therapies.json`
The drug crosswalk links exported CIViC therapies to exported molecular-layer
drugs, so it runs after both:
`export_assertions.py drug-crosswalk 2026-12-24 --civic processed/civic/01-Dec-2026 --targets processed/signor/Oct2026`
"""

import argparse
import json
from dataclasses import asdict

from lab_biomedical import Reject
from lab_biomedical.civic import (
    parse_civic,
    parse_civic_entities,
    read_release,
    read_therapy_snapshot,
)
from lab_biomedical.clinical import parse_clinical_evidence
from lab_biomedical.crosswalk import parse_crosswalk
from lab_biomedical.drug_crosswalk import parse_drug_crosswalk, therapy_ncit
from lab_biomedical.hgnc import parse_hgnc, parse_hgnc_genes
from lab_biomedical.omnipath import parse_omnipath
from lab_biomedical.signor import parse_signor, parse_signor_entities
from lab_storage import LocalStorage

# Sources that also describe entities (labels, synonyms, cross-references).
ENTITY_PARSERS = {"hgnc": parse_hgnc_genes, "signor": parse_signor_entities}
# Sources whose adapters record unrepresentable rows instead of aborting.
REJECTING = {"signor": parse_signor}
PARSERS = {
    "signor": parse_signor,
    "omnipath": parse_omnipath,
    "hgnc": parse_hgnc,
    "clinical": parse_clinical_evidence,
    "crosswalk": parse_crosswalk,
}
SOURCES = [*PARSERS, "civic", "drug-crosswalk"]


def write_jsonl(target, rows) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def entrez_to_hgnc(storage: LocalStorage, hgnc_release: str) -> dict[str, str]:
    """NCBI Gene id -> HGNC id from HGNC's own cross-references (exact ids only)."""
    path = storage.path(f"processed/hgnc/{hgnc_release}/entities.jsonl")
    if not path.exists():
        raise SystemExit(f"Export HGNC {hgnc_release} first: {path} is missing")
    mapping = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            entity = json.loads(line)
            for xref in entity["xrefs"]:
                if xref.startswith("NCBIGene:"):
                    mapping[xref.removeprefix("NCBIGene:")] = entity["id"]
    return mapping


def export_civic(storage, release: str, therapies_key: str, hgnc_release: str, rejects):
    data = read_release(storage.path(f"raw/civic/{release}"), release)
    therapies = read_therapy_snapshot(storage.path(therapies_key))
    assertions = parse_civic(
        data, therapies, entrez_to_hgnc(storage, hgnc_release), release, rejects
    )
    return assertions, parse_civic_entities(data, therapies, release)


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        yield from (json.loads(line) for line in stream if line.strip())


def export_drug_crosswalk(
    storage, release: str, civic: str, targets: list[str], rejects
):
    snapshot_path = storage.path(f"raw/drug-crosswalk/{release}/ncit-wikidata.json")
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    therapies = therapy_ncit(read_jsonl(storage.path(f"{civic}/entities.jsonl")))
    known = {
        entity["id"]
        for key in targets
        for entity in read_jsonl(storage.path(f"{key}/entities.jsonl"))
    }
    return parse_drug_crosswalk(snapshot, therapies, known, release, rejects)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=SOURCES)
    parser.add_argument("release")
    parser.add_argument("filename", nargs="?", help="input file (not used for civic)")
    parser.add_argument("--therapies", help="civic: API therapy snapshot key")
    parser.add_argument("--hgnc-release", default="2026-10-06")
    parser.add_argument("--civic", help="drug-crosswalk: processed/civic/<release>")
    parser.add_argument(
        "--targets",
        action="append",
        help="drug-crosswalk: processed/<source>/<release>",
    )
    args = parser.parse_args()
    storage = LocalStorage()
    output = f"processed/{args.source}/{args.release}"
    rejects: list[Reject] = []
    entities = None
    if args.source == "civic":
        if not args.therapies:
            parser.error("civic needs --therapies")
        assertions, entities = export_civic(
            storage, args.release, args.therapies, args.hgnc_release, rejects
        )
    elif args.source == "drug-crosswalk":
        if not (args.civic and args.targets):
            parser.error("drug-crosswalk needs --civic and --targets")
        assertions = list(
            export_drug_crosswalk(
                storage, args.release, args.civic, args.targets, rejects
            )
        )
    else:
        if not args.filename:
            parser.error(f"{args.source} needs a filename")
        source = storage.path(f"raw/{args.source}/{args.release}/{args.filename}")
        if args.source in REJECTING:
            assertions = REJECTING[args.source](source, args.release, rejects)
        else:
            assertions = PARSERS[args.source](source, args.release)
        if args.source in ENTITY_PARSERS:
            entities = ENTITY_PARSERS[args.source](source, args.release)
    write_jsonl(
        storage.path(f"{output}/assertions.jsonl"), (a.row() for a in assertions)
    )
    write_jsonl(storage.path(f"{output}/rejects.jsonl"), (asdict(r) for r in rejects))
    print(f"{args.source} {args.release}: {len(rejects)} rejected records")
    if entities is not None:
        write_jsonl(
            storage.path(f"{output}/entities.jsonl"), (r.row() for r in entities)
        )


if __name__ == "__main__":
    main()
