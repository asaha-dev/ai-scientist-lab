"""Snapshot the identifier cross-references that link CIViC therapies to drugs.

For every NCIt code on a CIViC therapy, records the NCIt concept's CHEBI_ID and
FDA UNII properties (NCI EVS REST API), then the Wikidata items carrying those
UNIIs with their ChEBI, DrugBank and PubChem ids (Wikidata SPARQL). Both services
are live, not versioned: the snapshot is identified by retrieval date and
SHA-256 (record both in datasets/registry.json). Licences: NCIt CC BY 4.0,
Wikidata CC0.

    uv run python projects/biomedical-knowledge-graph/fetch_drug_crosswalk.py \
        --civic processed/civic/01-Dec-2026
"""

import argparse
import datetime
import hashlib
import json
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from lab_biomedical.drug_crosswalk import therapy_ncit
from lab_storage import LocalStorage

EVS = "https://api-evsrest.nci.nih.gov/api/v1/concept/ncit"
WIKIDATA = "https://query.wikidata.org/sparql"
PROPERTIES = ("CHEBI_ID", "FDA_UNII_Code")
# P652 UNII, P683 ChEBI, P715 DrugBank, P662 PubChem CID.
SPARQL = """SELECT ?unii ?item ?chebi ?drugbank ?pubchem WHERE {
  VALUES ?unii { %s }
  ?item wdt:P652 ?unii .
  OPTIONAL { ?item wdt:P683 ?chebi }
  OPTIONAL { ?item wdt:P715 ?drugbank }
  OPTIONAL { ?item wdt:P662 ?pubchem }
}"""
HEADERS = {"User-Agent": "ai-scientist-lab-kg/0.1 (identifier crosswalk snapshot)"}
Fetch = Callable[[Request], Any]


def fetch_json(request: Request) -> Any:
    with urlopen(request, timeout=120) as response:  # fixed HTTPS endpoints
        return json.loads(response.read())


def ncit_concepts(
    codes: list[str], fetch: Fetch = fetch_json, batch: int = 40, pause: float = 0.3
) -> dict[str, dict[str, str]]:
    """NCIt code -> {name, CHEBI_ID?, FDA_UNII_Code?}; fails on a missing code."""
    concepts = {}
    for start in range(0, len(codes), batch):
        query = urlencode(
            {"include": "properties", "list": ",".join(codes[start : start + batch])}
        )
        for concept in fetch(Request(f"{EVS}?{query}", headers=HEADERS)):
            kept = {p["type"]: p["value"] for p in concept.get("properties", [])
                    if p["type"] in PROPERTIES}  # fmt: skip
            concepts[concept["code"]] = {"name": concept["name"], **kept}
        time.sleep(pause)
    missing = sorted(set(codes) - set(concepts))
    if missing:
        raise RuntimeError(f"NCIt returned no concept for {missing}")
    return concepts


def wikidata_rows(uniis: list[str], fetch: Fetch = fetch_json) -> list[dict[str, str]]:
    """One row per Wikidata item x identifier combination, values without URIs."""
    query = SPARQL % " ".join(f'"{u}"' for u in uniis)
    request = Request(
        WIKIDATA,
        data=urlencode({"query": query}).encode(),
        headers={**HEADERS, "Accept": "application/sparql-results+json"},
    )
    rows = []
    for binding in fetch(request)["results"]["bindings"]:
        row = {key: value["value"] for key, value in binding.items()}
        row["item"] = row["item"].rsplit("/", 1)[-1]
        rows.append(row)
    return sorted(rows, key=lambda r: tuple(r.get(k, "") for k in sorted(r)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--civic", required=True, help="processed/civic/<release>")
    parser.add_argument("--date", default=datetime.date.today().isoformat())
    args = parser.parse_args()
    storage = LocalStorage()
    target = storage.path(f"raw/drug-crosswalk/{args.date}/ncit-wikidata.json")
    if target.exists():
        raise SystemExit(f"{target} exists; snapshots are never overwritten")
    entities_path = storage.path(f"{args.civic}/entities.jsonl")
    with entities_path.open(encoding="utf-8") as stream:
        codes = sorted(set(therapy_ncit(json.loads(line) for line in stream).values()))
    concepts = ncit_concepts(codes)
    uniis = sorted(
        {c["FDA_UNII_Code"] for c in concepts.values() if "FDA_UNII_Code" in c}
    )
    document = {
        "retrieved": args.date,
        "derived_from": {
            "path": f"{args.civic}/entities.jsonl",
            "sha256": hashlib.sha256(entities_path.read_bytes()).hexdigest(),
        },
        "ncit": {"endpoint": EVS, "properties": list(PROPERTIES), "concepts": concepts},
        "wikidata": {
            "endpoint": WIKIDATA,
            "query": SPARQL,
            "rows": wikidata_rows(uniis),
        },
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False) as out:
        json.dump(document, out, indent=1, sort_keys=True)
        temporary = Path(out.name)
    temporary.replace(target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(
        f"{len(concepts)} NCIt concepts, {len(document['wikidata']['rows'])} Wikidata rows -> {target}"
    )
    print(f"bytes={target.stat().st_size} sha256={digest}")


if __name__ == "__main__":
    main()
