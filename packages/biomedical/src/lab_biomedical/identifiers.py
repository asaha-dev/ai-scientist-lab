"""Conservative identifier normalization; genes and proteins remain distinct."""

import re

NAMESPACES = {
    "uniprot": "UniProt",
    "uniprotkb": "UniProt",
    "hgnc": "HGNC",
    "entrez": "NCBIGene",
    "ncbigene": "NCBIGene",
    "doid": "DOID",
    "chebi": "CHEBI",
    "chembl": "ChEMBL",
    "ensembl": "Ensembl",
}


def normalize_identifier(value: str) -> str:
    prefix, separator, accession = value.strip().partition(":")
    if not separator or not accession.strip():
        raise ValueError("Expected a namespaced identifier")
    namespace = NAMESPACES.get(prefix.lower(), prefix)
    accession = accession.strip()
    if namespace in {"HGNC", "NCBIGene", "DOID", "CHEBI"} and not re.fullmatch(
        r"[0-9]+", accession
    ):
        raise ValueError(f"Invalid numeric identifier: {value}")
    if namespace == "UniProt":
        accession = accession.upper()
    return f"{namespace}:{accession}"
