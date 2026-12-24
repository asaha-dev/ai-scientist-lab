"""Load canonical assertion JSONL into Neo4j in bounded batches."""

import argparse
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lab_biomedical.graph import apply_schema, delete_release, load_rows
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
    parser.add_argument("--entities", help="optional entity-attribute JSONL key")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="delete existing assertions of the file's source releases first",
    )
    args = parser.parse_args()
    with GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
    ) as driver:
        driver.verify_connectivity()
        apply_schema(driver, (ROOT / "schema.cypher").read_text())
        path = LocalStorage().path(args.key)
        if args.replace:
            releases = {f"{r['source']}:{r['release']}" for r in read_jsonl(path)}
            for source_id in sorted(releases):
                deleted = delete_release(driver, source_id)
                print(f"Deleted {deleted} existing assertions of {source_id}")
        sent = load_rows(
            driver,
            (ROOT / "upsert.cypher").read_text(),
            read_jsonl(path),
            args.batch_size,
        )
        if args.entities:
            described = load_rows(
                driver,
                (ROOT / "upsert_entities.cypher").read_text(),
                read_jsonl(LocalStorage().path(args.entities)),
                args.batch_size,
            )
            print(f"Set attributes on {described} entities from {args.entities}")
    print(f"Merged {sent} assertion rows from {args.key}")


if __name__ == "__main__":
    main()
