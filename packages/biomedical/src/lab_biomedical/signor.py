"""Parse a pinned SIGNOR tabular export; preserve original evidence."""
import csv
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion


def parse_signor(path: Path, release: str) -> Iterator[Assertion]:
    if not release.strip():
        raise ValueError("Release required")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"IDA", "DATABASEA", "IDB", "DATABASEB", "EFFECT", "SIGNOR_ID"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected SIGNOR export schema")
        for row in reader:
            if not all(row.get(key, "").strip() for key in required):
                raise ValueError(f"Missing required field on line {reader.line_num}")
            effect = row["EFFECT"].strip().lower()
            sign = 1 if effect.startswith("up-regulates") else -1 if effect.startswith("down-regulates") else None
            context = json_context(row)
            yield Assertion(
                subject=f'{row["DATABASEA"]}:{row["IDA"]}',
                predicate=effect,
                object=f'{row["DATABASEB"]}:{row["IDB"]}',
                source="SIGNOR",
                release=release,
                record_id=row["SIGNOR_ID"],
                context=context,
                sign=sign,
            )


def json_context(row: dict[str, str]) -> str:
    import json

    return json.dumps(row, sort_keys=True)
