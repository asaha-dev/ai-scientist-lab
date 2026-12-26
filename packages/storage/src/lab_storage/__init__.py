"""Shared local storage for research workloads.

Every project resolves data through one root (``LAB_DATA_ROOT``), organised by
data product rather than by consuming project:

    raw/{source}/                 source files and snapshots, as published
    processed/{data-product}/     normalised records
    databases/{data-product}.sqlite
    graphs/{graph-product}/
    indexes/{data-product}/       derived query representations (embeddings)
    results/{experiment-or-application}/
    models/  checkpoints/  backups/
    state/{application}/          application state, such as review history
    secrets/                      never read or written by this package
"""

import os
import re
import sqlite3
from pathlib import Path

LAYOUT = (
    "raw",
    "processed",
    "databases",
    "graphs",
    "indexes",
    "results",
    "models",
    "checkpoints",
    "backups",
    "state",
)

_NAME = re.compile(r"[a-z0-9][a-z0-9._-]*")


def repository_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "datasets").is_dir() and (parent / "experiments").is_dir():
            return parent
    raise RuntimeError("Cannot locate monorepo; set LAB_DATA_ROOT to an absolute path")


def _name(value: str) -> str:
    if not _NAME.fullmatch(value):
        raise ValueError(f"Invalid storage name: {value!r}")
    return value


class LocalStorage:
    def __init__(self, root: Path | None = None) -> None:
        configured = root if root is not None else os.getenv("LAB_DATA_ROOT")
        path = Path(configured).expanduser() if configured else Path("data")
        self.root = (path if path.is_absolute() else repository_root() / path).resolve()

    def path(self, key: str) -> Path:
        relative = Path(key)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Storage key must be a relative path without traversal")
        result = (self.root / relative).resolve()
        if not result.is_relative_to(self.root):
            raise ValueError("Storage key escapes data root")
        return result

    def raw(self, source: str) -> Path:
        return self.path(f"raw/{_name(source)}")

    def processed(self, product: str) -> Path:
        return self.path(f"processed/{_name(product)}")

    def database(self, product: str) -> Path:
        return self.path(f"databases/{_name(product)}.sqlite")

    def index(self, product: str) -> Path:
        return self.path(f"indexes/{_name(product)}")

    def results(self, name: str) -> Path:
        return self.path(f"results/{_name(name)}")

    def state(self, application: str) -> Path:
        return self.path(f"state/{_name(application)}")

    def secret(self, name: str) -> Path:
        """Path of a secret file; the caller reads it, this package never does."""
        return self.path(f"secrets/{_name(name)}")

    def initialize(self) -> None:
        for name in LAYOUT:
            self.path(name).mkdir(parents=True, exist_ok=True)
        secrets = self.path("secrets")
        if not secrets.exists():
            secrets.mkdir(mode=0o700)


def backup_sqlite(source: Path, target: Path) -> Path:
    """Consistent copy of a SQLite database using the online backup API.

    Safe while another connection has the source open, including in WAL mode.
    Refuses to overwrite an existing file.
    """
    if target.exists():
        raise FileExistsError(f"Backup target exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dest = sqlite3.connect(str(target))
        try:
            src.backup(dest)
        finally:
            dest.close()
    finally:
        src.close()
    return target
