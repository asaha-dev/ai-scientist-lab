"""Shared local storage for research workloads."""

import os
from pathlib import Path


def repository_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "datasets").is_dir() and (parent / "experiments").is_dir():
            return parent
    raise RuntimeError("Cannot locate monorepo; set LAB_DATA_ROOT to an absolute path")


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

    def initialize(self) -> None:
        for name in (
            "raw",
            "processed",
            "indexes",
            "databases",
            "models",
            "checkpoints",
            "graphs",
            "results",
            "backups",
        ):
            self.path(name).mkdir(parents=True, exist_ok=True)
