"""Build gene-to-protein links and gene attributes from an archived HGNC complete set."""

import csv
import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from lab_biomedical import Assertion
from lab_biomedical.entities import EntityRecord
from lab_biomedical.identifiers import normalize_identifier

REQUIRED = {"hgnc_id", "symbol", "status", "uniprot_ids"}
# UniProt accession format (uniprot.org/help/accession_numbers) with optional isoform.
UNIPROT = re.compile(
    r"([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})(-\d+)?"
)


def read_hgnc(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not REQUIRED.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected HGNC schema")
        yield from reader


def split(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split("|") if item.strip()]


def parse_hgnc(path: Path, release: str) -> Iterator[Assertion]:
    if not release.strip():
        raise ValueError("Release required")
    for row in read_hgnc(path):
        if row["status"] != "Approved":
            continue
        gene = normalize_identifier(row["hgnc_id"])
        for protein in split(row["uniprot_ids"]):
            yield Assertion(
                subject=gene,
                predicate="ENCODES",
                object=normalize_identifier("UniProt:" + protein),
                source="HGNC",
                release=release,
                record_id=gene,
                # Locus type qualifies the link: a pseudogene's UniProt entry is
                # not evidence that the locus is translated.
                context=json.dumps(
                    {
                        "symbol": row["symbol"],
                        "mapping": "uniprot_ids",
                        "locus_group": row.get("locus_group", ""),
                        "locus_type": row.get("locus_type", ""),
                    }
                ),
            )


def parse_hgnc_genes(path: Path, release: str) -> Iterator[EntityRecord]:
    """Gene attributes for search and display; previous symbols are synonyms only."""
    for row in read_hgnc(path):
        if row["status"] != "Approved":
            continue
        xrefs = [f"NCBIGene:{value}" for value in split(row.get("entrez_id"))]
        xrefs += [f"Ensembl:{value}" for value in split(row.get("ensembl_gene_id"))]
        yield EntityRecord(
            id=row["hgnc_id"],
            kind="gene",
            label=row["symbol"],
            source="HGNC",
            release=release,
            name=row.get("name", ""),
            synonyms=tuple(
                split(row.get("alias_symbol")) + split(row.get("prev_symbol"))
            ),
            xrefs=tuple(xrefs),
        )


def profile_hgnc(path: Path) -> dict[str, object]:
    """Quality profile: coverage, malformed accessions and one-to-many mappings."""
    rows = list(read_hgnc(path))
    approved = [row for row in rows if row["status"] == "Approved"]
    accessions = Counter(acc for row in approved for acc in split(row["uniprot_ids"]))
    shared = {acc: n for acc, n in accessions.items() if n > 1}
    coding = [
        row for row in approved if row.get("locus_group") == "protein-coding gene"
    ]
    with_protein = [row for row in approved if split(row["uniprot_ids"])]
    symbols = Counter(row["symbol"] for row in approved)
    return {
        "rows": len(rows),
        "status": dict(Counter(row["status"] for row in rows)),
        "locus_group": dict(Counter(row.get("locus_group", "") for row in approved)),
        "genes_with_uniprot": len(with_protein),
        "gene_to_uniprot_links": sum(accessions.values()),
        "protein_coding_without_uniprot": sum(
            1 for row in coding if not split(row["uniprot_ids"])
        ),
        "non_coding_with_uniprot": dict(
            Counter(
                row.get("locus_type", "")
                for row in with_protein
                if row.get("locus_group") != "protein-coding gene"
            )
        ),
        "genes_with_multiple_uniprot": sum(
            1 for row in with_protein if len(split(row["uniprot_ids"])) > 1
        ),
        "uniprot_shared_by_multiple_genes": len(shared),
        "shared_uniprot_examples": dict(sorted(shared.items())[:10]),
        "malformed_uniprot": sorted(
            acc for acc in accessions if not UNIPROT.fullmatch(acc)
        ),
        "duplicate_symbols": sorted(sym for sym, n in symbols.items() if n > 1),
    }
