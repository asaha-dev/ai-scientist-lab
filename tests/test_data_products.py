"""The data-product contracts in datasets/registry.json and the access interface."""

import importlib
import json
from pathlib import Path

import pytest
from lab_biomedical.access import BiomedicalData, product_releases
from lab_storage import LAYOUT, LocalStorage

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / "datasets/registry.json").read_text(encoding="utf-8"))
PRODUCTS = REGISTRY["products"]
DATASETS = {d["id"]: d for d in REGISTRY["datasets"]}


def test_product_ids_are_unique_and_conventions_present() -> None:
    ids = [p["id"] for p in PRODUCTS]
    assert len(ids) == len(set(ids))
    assert {"identifiers", "provenance", "licensing", "timestamps", "versions"} <= set(
        REGISTRY["conventions"]
    )


@pytest.mark.parametrize("product", PRODUCTS, ids=lambda p: p["id"])
def test_product_contract(product: dict) -> None:
    for key in ("id", "description", "owner", "layer", "storage", "format"):
        assert product.get(key), key
    importlib.import_module(product["owner"])
    for name in product.get("schema", []):
        if "/" in name:
            assert (ROOT / name).is_file(), name
        else:
            module, _, attr = name.rpartition(".")
            assert hasattr(importlib.import_module(module), attr), name
    root = product["storage"].split("/", 1)[0]
    assert root in LAYOUT or product["layer"] in {"graph", "curated"}
    for upstream in product.get("derived_from", []):
        assert upstream in {p["id"] for p in PRODUCTS}
    for dataset in product.get("inputs", []):
        assert dataset in DATASETS


def test_release_files_belong_to_pinned_datasets() -> None:
    for product in PRODUCTS:
        for release in product.get("releases", []):
            dataset = DATASETS[release["dataset"]]
            assert dataset["storage_key"].endswith("/" + release["release"])
            assert release["path"].startswith(f"processed/{release['dataset']}/")


def test_storage_layout_has_no_consumer_named_raw_folders() -> None:
    for dataset in REGISTRY["datasets"]:
        assert not dataset["storage_key"].startswith("raw/bio-rl"), dataset["id"]


def _row(subject: str, obj: str, taxon: str | None = None) -> dict:
    attributes = {"taxon": taxon} if taxon else {}
    return {
        "subject": subject,
        "predicate": "up-regulates",
        "object": obj,
        "attributes": attributes,
    }


def test_biomedical_access_reads_declared_releases(tmp_path: Path) -> None:
    registry = {
        "products": [
            {
                "id": "molecular-entities",
                "releases": [
                    {
                        "dataset": "hgnc",
                        "release": "r1",
                        "path": "processed/hgnc/r1/entities.jsonl",
                    }
                ],
            },
            {
                "id": "biological-assertions",
                "releases": [
                    {
                        "dataset": "signor",
                        "release": "r1",
                        "path": "processed/signor/r1/assertions.jsonl",
                    }
                ],
            },
            {
                "id": "clinical-evidence",
                "releases": [
                    {
                        "dataset": "civic",
                        "release": "r1",
                        "path": "processed/civic/r1/assertions.jsonl",
                    }
                ],
            },
        ]
    }
    storage = LocalStorage(tmp_path)
    data = BiomedicalData(storage, registry)
    assert len(data.missing()) == 3
    for key, rows in {
        "processed/hgnc/r1/entities.jsonl": [{"id": "HGNC:3236", "kind": "gene"}],
        "processed/signor/r1/assertions.jsonl": [
            _row("UniProt:P00533", "UniProt:P01133", "NCBITaxon:9606"),
            _row("UniProt:P00533", "UniProt:X", "NCBITaxon:10090"),
            _row("UniProt:Y", "UniProt:Z"),
        ],
        "processed/civic/r1/assertions.jsonl": [
            _row("CIViC.evidence:1", "UniProt:P00533")
        ],
    }.items():
        path = storage.path(key)
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert data.missing() == []
    assert data.entity("HGNC:3236") == [{"id": "HGNC:3236", "kind": "gene"}]
    human = data.neighbourhood({"UniProt:P00533"}, taxa={"NCBITaxon:9606"})
    assert [r["object"] for r in human] == ["UniProt:P01133"]
    assert len(list(data.assertions(clinical=True, entities={"UniProt:P00533"}))) == 1
    with pytest.raises(KeyError):
        product_releases(registry, "publications")
