"""Load canonical assertion JSONL into Neo4j in bounded batches."""

import argparse
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lab_biomedical.graph import apply_schema, load_rows
from lab_storage import LocalStorage
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parent


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("key", help="JSONL path relative to shared data root")
    parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args()
    with GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
    ) as driver:
        driver.verify_connectivity()
        apply_schema(driver, (ROOT / "schema.cypher").read_text())
        sent = load_rows(
            driver,
            (ROOT / "upsert.cypher").read_text(),
            read_jsonl(LocalStorage().path(args.key)),
            args.batch_size,
        )
    print(f"Merged {sent} assertion rows from {args.key}")


if __name__ == "__main__":
    main()
