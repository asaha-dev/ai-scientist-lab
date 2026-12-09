import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_catalog_dependencies():
    rows = json.loads((ROOT / "datasets/catalog.json").read_text())["datasets"]
    ids = {row["id"] for row in rows}
    assert len(ids) == len(rows)
    dependencies = json.loads((ROOT / "datasets/project-dependencies.json").read_text())
    assert all(set(values) <= ids for values in dependencies.values())
    assert all(row["readiness"] == "D0" for row in rows if not row["release"])


def test_registry_entries_are_pinned_and_catalogued():
    catalog = json.loads((ROOT / "datasets/catalog.json").read_text())["datasets"]
    released = {row["id"] for row in catalog if row["release"]}
    for entry in json.loads((ROOT / "datasets/registry.json").read_text())["datasets"]:
        assert entry["id"] in released
        assert entry["revision"] and entry["license"]
        assert entry["files"]
        for f in entry["files"]:
            assert f["path"].startswith("raw/")
            assert len(f["sha256"]) == 64
