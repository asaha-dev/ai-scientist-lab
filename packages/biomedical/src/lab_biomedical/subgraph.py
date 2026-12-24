"""Select bounded subgraphs from canonical assertion rows.

Selection is by identifier only: an entity that merely contains the focus (a
SIGNOR complex with EGFR as a member, say) is not pulled in, because membership
is not asserted in the rows themselves.
"""

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

Row = dict[str, Any]


def neighbourhood(
    rows: Iterable[Row], focus: set[str], taxa: set[str] | None = None
) -> list[Row]:
    """Assertions with a focus entity as subject or object.

    With ``taxa``, assertions whose ``taxon`` attribute is set to another species
    are dropped; assertions without a recorded species are kept, since absence is
    not evidence of a different species.
    """
    selected = []
    for row in rows:
        if row["subject"] not in focus and row["object"] not in focus:
            continue
        taxon = row.get("attributes", {}).get("taxon")
        if taxa is not None and taxon is not None and taxon not in taxa:
            continue
        selected.append(row)
    return selected


def conflicting_pairs(rows: Iterable[Row]) -> set[tuple[str, str]]:
    """Ordered (subject, object) pairs asserted with both positive and negative sign."""
    signs: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in rows:
        if row.get("sign") in (-1, 1):
            signs[(row["subject"], row["object"])].add(row["sign"])
    return {pair for pair, seen in signs.items() if seen == {-1, 1}}


def clinical_layer(
    rows: list[Row], gene: str
) -> tuple[list[Row], list[dict[str, Any]]]:
    """Structure rows and a profile -> therapy projection for one HGNC gene.

    Returns the VARIANT_OF and HAS_VARIANT rows linking the gene's variants to
    molecular profiles (excluded variants such as 'AND NOT EGFR Mutation' are left
    out), and one projected edge per (profile, therapy, significance, direction)
    that aggregates the supporting evidence items. Projection is a view: the
    evidence nodes stay the source of truth, and the grouping rule is explicit.
    """
    variant_links = [
        r for r in rows if r["predicate"] == "VARIANT_OF" and r["object"] == gene
    ]
    variants = {r["subject"] for r in variant_links}
    profile_links = [
        r for r in rows
        if r["predicate"] == "HAS_VARIANT" and r["object"] in variants
        and r["attributes"].get("role") == "component"
    ]  # fmt: skip
    profiles = {r["subject"] for r in profile_links}
    evidence = {r["subject"]: r for r in rows
                if r["predicate"] == "HAS_PROFILE" and r["object"] in profiles}  # fmt: skip
    therapies: dict[str, list[str]] = defaultdict(list)
    diseases: dict[str, str] = {}
    for r in rows:
        if r["subject"] in evidence:
            if r["predicate"] == "WITH_THERAPY":
                therapies[r["subject"]].append(r["object"])
            elif r["predicate"] == "IN_DISEASE":
                diseases[r["subject"]] = r["object"]
    projected: dict[tuple[str, ...], dict[str, Any]] = {}
    for node, r in evidence.items():
        a = r["attributes"]
        for therapy in therapies.get(node, []):
            key = (r["object"], therapy, a["significance"], a["evidence_direction"])
            edge = projected.setdefault(key, {
                "profile": r["object"], "therapy": therapy, "significance": a["significance"],
                "direction": a["evidence_direction"], "evidence": [], "levels": [],
                "diseases": set(), "pmids": set(), "combination": False,
                "provenance": f"{r['source']}:{r['release']}",
            })  # fmt: skip
            edge["evidence"].append(node.partition(":")[2])
            edge["levels"].append(a.get("evidence_level", ""))
            if node in diseases:
                edge["diseases"].add(diseases[node])
            edge["pmids"].update(a.get("pmids", []))
            edge["combination"] |= a.get("therapy_interaction") == "combination"
    supported: dict[tuple[str, str], set[str]] = defaultdict(set)
    for profile, therapy, significance, direction in projected:
        if direction == "Supports":
            supported[(profile, therapy)].add(significance)
    for edge in projected.values():
        both = {"Sensitivity/Response", "Resistance"} <= supported[
            (edge["profile"], edge["therapy"])
        ]
        edge["conflict"] = both and edge["direction"] == "Supports"
        edge["diseases"] = sorted(edge["diseases"])
        edge["pmids"] = sorted(edge["pmids"])
    return variant_links + profile_links, list(projected.values())
