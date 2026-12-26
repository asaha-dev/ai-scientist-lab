"""Technology releases data product (databases/technology-releases.sqlite).

Repositories, blog posts, essays, policy documents and journal feed items:
things released outside the publication indexes. Ids are stable across runs,
``github:<owner>/<repo>`` and ``rss:<first 16 hex of sha1(link)>``, so consumers
can deduplicate against what they have already seen.

Feed items are not resolved to publications even when they link to a paper:
a link is not an identifier, and guessing one would risk false merges.
"""

import hashlib
import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from lab_storage import LocalStorage
from pydantic import BaseModel, ConfigDict, Field

PRODUCT = "technology-releases"
SCHEMA_VERSION = 1


class ReleaseSource(StrEnum):
    GITHUB = "github"
    RSS = "rss"


class Release(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^(github|rss):\S+$")
    source: ReleaseSource
    kind: str = "blog"  # repo | blog | essay | policy | dataset | paper ...
    title: str
    url: str
    publisher: str  # "GitHub / <org>" or the feed's label
    published: date | None = None
    summary: str = ""
    authors: list[str] = []
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    raw: dict[str, Any] = {}


def rss_id(link: str) -> str:
    return "rss:" + hashlib.sha1(link.encode()).hexdigest()[:16]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS releases (
    id              TEXT PRIMARY KEY,
    source          TEXT NOT NULL,
    kind            TEXT NOT NULL,
    title           TEXT NOT NULL,
    url             TEXT NOT NULL,
    publisher       TEXT NOT NULL,
    published       TEXT,
    summary         TEXT NOT NULL,
    authors         TEXT NOT NULL,   -- JSON list
    first_retrieved TEXT NOT NULL,
    last_retrieved  TEXT NOT NULL,
    raw             TEXT NOT NULL    -- latest payload, JSON
);
CREATE INDEX IF NOT EXISTS idx_releases_published ON releases(published);
"""


class ReleaseStore:
    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        (version,) = self._conn.execute("PRAGMA user_version").fetchone()
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"release store v{version} is newer than this code")
        self._conn.executescript(_SCHEMA)
        self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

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

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._conn:
            yield self._conn

    def upsert(self, releases: Iterable[Release]) -> int:
        """Insert or refresh releases; returns how many were new. All-or-nothing."""
        new = 0
        with self._transaction() as conn:
            for r in releases:
                exists = conn.execute(
                    "SELECT 1 FROM releases WHERE id = ?", (r.id,)
                ).fetchone()
                new += exists is None
                now = r.retrieved_at.isoformat()
                conn.execute(
                    """INSERT INTO releases VALUES
                       (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                         kind=excluded.kind, title=excluded.title, url=excluded.url,
                         publisher=excluded.publisher, published=excluded.published,
                         summary=excluded.summary, authors=excluded.authors,
                         last_retrieved=excluded.last_retrieved, raw=excluded.raw""",
                    (
                        r.id,
                        r.source.value,
                        r.kind,
                        r.title,
                        r.url,
                        r.publisher,
                        r.published.isoformat() if r.published else None,
                        r.summary,
                        json.dumps(r.authors),
                        now,
                        now,
                        json.dumps(r.raw, sort_keys=True, default=str),
                    ),
                )
        return new

    def get(self, release_id: str) -> Release | None:
        row = self._conn.execute(
            "SELECT * FROM releases WHERE id = ?", (release_id,)
        ).fetchone()
        return _from_row(row) if row else None

    def get_many(self, ids: Iterable[str]) -> dict[str, Release]:
        found: dict[str, Release] = {}
        wanted = list(dict.fromkeys(ids))
        for i in range(0, len(wanted), 500):
            chunk = wanted[i : i + 500]
            marks = ",".join("?" * len(chunk))
            for row in self._conn.execute(
                f"SELECT * FROM releases WHERE id IN ({marks})", chunk
            ):
                found[row["id"]] = _from_row(row)
        return found

    def count(self) -> int:
        (n,) = self._conn.execute("SELECT count(*) FROM releases").fetchone()
        return int(n)


def _from_row(row: sqlite3.Row) -> Release:
    return Release(
        id=row["id"],
        source=ReleaseSource(row["source"]),
        kind=row["kind"],
        title=row["title"],
        url=row["url"],
        publisher=row["publisher"],
        published=date.fromisoformat(row["published"]) if row["published"] else None,
        summary=row["summary"],
        authors=json.loads(row["authors"]),
        retrieved_at=datetime.fromisoformat(row["last_retrieved"]),
        raw=json.loads(row["raw"]),
    )


def open_store(storage: LocalStorage | None = None) -> ReleaseStore:
    return ReleaseStore((storage or LocalStorage()).database(PRODUCT))
