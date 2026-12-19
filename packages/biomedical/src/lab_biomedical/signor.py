"""Parse a pinned SIGNOR release (tab-separated causal interactions).

Each row becomes one signed, directed assertion between two typed entities. The
original row is kept as ``context``; species, publications, cell/tissue (BTO),
mechanism and directness become queryable attributes. Complexes, protein
families, phenotypes and stimuli stay SIGNOR entities: their edges are not
expanded to member proteins, which would create pairwise claims SIGNOR never made.
"""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion, Reject
from lab_biomedical.entities import EntityRecord

REQUIRED = {
    "ENTITYA",
    "TYPEA",
    "IDA",
    "DATABASEA",
    "ENTITYB",
    "TYPEB",
    "IDB",
    "DATABASEB",
    "EFFECT",
    "SIGNOR_ID",
}


def entity_id(database: str, identifier: str) -> str:
    """Namespace a SIGNOR endpoint by its source database; unknown databases fail."""
    identifier = identifier.strip()
    match database.strip().upper():
        case "UNIPROT":
            return f"UniProt:{identifier}"
        case "CHEBI":  # SIGNOR already writes CHEBI:12345
            return (
                identifier
                if identifier.upper().startswith("CHEBI:")
                else f"CHEBI:{identifier}"
            )
        case "PUBCHEM":
            return "PubChem.compound:" + identifier.removeprefix("CID:")
        case "SIGNOR":
            return f"SIGNOR:{identifier}"
        case "RNACENTRAL":
            return f"RNAcentral:{identifier}"
        case "DRUGBANK":
            return f"DrugBank:{identifier}"
    raise ValueError(f"Unsupported SIGNOR database: {database}")


def sign_of(effect: str) -> int | None:
    effect = effect.strip().lower()
    if effect.startswith("up-regulates"):
        return 1
    if effect.startswith("down-regulates"):
        return -1
    return None  # "form complex", "unknown"


def publications(value: str) -> tuple[list[str], list[str]]:
    """Split the PMID column into PubMed ids and other references (NCBI Bookshelf, 'Other')."""
    pmids, other = [], []
    for item in value.split("|"):
        item = item.strip()
        if item.isdigit():
            pmids.append(item)
        elif item:
            other.append(item)
    return pmids, other


def taxon(value: str) -> str | None:
    value = value.strip()
    return f"NCBITaxon:{value}" if value.isdigit() and int(value) > 0 else None


def bto(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip()]


def attributes(row: dict[str, str]) -> dict[str, object]:
    pmids, other_refs = publications(row.get("PMID", ""))
    direct = row.get("DIRECT", "").strip().lower()
    return {
        "evidence_class": "molecular_mechanistic",
        "pmids": pmids,
        "other_references": other_refs,
        "taxon": taxon(row.get("TAX_ID", "")),
        "taxon_raw": row.get("TAX_ID", "").strip(),
        "cell_bto": bto(row.get("CELL_DATA", "")),
        "tissue_bto": bto(row.get("TISSUE_DATA", "")),
        "mechanism": row.get("MECHANISM", "").strip(),
        "residue": row.get("RESIDUE", "").strip(),
        "direct": {"t": True, "f": False}.get(direct),
        "subject_type": row["TYPEA"].strip(),
        "object_type": row["TYPEB"].strip(),
    }


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not REQUIRED.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected SIGNOR export schema")
        for row in reader:
            yield reader.line_num, row


def parse_signor(
    path: Path, release: str, rejects: list[Reject] | None = None
) -> Iterator[Assertion]:
    """Yield assertions. Without ``rejects`` any bad row raises; with it, bad rows
    are recorded and skipped so the quality report can count them."""
    if not release.strip():
        raise ValueError("Release required")
    for line, row in read_rows(path):
        try:
            if not all(row.get(key, "").strip() for key in REQUIRED):
                raise ValueError("missing required field")
            yield Assertion(
                subject=entity_id(row["DATABASEA"], row["IDA"]),
                predicate=row["EFFECT"].strip().lower(),
                object=entity_id(row["DATABASEB"], row["IDB"]),
                source="SIGNOR",
                release=release,
                record_id=row["SIGNOR_ID"],
                context=json.dumps(row, sort_keys=True),
                sign=sign_of(row["EFFECT"]),
                attributes=attributes(row),
            )
        except ValueError as error:
            if rejects is None:
                raise ValueError(f"Line {line}: {error}") from error
            rejects.append(Reject(line, str(error), row.get("SIGNOR_ID", "")))


def parse_signor_entities(path: Path, release: str) -> Iterator[EntityRecord]:
    """Labels and types for SIGNOR endpoints, one record per distinct id."""
    seen: set[str] = set()
    for _, row in read_rows(path):
        for side in "AB":
            try:
                identifier = entity_id(row[f"DATABASE{side}"], row[f"ID{side}"])
                if identifier in seen or not row[f"ENTITY{side}"].strip():
                    continue
                record = EntityRecord(
                    id=identifier,
                    kind=row[f"TYPE{side}"].strip().replace(" ", "_"),
                    label=row[f"ENTITY{side}"].strip(),
                    source="SIGNOR",
                    release=release,
                )
            except ValueError:
                continue  # the same identifier is counted as a reject by parse_signor
            seen.add(record.id)
            yield record
