"""Write a data-quality report for one staged source release.

Reports are evidence for readiness level D3: they quantify coverage, malformed
or ambiguous identifiers and unrepresentable records rather than hiding them.
Assertion-level sources are profiled from their exported JSONL (run
export_assertions.py first); HGNC is also profiled from its raw file.
"""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lab_biomedical.civic import profile_civic
from lab_biomedical.hgnc import profile_hgnc
from lab_biomedical.quality import base_accession, profile_assertions
from lab_storage import LocalStorage
from validate_sources import SOURCES

FOCUS = "UniProt:P00533"  # EGFR protein, the first use case


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            yield from (json.loads(line) for line in stream if line.strip())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=SOURCES)
    parser.add_argument("--hgnc-release", default=SOURCES["hgnc"][1])
    args = parser.parse_args()
    _, release, filename = SOURCES[args.source]
    storage = LocalStorage()
    processed = storage.path(f"processed/{args.source}/{release}")
    if not (processed / "assertions.jsonl").exists():
        raise SystemExit(f"Run export_assertions.py for {args.source} {release} first")
    hgnc = storage.path(f"processed/hgnc/{args.hgnc_release}/assertions.jsonl")
    mapped = {base_accession(r["object"]) for r in read_jsonl(hgnc)} or None
    report: dict[str, Any] = {
        "source": args.source,
        "release": release,
        "file": filename,
    }
    if args.source == "hgnc":
        report |= profile_hgnc(storage.path(f"raw/hgnc/{release}/{filename}"))
    if args.source == "civic":
        report["civic_profile"] = profile_civic(
            list(read_jsonl(processed / "assertions.jsonl")),
            list(read_jsonl(processed / "entities.jsonl")),
        )
    report["assertion_profile"] = profile_assertions(
        read_jsonl(processed / "assertions.jsonl"),
        read_jsonl(processed / "rejects.jsonl"),
        mapped,
        FOCUS,
    )
    target = storage.path(
        f"results/biomedical-knowledge-graph/quality/{args.source}-{release}.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
