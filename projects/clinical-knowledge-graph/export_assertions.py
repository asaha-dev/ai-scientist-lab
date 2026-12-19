"""Normalize staged releases into shared graph-ready JSONL."""
import argparse
import json
from dataclasses import asdict

from lab_biomedical import Reject
from lab_biomedical.civic import parse_civic
from lab_biomedical.clinical import parse_clinical_evidence
from lab_biomedical.crosswalk import parse_crosswalk
from lab_biomedical.hgnc import parse_hgnc, parse_hgnc_genes
from lab_biomedical.omnipath import parse_omnipath
from lab_biomedical.signor import parse_signor, parse_signor_entities
from lab_storage import LocalStorage

# Sources that also describe entities (labels, synonyms, cross-references).
ENTITY_PARSERS = {"hgnc": parse_hgnc_genes, "signor": parse_signor_entities}
# Sources whose adapters record unrepresentable rows instead of aborting.
REJECTING = {"signor": parse_signor}
PARSERS = {"signor": parse_signor, "omnipath": parse_omnipath, "civic": parse_civic, "hgnc": parse_hgnc, "clinical": parse_clinical_evidence, "crosswalk": parse_crosswalk}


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=PARSERS)
    parser.add_argument("release")
    parser.add_argument("filename")
    args = parser.parse_args()
    storage = LocalStorage()
    source = storage.path(f"raw/{args.source}/{args.release}/{args.filename}")
    output = f"processed/{args.source}/{args.release}"
    rejects: list[Reject] = []
    if args.source in REJECTING:
        assertions = REJECTING[args.source](source, args.release, rejects)
    else:
        assertions = PARSERS[args.source](source, args.release)
    write_jsonl(storage.path(f"{output}/assertions.jsonl"), (a.row() for a in assertions))
    write_jsonl(storage.path(f"{output}/rejects.jsonl"), (asdict(r) for r in rejects))
    print(f"{args.source} {args.release}: {len(rejects)} rejected records")
    if args.source in ENTITY_PARSERS:
        records = ENTITY_PARSERS[args.source](source, args.release)
        write_jsonl(
            storage.path(f"{output}/entities.jsonl"), (r.row() for r in records)
        )


if __name__ == "__main__":
    main()
