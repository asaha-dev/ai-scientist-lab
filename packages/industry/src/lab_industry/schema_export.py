"""JSON Schemas for the curated YAML, so editors validate it as you type.

The Pydantic models stay the single source of truth: these schemas are generated
from them, committed under schemas/ so the editor works on a fresh clone, and
checked by a test that fails when they drift from the models. Regenerate with:

    uv run python -m lab_industry.schema_export
"""

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from lab_industry.schemas import (
    ClinicalAsset,
    ComputeCluster,
    Deal,
    Org,
    RegulatoryEvent,
    Segment,
)

DEFAULT_OUT_DIR = Path(__file__).resolve().parents[2] / "schemas"
DRAFT = "https://json-schema.org/draft/2020-12/schema"

# One schema per list file (a list of records), keyed like dataset.LIST_FILES.
LIST_ADAPTERS: dict[str, TypeAdapter[Any]] = {
    "segments": TypeAdapter(list[Segment]),
    "deals": TypeAdapter(list[Deal]),
    "compute": TypeAdapter(list[ComputeCluster]),
    "assets": TypeAdapter(list[ClinicalAsset]),
    "regulatory": TypeAdapter(list[RegulatoryEvent]),
}


def json_schemas() -> dict[str, dict[str, Any]]:
    """Every schema, keyed by output filename. Pure, so tests can compare it."""
    schemas: dict[str, dict[str, Any]] = {}
    for name, adapter in LIST_ADAPTERS.items():
        schema = adapter.json_schema()
        # Our keys go last so they win over the model's own "title".
        schemas[f"{name}.schema.json"] = {
            **schema,
            "$schema": DRAFT,
            "title": f"{name}.yaml",
        }
    schemas["org.schema.json"] = {
        **Org.model_json_schema(),
        "$schema": DRAFT,
        "title": "orgs/<id>.yaml",
    }
    return schemas


def render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def write_json_schemas(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for filename, schema in json_schemas().items():
        path = out_dir / filename
        path.write_text(render(schema), encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT_DIR
    for path in write_json_schemas(out):
        print(path)
