"""Normalize staged releases into shared graph-ready JSONL."""
import argparse
import json

from lab_biomedical.civic import parse_civic
from lab_biomedical.clinical import parse_clinical_evidence
from lab_biomedical.crosswalk import parse_crosswalk
from lab_biomedical.hgnc import parse_hgnc
from lab_biomedical.omnipath import parse_omnipath
from lab_biomedical.signor import parse_signor
from lab_storage import LocalStorage

PARSERS = {"signor": parse_signor, "omnipath": parse_omnipath, "civic": parse_civic, "hgnc": parse_hgnc, "clinical": parse_clinical_evidence, "crosswalk": parse_crosswalk}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=PARSERS)
    parser.add_argument("release")
    parser.add_argument("filename")
    args = parser.parse_args()
    storage = LocalStorage()
    source = storage.path(f"raw/{args.source}/{args.release}/{args.filename}")
    target = storage.path(f"processed/{args.source}/{args.release}/assertions.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            for assertion in PARSERS[args.source](source, args.release):
                stream.write(json.dumps(assertion.row()) + "\n")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
