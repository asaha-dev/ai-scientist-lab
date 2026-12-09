"""Adapter for a staged CIViC evidence TSV; retain clinical context."""
import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion


def parse_civic(path: Path, release: str) -> Iterator[Assertion]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"evidence_id", "molecular_profile_id", "disease", "evidence_type", "evidence_direction", "significance"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected CIViC evidence schema")
        for row in reader:
            if not row["evidence_id"] or not row["molecular_profile_id"] or not row["disease"]:
                raise ValueError(f"Missing evidence identity on line {reader.line_num}")
            disease_id = row.get("doid", "").strip()
            disease = ("DOID:" + disease_id.removeprefix("DOID:")) if disease_id else "CIViC-disease-label:" + row["disease"]
            yield Assertion(
                subject="CIViC-molecular-profile:" + row["molecular_profile_id"],
                predicate="clinical_evidence",
                object=disease,
                source="CIViC",
                release=release,
                record_id=row["evidence_id"],
                context=json.dumps(row, sort_keys=True),
            )
