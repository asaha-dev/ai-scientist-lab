"""Embedding index for publications (indexes/publications/embeddings.sqlite).

A derived representation: vectors are keyed by publication id and can be
rebuilt from the publications product, so they live in their own file rather
than beside the canonical records.

Uses the sqlite-vec extension's `vec0` virtual table: fixed-size float32 vectors
with exact cosine nearest-neighbour search in SQL. At this scale (thousands to
~100k publications) exact search takes milliseconds, so no approximate index is
needed.

Vectors are grouped by *space*: the model plus anything that changes the vectors
(e.g. an instruction prefix). Changing similarity thresholds or labels reuses the
stored vectors; changing the model or prefix starts a new space.
"""

import sqlite3
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path
from types import TracebackType
from typing import Self

import numpy as np
import numpy.typing as npt
import sqlite_vec

Vector = npt.NDArray[np.float32]

_SEP = "::"


def _load_sqlite_vec(conn: sqlite3.Connection) -> None:
    conn.enable_load_extension(True)
    try:
        sqlite_vec.load(conn)
    finally:
        conn.enable_load_extension(False)


class VectorIndex:
    """Embeddings for one space (model + prefix), one row per publication."""

    def __init__(self, path: Path | str, space: str, dim: int) -> None:
        if dim < 1:
            raise ValueError("dim must be positive")
        if _SEP in space:
            raise ValueError(f"space must not contain {_SEP!r}")
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        self.space = space
        self.dim = dim
        # One table per dimension: vec0 columns have a fixed size.
        self._table = f"publication_vectors_{dim}"
        _load_sqlite_vec(self._conn)
        with self._conn:
            self._conn.execute(
                f"""CREATE VIRTUAL TABLE IF NOT EXISTS {self._table} USING vec0(
                      id TEXT PRIMARY KEY,           -- space::publication_id
                      space TEXT PARTITION KEY,      -- searches stay within one space
                      +publication_id TEXT,          -- auxiliary column, for joins
                      embedding float[{dim}] distance_metric=cosine
                    )"""
            )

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

    def _id(self, key: str) -> str:
        return f"{self.space}{_SEP}{key}"

    def _check(self, vector: Vector) -> Vector:
        v = np.asarray(vector, dtype=np.float32).reshape(-1)
        if v.shape[0] != self.dim:
            raise ValueError(f"expected a {self.dim}-dim vector, got {v.shape[0]}")
        return v

    def add(self, vectors: Mapping[str, Vector]) -> None:
        """Store or replace vectors keyed by publication id, in one transaction."""
        rows = [
            (self._id(k), self.space, k, self._check(v).tobytes())
            for k, v in vectors.items()
        ]
        with self._conn:
            self._conn.executemany(
                f"DELETE FROM {self._table} WHERE id = ?", [(r[0],) for r in rows]
            )
            self._conn.executemany(
                f"INSERT INTO {self._table}(id, space, publication_id, embedding) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )

    def get(self, keys: Iterable[str]) -> dict[str, Vector]:
        """Stored vectors for whichever of `keys` this space has."""
        wanted = list(keys)
        found: dict[str, Vector] = {}
        for i in range(0, len(wanted), 500):
            chunk = [self._id(k) for k in wanted[i : i + 500]]
            marks = ",".join("?" * len(chunk))
            for publication_id, blob in self._conn.execute(
                f"SELECT publication_id, embedding FROM {self._table} "
                f"WHERE id IN ({marks})",
                chunk,
            ):
                found[publication_id] = np.frombuffer(blob, dtype=np.float32).copy()
        return found

    def count(self) -> int:
        (n,) = self._conn.execute(
            f"SELECT count(*) FROM {self._table} WHERE space = ?", (self.space,)
        ).fetchone()
        return int(n)

    def nearest(
        self, vector: Vector, k: int = 10, among: Collection[str] | None = None
    ) -> list[tuple[str, float]]:
        """The k closest publications by cosine distance (0 = identical).

        With ``among`` (for example one organisation's publications), a wider
        candidate set is searched and then filtered, so a very small set may
        return fewer than k results.
        """
        if k < 1:
            return []
        search_k = k if among is None else min(k * 20, 4096)
        candidates = self._conn.execute(
            f"""SELECT publication_id, distance FROM {self._table}
                WHERE embedding MATCH ? AND space = ? AND k = ?
                ORDER BY distance""",
            (self._check(vector).tobytes(), self.space, search_k),
        ).fetchall()
        if among is None:
            return [(key, float(d)) for key, d in candidates]
        allowed = set(among)
        return [(key, float(d)) for key, d in candidates if key in allowed][:k]
