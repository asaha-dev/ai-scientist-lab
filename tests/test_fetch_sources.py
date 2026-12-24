import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "fetch_sources", ROOT / "scripts/fetch_sources.py"
)
assert spec and spec.loader
fetch_sources = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_sources)


def test_snapshot_with_published_copy_is_downloaded() -> None:
    record = {"path": "raw/x.json", "retrieval": "fetch_x.py", "url": "https://e/x"}
    assert not fetch_sources.script_only(record)


def test_snapshot_without_published_copy_needs_its_script() -> None:
    assert fetch_sources.script_only({"path": "raw/x.json", "retrieval": "fetch_x.py"})
    assert not fetch_sources.script_only({"path": "raw/x.tsv", "url": "https://e/x"})


def test_registered_snapshots_have_published_copies() -> None:
    registry = json.loads((ROOT / "datasets/registry.json").read_text())
    snapshots = [
        record
        for entry in registry["datasets"]
        if entry["id"] in {"civic", "drug-crosswalk"}
        for record in entry["files"]
        if "retrieval" in record
    ]
    assert len(snapshots) == 2
    assert all(record["url"].startswith("https://github.com/") for record in snapshots)
