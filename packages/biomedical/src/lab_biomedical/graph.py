"""Load canonical assertion rows into a property graph and query them back.

The driver is injected (a ``neo4j.Driver`` in practice) so batching and schema
handling can be tested without a database.
"""

from collections.abc import Iterable
from typing import Any, Protocol


class QueryDriver(Protocol):
    def execute_query(
        self, query_: str, parameters_: dict[str, Any] | None = None, **kwargs: Any
    ) -> Any: ...


def schema_statements(text: str) -> list[str]:
    """Split a Cypher schema file on semicolons, dropping blanks and // comments."""
    statements = []
    for chunk in text.split(";"):
        lines = [
            line for line in chunk.splitlines() if not line.strip().startswith("//")
        ]
        statement = "\n".join(lines).strip()
        if statement:
            statements.append(statement)
    return statements


def apply_schema(driver: QueryDriver, text: str, database: str = "neo4j") -> int:
    statements = schema_statements(text)
    for statement in statements:
        driver.execute_query(statement, database_=database)
    return len(statements)


def load_rows(
    driver: QueryDriver,
    upsert: str,
    rows: Iterable[dict[str, Any]],
    batch_size: int = 500,
    database: str = "neo4j",
) -> int:
    """MERGE rows in bounded batches; returns the number of rows sent."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    sent = 0
    batch: list[dict[str, Any]] = []
    for row in rows:
        batch.append(row)
        if len(batch) == batch_size:
            driver.execute_query(upsert, {"rows": batch}, database_=database)
            sent += len(batch)
            batch = []
    if batch:
        driver.execute_query(upsert, {"rows": batch}, database_=database)
        sent += len(batch)
    return sent


DELETE_RELEASE = """
MATCH (a:Assertion)-[:SUPPORTED_BY]->(:Source {id: $source_id})
DETACH DELETE a
RETURN count(a) AS deleted
"""


def delete_release(driver: QueryDriver, source_id: str, database: str = "neo4j") -> int:
    """Remove one release's assertions so a re-normalised export can replace them.

    Entities are kept: other sources and entity attributes may still use them.
    Not atomic with the reload that follows; rerun the load if it fails.
    """
    (row,) = run_query(driver, DELETE_RELEASE, {"source_id": source_id}, database)
    return int(row["deleted"])


def run_query(
    driver: QueryDriver,
    cypher: str,
    parameters: dict[str, Any] | None = None,
    database: str = "neo4j",
) -> list[dict[str, Any]]:
    records, _, _ = driver.execute_query(cypher, parameters or {}, database_=database)
    return [record.data() for record in records]


def export_rows(
    driver: QueryDriver, export_cypher: str, sources: list[str], database: str = "neo4j"
) -> list[dict[str, Any]]:
    """Rebuild canonical assertion rows (as ``Assertion.row()``) for given sources."""
    rows = []
    for record in run_query(driver, export_cypher, {"sources": sources}, database):
        properties = dict(record["assertion"])
        rows.append(
            {
                "id": properties.pop("id"),
                "subject": record["subject"],
                "predicate": properties.pop("predicate"),
                "object": record["object"],
                "source": record["source"],
                "release": record["release"],
                "record_id": record["record_id"],
                "context": properties.pop("context", ""),
                "sign": properties.pop("sign", None),
                "attributes": {
                    key: value
                    for key, value in properties.items()
                    if key not in {"source", "release", "record_id"}
                },
            }
        )
    return rows
