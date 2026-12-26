"""Read access to the biomedical data products for projects and agents.

Reads the pinned releases that ``datasets/registry.json`` declares for the
molecular-entities, biological-assertions and clinical-evidence products, as
canonical rows (the same dicts the adapters write and the graph loads). Nothing
here depends on Neo4j or on the knowledge-graph project's scripts, so Bio-RL or
an agent can use the same records the graph is built from.

    data = BiomedicalData()
    egfr = data.entity("HGNC:3236")
    rows = data.neighbourhood({"UniProt:P00533"}, taxa={"NCBITaxon:9606"})
"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lab_storage import LocalStorage, repository_root

from lab_biomedical.subgraph import neighbourhood

Row = dict[str, Any]

ENTITIES = "molecular-entities"
ASSERTIONS = "biological-assertions"
CLINICAL = "clinical-evidence"


@dataclass(frozen=True)
class Release:
    product: str
    dataset: str
    release: str
    path: str  # storage key


def read_jsonl(path: Path) -> Iterator[Row]:
    with path.open(encoding="utf-8") as stream:
        yield from (json.loads(line) for line in stream if line.strip())


def product_releases(registry: dict[str, Any], product: str) -> list[Release]:
    for entry in registry.get("products", []):
        if entry["id"] == product:
            return [
                Release(product, r["dataset"], r["release"], r["path"])
                for r in entry.get("releases", [])
            ]
    raise KeyError(f"{product} is not a product in the registry")


class BiomedicalData:
    def __init__(
        self,
        storage: LocalStorage | None = None,
        registry: dict[str, Any] | None = None,
    ) -> None:
        self._storage = storage or LocalStorage()
        self._registry = registry or json.loads(
            (repository_root() / "datasets/registry.json").read_text(encoding="utf-8")
        )

    def releases(self, product: str) -> list[Release]:
        return product_releases(self._registry, product)

    def missing(self) -> list[Release]:
        """Declared releases whose processed files are not in the data root."""
        return [
            r
            for product in (ENTITIES, ASSERTIONS, CLINICAL)
            for r in self.releases(product)
            if not self._storage.path(r.path).is_file()
        ]

    def _rows(self, product: str) -> Iterator[Row]:
        for release in self.releases(product):
            path = self._storage.path(release.path)
            if not path.is_file():
                raise FileNotFoundError(
                    f"{release.dataset} {release.release} is not processed yet: {path}"
                )
            yield from read_jsonl(path)

    def entities(
        self, ids: Iterable[str] | None = None, kind: str | None = None
    ) -> Iterator[Row]:
        """Entity records, one per (source release, id); filter by id or kind."""
        wanted = set(ids) if ids is not None else None
        for row in self._rows(ENTITIES):
            if wanted is not None and row["id"] not in wanted:
                continue
            if kind is not None and row.get("kind") != kind:
                continue
            yield row

    def entity(self, identifier: str) -> list[Row]:
        """Every source's record for one identifier (sources are not merged)."""
        return list(self.entities([identifier]))

    def assertions(
        self,
        *,
        clinical: bool = False,
        entities: Iterable[str] | None = None,
        predicate: str | None = None,
    ) -> Iterator[Row]:
        """Biological assertions, or CIViC clinical evidence with ``clinical``."""
        focus = set(entities) if entities is not None else None
        for row in self._rows(CLINICAL if clinical else ASSERTIONS):
            if focus is not None and not ({row["subject"], row["object"]} & focus):
                continue
            if predicate is not None and row["predicate"] != predicate:
                continue
            yield row

    def neighbourhood(
        self, focus: set[str], taxa: set[str] | None = None, clinical: bool = False
    ) -> list[Row]:
        """Assertions touching the focus identifiers, optionally species-filtered."""
        return neighbourhood(self.assertions(clinical=clinical), focus, taxa)
