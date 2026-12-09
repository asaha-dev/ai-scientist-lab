"""Load canonical assertion JSONL into Neo4j in bounded batches."""
import argparse
import json
import os
from pathlib import Path

from neo4j import GraphDatabase

from lab_storage import LocalStorage


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("key", help="JSONL path relative to shared data root")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    query = (root / "upsert.cypher").read_text()
    constraints = (root / "schema.cypher").read_text().split(";")
    with GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
    ) as driver:
        driver.verify_connectivity()
        for statement in constraints:
            if statement.strip():
                driver.execute_query(statement, database_="neo4j")
        with LocalStorage().path(args.key).open(encoding="utf-8") as stream:
            rows = []
            for line in stream:
                rows.append(json.loads(line))
                if len(rows) == 500:
                    driver.execute_query(query, rows=rows, database_="neo4j")
                    rows = []
            if rows:
                driver.execute_query(query, rows=rows, database_="neo4j")


if __name__ == "__main__":
    main()
