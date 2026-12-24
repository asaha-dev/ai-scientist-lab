"""Adapter for a staged OmniPath interactions TSV."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion


def parse_omnipath(path: Path, release: str) -> Iterator[Assertion]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {
            "source",
            "target",
            "is_directed",
            "is_stimulation",
            "is_inhibition",
            "sources",
            "references",
        }
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected OmniPath schema")
        for row in reader:
            directed = row["is_directed"].lower() in {"1", "true"}
            positive = row["is_stimulation"].lower() in {"1", "true"}
            negative = row["is_inhibition"].lower() in {"1", "true"}
            sign = (
                (1 if positive else -1) if directed and positive != negative else None
            )
            context = json.dumps(row, sort_keys=True)
            yield Assertion(
                subject="UniProt:" + row["source"],
                predicate="directed_interaction" if directed else "interaction",
                object="UniProt:" + row["target"],
                source="OmniPath",
                release=release,
                record_id=f"row-{reader.line_num}",
                context=context,
                sign=sign,
            )
