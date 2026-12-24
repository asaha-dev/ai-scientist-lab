"""Import explicit, reviewed clinical identifier mappings without fuzzy matching."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion

PREDICATES = {"HAS_VARIANT", "HAS_GENE", "HAS_THERAPY", "SAME_AS", "HAS_COMPONENT"}


def parse_crosswalk(path: Path, release: str) -> Iterator[Assertion]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"subject", "predicate", "object", "source", "record_id"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected crosswalk schema")
        for row in reader:
            if row["predicate"] not in PREDICATES:
                raise ValueError(f"Unsupported mapping at line {reader.line_num}")
            yield Assertion(
                subject=row["subject"],
                predicate=row["predicate"],
                object=row["object"],
                source=row["source"],
                release=release,
                record_id=row["record_id"],
                context=json.dumps(row, sort_keys=True),
            )
