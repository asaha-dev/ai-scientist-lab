import hashlib
import json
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


def is_current(source: Source, entry: dict[str, Any] | None, out_dir: Path) -> bool:
    """True when a manifest entry matches the pinned source and every file's hash.

    Lets a re-run skip the Hub entirely for data already on disk.
    """
    if not entry or entry.get("revision") != source.revision:
        return False
    if entry.get("hf_id") != source.hf_id or entry.get("config") != source.config:
        return False
    splits = entry.get("splits") or {}
    for split in splits.values():
        path = out_dir / split["path"]
        if not path.is_file() or sha256_of(path) != split["sha256"]:
            return False
    return bool(splits)


def download(source: Source, out_dir: Path, force: bool = False) -> dict[str, Any]:
    """Save every split of one source as Parquet; return its manifest entry."""
    dataset_dir = out_dir / source.name
    dataset_dir.mkdir(parents=True, exist_ok=True)
    dsdict = datasets.load_dataset(
        source.hf_id, source.config, revision=source.revision
    )

    splits = {}
    for split, ds in dsdict.items():
        path = dataset_dir / f"{split}.parquet"
        if force or not path.exists():
            ds.to_parquet(path)
            print(f"  saved {path} ({ds.num_rows:,} rows)")
        else:
            print(f"  kept  {path}")
        splits[split] = {
            "path": str(path.relative_to(out_dir)),
            "rows": ds.num_rows,
            "sha256": sha256_of(path),
        }
    return {
        "hf_id": source.hf_id,
        "config": source.config,
        "revision": source.revision,
        "splits": splits,
    }


def download_all(out_dir: Path, force: bool = False) -> Path:
    """Download every registered source and write manifest.json next to them.

    Sources whose files already match the existing manifest are kept as they are.
    """
    manifest_path = out_dir / "manifest.json"
    previous: dict[str, Any] = (
        json.loads(manifest_path.read_text()).get("sources", {})
        if manifest_path.is_file()
        else {}
    )
    manifest: dict[str, Any] = {
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "datasets_version": datasets.__version__,
        "sources": {},
    }
    for source in SOURCES:
        print(f"{source.hf_id} @ {source.revision[:8]}")
        entry = previous.get(source.name)
        if not force and is_current(source, entry, out_dir):
            print("  up to date (checksums match), skipped")
            manifest["sources"][source.name] = entry
        else:
            manifest["sources"][source.name] = download(source, out_dir, force)

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest_path
