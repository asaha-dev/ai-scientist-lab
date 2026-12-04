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
