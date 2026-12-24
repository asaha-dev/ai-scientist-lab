"""Expand staged clinical evidence into contextual, reified relationships."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion


def parse_clinical_evidence(path: Path, release: str) -> Iterator[Assertion]:
    """Read a normalized evidence interchange table, not a raw CIViC export."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {
            "evidence_id",
            "profile_id",
            "disease_id",
            "therapy_ids",
            "evidence_type",
            "direction",
            "significance",
            "status",
        }
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected clinical evidence interchange schema")
        for row in reader:
            if not all(row[key].strip() for key in required - {"therapy_ids"}):
                raise ValueError(f"Incomplete evidence at line {reader.line_num}")
            evidence = "CIViC-evidence:" + row["evidence_id"]
            context = json.dumps(row, sort_keys=True)
            links = [
                ("BIOMARKER", "CIViC-molecular-profile:" + row["profile_id"]),
                ("DISEASE_CONTEXT", row["disease_id"]),
            ]
            links.extend(
                ("THERAPY", therapy.strip())
                for therapy in row["therapy_ids"].split("|")
                if therapy.strip()
            )
            for predicate, target in links:
                yield Assertion(
                    evidence,
                    predicate,
                    target,
                    "CIViC",
                    release,
                    row["evidence_id"],
                    context,
                )
