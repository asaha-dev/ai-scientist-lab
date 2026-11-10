import json
from pathlib import Path

import pytest

from biotech_landscape.dataset import LIST_FILES
from biotech_landscape.schema_export import (
    LIST_ADAPTERS,
    json_schemas,
    render,
    write_json_schemas,
)

REPO = Path(__file__).resolve().parents[1]
COMMITTED = REPO / "schemas"


def test_every_list_file_has_a_schema() -> None:
    assert set(LIST_ADAPTERS) == set(LIST_FILES)


@pytest.mark.parametrize("filename", sorted(json_schemas()))
def test_committed_schema_matches_models(filename: str) -> None:
    path = COMMITTED / filename
    assert path.exists(), f"missing {path}; run the schema export"
    assert path.read_text(encoding="utf-8") == render(json_schemas()[filename]), (
        f"{filename} is out of date; run "
        "`uv run python -m biotech_landscape.schema_export`"
    )


def test_vscode_maps_every_schema() -> None:
    settings = json.loads((REPO / ".vscode" / "settings.json").read_text())
    mapped = {Path(p).name for p in settings["yaml.schemas"]}
    assert mapped == set(json_schemas())


def test_partial_date_schema_accepts_text_or_bare_year() -> None:
    deal = json_schemas()["deals.schema.json"]["$defs"]["Deal"]
    variants = deal["properties"]["announced"]["anyOf"]
    assert {v["type"] for v in variants} == {"string", "integer"}
    assert any("pattern" in v for v in variants)


def test_titles_name_the_yaml_file() -> None:
    schemas = json_schemas()
    assert schemas["org.schema.json"]["title"] == "orgs/<id>.yaml"
    assert schemas["deals.schema.json"]["title"] == "deals.yaml"


def test_unknown_fields_are_flagged_in_the_editor() -> None:
    org = json_schemas()["org.schema.json"]
    assert org["additionalProperties"] is False


def test_write_creates_one_file_per_schema(tmp_path: Path) -> None:
    written = write_json_schemas(tmp_path / "out")
    assert sorted(p.name for p in written) == sorted(json_schemas())
