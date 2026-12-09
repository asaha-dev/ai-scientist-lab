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
    """Download every registered source and write manifest.json next to them."""
    manifest: dict[str, Any] = {
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "datasets_version": datasets.__version__,
        "sources": {},
    }
    for source in SOURCES:
        print(f"{source.hf_id} @ {source.revision[:8]}")
        manifest["sources"][source.name] = download(source, out_dir, force)

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest_path
