"""Build gene-to-protein links from an archived HGNC complete-set TSV."""
import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion
from lab_biomedical.identifiers import normalize_identifier


def parse_hgnc(path: Path, release: str) -> Iterator[Assertion]:
    if not release.strip():
        raise ValueError("Release required")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"hgnc_id", "symbol", "status", "uniprot_ids"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected HGNC schema")
        for row in reader:
            if row["status"] != "Approved":
                continue
            gene = normalize_identifier(row["hgnc_id"])
            for protein in row["uniprot_ids"].split("|"):
                if protein.strip():
                    yield Assertion(
                        subject=gene,
                        predicate="ENCODES",
                        object=normalize_identifier("UniProt:" + protein),
                        source="HGNC",
                        release=release,
                        record_id=gene,
                        context=json.dumps({"symbol": row["symbol"], "mapping": "uniprot_ids"}),
                    )
