"""SQLite store for the publications data product (databases/publications.sqlite).

Three tables keep the layers apart:

- ``source_records``: one row per (source, source id), with the raw payload and
  retrieval times, so every publication can be traced back to what each source
  returned;
- ``publications``: the normalised record that consumers read;
- ``publication_identifiers``: every known identifier, each owned by exactly one
  publication.

A record joins an existing publication only through an exact identifier. If its
identifiers point at two different publications, the two are not merged: the
record joins the one matched by its strongest identifier, and the identifiers
already owned elsewhere are reported as conflicts. A publication holds at most
one value per scheme, so a second, different DOI is reported rather than added.
"""

import json
import sqlite3
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from lab_storage import backup_sqlite

from lab_publications.identifiers import (
    PRIORITY,
    Scheme,
    format_identifier,
    parse_identifier,
    primary,
)
from lab_publications.schema import (
    Publication,
    Source,
    SourceRecord,
    from_record,
    merge,
)

SCHEMA_VERSION = 1
PRODUCT = "publications"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS publications (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    abstract     TEXT NOT NULL,
    published    TEXT,              -- ISO date, when known
    venue        TEXT NOT NULL,
    cited_by     INTEGER NOT NULL,
    url          TEXT NOT NULL,
    is_preprint  INTEGER NOT NULL,
    ml_venue     INTEGER NOT NULL,
    authors      TEXT NOT NULL,     -- JSON list
    affiliations TEXT NOT NULL,     -- JSON list of raw strings
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS publication_identifiers (
    scheme         TEXT NOT NULL,
    value          TEXT NOT NULL,
    publication_id TEXT NOT NULL REFERENCES publications(id),
    PRIMARY KEY (scheme, value),
    UNIQUE (publication_id, scheme)
);
CREATE TABLE IF NOT EXISTS source_records (
    source          TEXT NOT NULL,
    source_id       TEXT NOT NULL,
    publication_id  TEXT NOT NULL REFERENCES publications(id),
    identifiers     TEXT NOT NULL,  -- JSON {scheme: value} as the source gave them
    first_retrieved TEXT NOT NULL,
    last_retrieved  TEXT NOT NULL,
    raw             TEXT NOT NULL,  -- latest payload, JSON
    PRIMARY KEY (source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_publications_published ON publications(published);
CREATE INDEX IF NOT EXISTS idx_source_records_publication
    ON source_records(publication_id);
"""


def restore(backup: Path, target: Path) -> None:
    """Replace the store at ``target`` with the snapshot at ``backup``.

    Checks the snapshot is a publication store of a compatible schema version
    before touching ``target``. Close any store open on ``target`` first.
    """
    if not backup.is_file():
        raise FileNotFoundError(f"no backup at {backup}")
    if target.exists() and backup.resolve() == target.resolve():
        raise ValueError("backup and target are the same file")
    source = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
    try:
        (version,) = source.execute("PRAGMA user_version").fetchone()
        has_table = source.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'publications'"
        ).fetchone()
        if not has_table or not 1 <= version <= SCHEMA_VERSION:
            raise ValueError(
                f"{backup} is not a compatible publication store (v{version})"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        dest = sqlite3.connect(str(target))
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()


@dataclass(frozen=True)
class Upserted:
    """Outcome of storing one source record."""

    publication_id: str
    created: bool
    conflicts: tuple[str, ...] = field(default=())  # identifiers not attached


class PublicationStore:
    """One SQLite file. Use as a context manager."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def _migrate(self) -> None:
        (version,) = self._conn.execute("PRAGMA user_version").fetchone()
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"publication store v{version} is newer than this code "
                f"(v{SCHEMA_VERSION})"
            )
        self._conn.executescript(_SCHEMA)
        self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._conn:  # commits on success, rolls back on any exception
            yield self._conn

    # --- writes -------------------------------------------------------------------

    def upsert(self, records: Iterable[SourceRecord]) -> list[Upserted]:
        """Store source records and fold them into publications. All-or-nothing."""
        with self._transaction():
            return [self._upsert_one(record) for record in records]

    def _upsert_one(self, record: SourceRecord) -> Upserted:
        owners = self._owners(record.identifiers)
        now = record.retrieved_at.isoformat()
        if not owners:
            scheme, value = primary(record.identifiers)
            publication = from_record(format_identifier(scheme, value), record)
            created = True
        else:
            target = next(owners[s] for s in PRIORITY if s in owners)
            existing = self.get(target)
            if existing is None:  # pragma: no cover - guarded by foreign keys
                raise RuntimeError(f"identifier points at missing publication {target}")
            publication = merge(existing, record)
            created = False
        accepted, conflicts = self._claimable(publication, record.identifiers, owners)
        publication = publication.model_copy(
            update={"identifiers": {**publication.identifiers, **accepted}}
        )
        self._write_publication(publication, now, created)
        self._conn.executemany(
            "INSERT OR IGNORE INTO publication_identifiers VALUES (?, ?, ?)",
            [(s.value, v, publication.id) for s, v in publication.identifiers.items()],
        )
        self._conn.execute(
            """INSERT INTO source_records VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(source, source_id) DO UPDATE SET
                 publication_id=excluded.publication_id,
                 identifiers=excluded.identifiers,
                 last_retrieved=excluded.last_retrieved,
                 raw=excluded.raw""",
            (
                record.source.value,
                record.source_id,
                publication.id,
                json.dumps({s.value: v for s, v in record.identifiers.items()}),
                now,
                now,
                json.dumps(record.raw, sort_keys=True, default=str),
            ),
        )
        return Upserted(publication.id, created, tuple(conflicts))

    def _owners(self, identifiers: Mapping[Scheme, str]) -> dict[Scheme, str]:
        owners: dict[Scheme, str] = {}
        for scheme, value in identifiers.items():
            row = self._conn.execute(
                "SELECT publication_id FROM publication_identifiers "
                "WHERE scheme = ? AND value = ?",
                (scheme.value, value),
            ).fetchone()
            if row:
                owners[scheme] = row["publication_id"]
        return owners

    def _claimable(
        self,
        publication: Publication,
        identifiers: Mapping[Scheme, str],
        owners: Mapping[Scheme, str],
    ) -> tuple[dict[Scheme, str], list[str]]:
        accepted: dict[Scheme, str] = {}
        conflicts: list[str] = []
        for scheme, value in identifiers.items():
            owner = owners.get(scheme)
            held = publication.identifiers.get(scheme)
            if (
                owner is not None
                and owner != publication.id
                or held is not None
                and held != value
            ):
                conflicts.append(format_identifier(scheme, value))
            else:
                accepted[scheme] = value
        return accepted, conflicts

    def _write_publication(self, p: Publication, now: str, created: bool) -> None:
        row = _to_row(p) | {"now": now}
        if created:
            self._conn.execute(
                """INSERT INTO publications VALUES
                   (:id, :title, :abstract, :published, :venue, :cited_by, :url,
                    :is_preprint, :ml_venue, :authors, :affiliations, :now, :now)""",
                row,
            )
        else:
            self._conn.execute(
                """UPDATE publications SET title=:title, abstract=:abstract,
                     published=:published, venue=:venue, cited_by=:cited_by,
                     url=:url, is_preprint=:is_preprint, ml_venue=:ml_venue,
                     authors=:authors, affiliations=:affiliations, updated_at=:now
                   WHERE id=:id""",
                row,
            )

    def update_citations(self, counts: Mapping[str, int]) -> int:
        """Apply refreshed citation counts by publication id; never lowers a count."""
        with self._transaction() as conn:
            changed = conn.executemany(
                "UPDATE publications SET cited_by = ? WHERE id = ? AND cited_by < ?",
                [(n, pid, n) for pid, n in counts.items()],
            ).rowcount
        return max(changed, 0)

    def backup(self, backup_dir: Path, now: datetime, keep: int = 5) -> Path:
        """Snapshot into ``backup_dir`` with the online backup API; keep the newest."""
        if keep < 1:
            raise ValueError("keep must be at least 1")
        self._conn.commit()
        dest = backup_sqlite(
            Path(self.path), backup_dir / f"{PRODUCT}-{now:%Y%m%d-%H%M%S}.sqlite"
        )
        snapshots = sorted(backup_dir.glob(f"{PRODUCT}-*.sqlite"))
        for old in snapshots[:-keep]:
            old.unlink()
        return dest

    # --- reads --------------------------------------------------------------------

    def get(self, publication_id: str) -> Publication | None:
        row = self._conn.execute(
            "SELECT * FROM publications WHERE id = ?", (publication_id,)
        ).fetchone()
        return self._from_row(row) if row else None

    def get_many(self, ids: Iterable[str]) -> dict[str, Publication]:
        found: dict[str, Publication] = {}
        wanted = list(dict.fromkeys(ids))
        for i in range(0, len(wanted), 500):  # SQLite caps bound parameters
            chunk = wanted[i : i + 500]
            marks = ",".join("?" * len(chunk))
            for row in self._conn.execute(
                f"SELECT * FROM publications WHERE id IN ({marks})", chunk
            ):
                found[row["id"]] = self._from_row(row)
        return found

    def resolve(self, identifier: str) -> Publication | None:
        """Look a publication up by any identifier, e.g. ``pmid:123``."""
        scheme, value = parse_identifier(identifier)
        row = self._conn.execute(
            "SELECT publication_id FROM publication_identifiers "
            "WHERE scheme = ? AND value = ?",
            (scheme.value, value),
        ).fetchone()
        return self.get(row["publication_id"]) if row else None

    def search(
        self,
        text: str | None = None,
        *,
        start: date | None = None,
        end: date | None = None,
        limit: int = 100,
    ) -> list[Publication]:
        """Publications whose title or abstract contains ``text``, newest first."""
        clauses, params = [], []
        if text:
            clauses.append("(title LIKE ? OR abstract LIKE ?)")
            params += [f"%{text}%", f"%{text}%"]
        if start:
            clauses.append("published >= ?")
            params.append(start.isoformat())
        if end:
            clauses.append("published <= ?")
            params.append(end.isoformat())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM publications {where} "
            "ORDER BY published DESC NULLS LAST, id LIMIT ?",
            (*params, limit),
        )
        return [self._from_row(r) for r in rows]

    def ids(self) -> list[str]:
        return [r["id"] for r in self._conn.execute("SELECT id FROM publications")]

    def count(self) -> int:
        (n,) = self._conn.execute("SELECT count(*) FROM publications").fetchone()
        return int(n)

    def sources_of(self, publication_id: str) -> set[Source]:
        rows = self._conn.execute(
            "SELECT source FROM source_records WHERE publication_id = ?",
            (publication_id,),
        )
        return {Source(r["source"]) for r in rows}

    def source_records(self, publication_id: str) -> list[dict[str, Any]]:
        """Provenance: every source record behind a publication, raw payload included."""
        rows = self._conn.execute(
            "SELECT * FROM source_records WHERE publication_id = ? "
            "ORDER BY source, source_id",
            (publication_id,),
        )
        return [
            dict(r)
            | {"identifiers": json.loads(r["identifiers"])}
            | {"raw": json.loads(r["raw"])}
            for r in rows
        ]

    def _identifiers(self, publication_id: str) -> dict[Scheme, str]:
        rows = self._conn.execute(
            "SELECT scheme, value FROM publication_identifiers WHERE publication_id = ?",
            (publication_id,),
        )
        return {Scheme(r["scheme"]): r["value"] for r in rows}

    def _from_row(self, row: sqlite3.Row) -> Publication:
        return Publication(
            id=row["id"],
            identifiers=self._identifiers(row["id"]),
            title=row["title"],
            abstract=row["abstract"],
            published=date.fromisoformat(row["published"])
            if row["published"]
            else None,
            venue=row["venue"],
            cited_by=row["cited_by"],
            url=row["url"],
            is_preprint=bool(row["is_preprint"]),
            ml_venue=bool(row["ml_venue"]),
            authors=json.loads(row["authors"]),
            affiliations=json.loads(row["affiliations"]),
        )


def _to_row(p: Publication) -> dict[str, object]:
    return {
        "id": p.id,
        "title": p.title,
        "abstract": p.abstract,
        "published": p.published.isoformat() if p.published else None,
        "venue": p.venue,
        "cited_by": p.cited_by,
        "url": p.url,
        "is_preprint": int(p.is_preprint),
        "ml_venue": int(p.ml_venue),
        "authors": json.dumps(p.authors),
        "affiliations": json.dumps(p.affiliations),
    }
