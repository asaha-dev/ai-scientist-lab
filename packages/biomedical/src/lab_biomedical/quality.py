"""Source-independent quality profile over canonical assertion rows."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any


def namespace(identifier: str) -> str:
    return identifier.partition(":")[0]


def base_accession(identifier: str) -> str:
    """UniProt:P00533-2 -> P00533; isoforms and processed chains share the entry."""
    return identifier.partition(":")[2].split("-")[0]


def profile_assertions(
    rows: Iterable[dict[str, Any]],
    rejects: Iterable[dict[str, Any]] = (),
    gene_mapped_proteins: set[str] | None = None,
    focus: str | None = None,
) -> dict[str, Any]:
    """Counts that decide readiness: coverage, sign, context, conflicts, mapping.

    ``gene_mapped_proteins`` holds UniProt accessions linked to an HGNC gene; a
    protein outside it cannot be connected to gene-level clinical evidence.
    """
    rows = list(rows)
    rejects = list(rejects)
    attributes = [row.get("attributes", {}) for row in rows]
    signs: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in rows:
        if row.get("sign") in (-1, 1):
            signs[(row["subject"], row["object"])].add(row["sign"])
    proteins = {
        identifier
        for row in rows
        for identifier in (row["subject"], row["object"])
        if namespace(identifier) == "UniProt"
    }
    report: dict[str, Any] = {
        "assertions": len(rows),
        "rejected": len(rejects),
        "reject_reasons": dict(Counter(r["reason"] for r in rejects).most_common()),
        "distinct_assertion_ids": len({row["id"] for row in rows}),
        "predicates": dict(Counter(row["predicate"] for row in rows).most_common()),
        "sign": {
            str(k): v for k, v in Counter(row.get("sign") for row in rows).items()
        },
        "namespace_pairs": {
            f"{a}->{b}": n
            for (a, b), n in Counter(
                (namespace(row["subject"]), namespace(row["object"])) for row in rows
            ).most_common()
        },
        "taxon": dict(
            Counter(a.get("taxon", "unspecified") for a in attributes).most_common(8)
        ),
        "with_pubmed": sum(1 for a in attributes if a.get("pmids")),
        "only_non_pubmed_reference": sum(
            1 for a in attributes if not a.get("pmids") and a.get("other_references")
        ),
        "direct": {
            str(k): v for k, v in Counter(a.get("direct") for a in attributes).items()
        },
        "pairs_with_conflicting_signs": sum(1 for s in signs.values() if len(s) > 1),
        "distinct_uniprot": len(proteins),
        "uniprot_isoform_or_chain": sum(1 for p in proteins if "-" in p),
    }
    if gene_mapped_proteins is not None:
        unmapped = sorted(
            p for p in proteins if base_accession(p) not in gene_mapped_proteins
        )
        report["uniprot_without_hgnc_gene"] = len(unmapped)
        report["uniprot_without_hgnc_gene_examples"] = unmapped[:15]
    if focus:
        touching = [r for r in rows if focus in (r["subject"], r["object"])]
        report["focus"] = {
            "entity": focus,
            "assertions": len(touching),
            "as_subject": sum(1 for r in touching if r["subject"] == focus),
            "sign": {
                str(k): v for k, v in Counter(r.get("sign") for r in touching).items()
            },
        }
    return report
