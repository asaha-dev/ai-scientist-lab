import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import datasets

from bio_rl.data.sources import SOURCES, Source


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):  # 1 MB at a time
            digest.update(chunk)
    return digest.hexdigest()


MANIFEST = "manifest.json"


def is_current(source: Source, entry: dict[str, Any] | None, source_dir: Path) -> bool:
    """True when a release's manifest matches the pinned source and every file's hash.

    Lets a re-run skip the Hub entirely for data already on disk.
    """
    if not entry or entry.get("revision") != source.revision:
        return False
    if entry.get("hf_id") != source.hf_id or entry.get("config") != source.config:
        return False
    splits = entry.get("splits") or {}
    for split in splits.values():
        path = source_dir / split["path"]
        if not path.is_file() or sha256_of(path) != split["sha256"]:
            return False
    return bool(splits)


def download(source: Source, source_dir: Path, force: bool = False) -> dict[str, Any]:
    """Save every split of one source as Parquet; return its manifest entry."""
    source_dir.mkdir(parents=True, exist_ok=True)
    dsdict = datasets.load_dataset(
        source.hf_id, source.config, revision=source.revision
    )

    splits = {}
    for split, ds in dsdict.items():
        path = source_dir / f"{split}.parquet"
        if force or not path.exists():
            ds.to_parquet(path)
            print(f"  saved {path} ({ds.num_rows:,} rows)")
        else:
            print(f"  kept  {path}")
        splits[split] = {
            "path": path.name,
            "rows": ds.num_rows,
            "sha256": sha256_of(path),
        }
    return {
        "hf_id": source.hf_id,
        "config": source.config,
        "revision": source.revision,
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "datasets_version": datasets.__version__,
        "splits": splits,
    }


def read_manifest(source_dir: Path) -> dict[str, Any] | None:
    path = source_dir / MANIFEST
    return json.loads(path.read_text()) if path.is_file() else None


def download_all(raw_dir: Callable[[Source], Path], force: bool = False) -> list[Path]:
    """Download every registered source into its release folder with a manifest.

    Sources whose files already match their manifest are kept as they are.
    """
    written = []
    for source in SOURCES:
        print(f"{source.hf_id} @ {source.revision[:8]}")
        source_dir = raw_dir(source)
        if not force and is_current(source, read_manifest(source_dir), source_dir):
            print("  up to date (checksums match), skipped")
            continue
        entry = download(source, source_dir, force)
        manifest = source_dir / MANIFEST
        manifest.write_text(json.dumps(entry, indent=2) + "\n")
        written.append(manifest)
    return written
