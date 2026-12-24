"""Turn a CIViC monthly release into evidence-centred clinical assertions.

An evidence item links one molecular profile, usually a disease and sometimes
several therapies. Each item becomes its own node (``CIViC.evidence:<id>``) with
HAS_PROFILE, IN_DISEASE and WITH_THERAPY assertions that all carry the item's
type, direction, significance, level and citation, so a drug combination stays
one claim and disease context is never dropped. The structure below it comes
from the same release: profile -HAS_VARIANT-> variant -VARIANT_OF-> HGNC gene
(fusions -FUSION_PARTNER-> each partner gene).

Therapy identifiers come from a dated API snapshot joined by evidence id, not
from splitting the release's comma-separated names (some names contain commas).
Nothing here is signed: clinical evidence is not molecular up/down-regulation.
"""

import csv
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lab_biomedical import Assertion, Reject
from lab_biomedical.entities import EntityRecord

SOURCE = "CIViC"
Row = dict[str, str]


@dataclass(frozen=True)
class CivicRelease:
    evidence: list[Row]
    profiles: list[Row]
    variants: list[Row]
    features: list[Row]


def read_tsv(path: Path) -> list[Row]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def read_release(directory: Path, release: str) -> CivicRelease:
    def part(name: str) -> list[Row]:
        return read_tsv(directory / f"{release}-{name}.tsv")

    return CivicRelease(
        evidence=part("AcceptedClinicalEvidenceSummaries"),
        profiles=part("MolecularProfileSummaries"),
        variants=part("VariantSummaries"),
        features=part("FeatureSummaries"),
    )


def read_therapy_snapshot(path: Path) -> dict[str, dict[str, Any]]:
    return {str(item["id"]): item for item in json.loads(path.read_text())["items"]}


def split_ids(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def therapies_agree(release_value: str, snapshot_names: list[str]) -> bool:
    """The release joins names with commas and names may contain commas, so compare
    the comma-split pieces of both sides rather than names."""
    pieces = sorted(p.strip() for p in release_value.split(",") if p.strip())
    joined = sorted(
        p.strip() for n in snapshot_names for p in n.split(",") if p.strip()
    )
    return pieces == joined


def evidence_attributes(row: Row, interaction: str | None) -> dict[str, Any]:
    pubmed = row.get("source_type") == "PubMed" and row.get("citation_id", "").isdigit()
    other = [] if pubmed else [f"{row.get('source_type')}:{row.get('citation_id')}"]
    rating = row.get("rating", "").strip()
    return {
        "evidence_class": "clinical",
        "evidence_type": row["evidence_type"],
        "evidence_direction": row["evidence_direction"],
        "significance": row["significance"],
        "evidence_level": row["evidence_level"],
        "rating": int(rating) if rating.isdigit() else None,
        "pmids": [row["citation_id"]] if pubmed else [],
        "other_references": [r for r in other if r != ":"],
        "variant_origin": row.get("variant_origin", ""),
        "disease": row.get("disease", ""),
        "nct_ids": split_ids(row.get("nct_ids", "")),
        "therapy_interaction": (interaction or "").lower(),
        "flagged": row.get("is_flagged", "").lower() == "true",
    }


def disease_id(row: Row) -> str | None:
    doid = row.get("doid", "").strip()
    if doid:
        return "DOID:" + doid.removeprefix("DOID:")
    name = row.get("disease", "").strip()
    return f"CIViC.disease-label:{name}" if name else None  # functional evidence


def evidence_assertions(
    release_data: CivicRelease,
    therapies: dict[str, dict[str, Any]],
    release: str,
    rejects: list[Reject],
) -> Iterator[Assertion]:
    for line, row in enumerate(release_data.evidence, start=2):
        evidence_id = row.get("evidence_id", "").strip()
        profile_id = row.get("molecular_profile_id", "").strip()
        if not evidence_id or not profile_id:
            rejects.append(Reject(line, "evidence without id or profile", evidence_id))
            continue
        snapshot = therapies.get(evidence_id)
        interaction = snapshot.get("therapyInteractionType") if snapshot else None
        attributes = evidence_attributes(row, interaction)
        targets = [("HAS_PROFILE", f"CIViC.molecular_profile:{profile_id}")]
        disease = disease_id(row)
        if disease:
            targets.append(("IN_DISEASE", disease))
        therapy_ok = True
        if row.get("therapies", "").strip():
            names = [t["name"] for t in snapshot["therapies"]] if snapshot else []
            therapy_ok = snapshot is not None and therapies_agree(
                row["therapies"], names
            )
            if therapy_ok:
                targets += [("WITH_THERAPY", f"CIViC.therapy:{t['id']}")
                            for t in snapshot["therapies"]]  # fmt: skip
            else:
                rejects.append(Reject(line, "therapies differ between release and API snapshot",
                                      f"EID{evidence_id}"))  # fmt: skip
        context = json.dumps(row, sort_keys=True)
        for predicate, target in targets:
            yield Assertion(f"CIViC.evidence:{evidence_id}", predicate, target, SOURCE,
                            release, f"EID{evidence_id}", context, None, attributes)  # fmt: skip


def bare(text: str) -> str:
    """Compare names without brackets, which serve both as grouping ('A AND ( B OR C )')
    and inside variant names ('MET Splice Site (c.3028G>A)')."""
    return " ".join(text.replace("(", " ").replace(")", " ").split())


def profile_roles(name: str, variants: dict[str, str]) -> tuple[str, dict[str, str]]:
    """(logic, {variant_id: role}) from a profile name such as
    'CD274 Expression AND NOT EGFR Mutation'. Roles: component or excluded."""
    words = set(re.findall(r"\b(AND|OR)\b", name))
    logic = "single" if not words else words.pop() if len(words) == 1 else "mixed"
    displays = {variant_id: bare(display) for variant_id, display in variants.items()}
    roles = {}
    for token in re.split(r"\s+(?:AND|OR)\s+", name):
        label = bare(token)
        role = "excluded" if label.startswith("NOT ") else "component"
        label = label.removeprefix("NOT ")
        for variant_id, display in displays.items():
            if display == label:
                roles[variant_id] = role
    return logic, roles


def structure_assertions(
    release_data: CivicRelease,
    entrez_to_hgnc: dict[str, str],
    release: str,
    rejects: list[Reject],
) -> Iterator[Assertion]:
    variants = {v["variant_id"]: v for v in release_data.variants}
    features = {f["feature_id"]: f for f in release_data.features}

    def display(variant_id: str) -> str:
        v = variants.get(variant_id, {})
        return f"{v.get('feature_name', '')} {v.get('variant', '')}".strip()

    for line, profile in enumerate(release_data.profiles, start=2):
        ids = split_ids(profile["variant_ids"])
        if len(ids) == 1:
            logic, roles = "single", {ids[0]: "component"}
        else:
            logic, roles = profile_roles(profile["name"], {i: display(i) for i in ids})
        for variant_id in ids:
            if variant_id not in roles:
                rejects.append(Reject(line, "cannot place variant in compound profile",
                                      f"MP{profile['molecular_profile_id']}"))  # fmt: skip
                continue
            yield Assertion(
                f"CIViC.molecular_profile:{profile['molecular_profile_id']}", "HAS_VARIANT",
                f"CIViC.variant:{variant_id}", SOURCE, release,
                f"MP{profile['molecular_profile_id']}", "", None,
                {"evidence_class": "identity_mapping", "role": roles[variant_id],
                 "profile_logic": logic, "profile_name": profile["name"]},
            )  # fmt: skip

    for line, variant in enumerate(release_data.variants, start=2):
        node = f"CIViC.variant:{variant['variant_id']}"
        record = f"VID{variant['variant_id']}"
        location = {
            "evidence_class": "identity_mapping",
            "reference_build": variant.get("reference_build", ""),
            "chromosome": variant.get("chromosome", ""),
            "start": int(variant["start"])
            if variant.get("start", "").isdigit()
            else None,
            "stop": int(variant["stop"]) if variant.get("stop", "").isdigit() else None,
            "hgvs": split_ids(variant.get("hgvs_descriptions", "")),
            "clinvar_ids": split_ids(variant.get("clinvar_ids", "")),
        }
        if variant["feature_type"] == "Gene":
            gene = entrez_to_hgnc.get(variant["entrez_id"])
            target = gene or f"NCBIGene:{variant['entrez_id']}"
            yield Assertion(node, "VARIANT_OF", target, SOURCE, release, record, "", None,
                            location | {"gene_mapping": "hgnc" if gene else "entrez_only"})  # fmt: skip
        elif variant["feature_type"] == "Fusion":
            feature = features.get(variant["feature_id"], {})
            for end, key in (("5_prime", "five_prime_gene_entrez_id"),
                             ("3_prime", "three_prime_gene_entrez_id")):  # fmt: skip
                entrez = feature.get(key, "").strip()
                if entrez:
                    target = entrez_to_hgnc.get(entrez, f"NCBIGene:{entrez}")
                    yield Assertion(node, "FUSION_PARTNER", target, SOURCE, release, record,
                                    "", None, location | {"fusion_end": end})  # fmt: skip
        # Factor features (e.g. tumour mutational burden) have no gene to link.


def parse_civic(
    release_data: CivicRelease,
    therapies: dict[str, dict[str, Any]],
    entrez_to_hgnc: dict[str, str],
    release: str,
    rejects: list[Reject] | None = None,
) -> Iterator[Assertion]:
    collected = rejects if rejects is not None else []
    yield from evidence_assertions(release_data, therapies, release, collected)
    yield from structure_assertions(release_data, entrez_to_hgnc, release, collected)
    if rejects is None and collected:
        raise ValueError(f"{len(collected)} CIViC records rejected: {collected[0]}")


def parse_civic_entities(
    release_data: CivicRelease, therapies: dict[str, dict[str, Any]], release: str
) -> Iterable[EntityRecord]:
    def entity(
        id_: str, kind: str, label: str, xrefs: tuple[str, ...] = ()
    ) -> EntityRecord:
        return EntityRecord(id_, kind, label or id_, SOURCE, release, xrefs=xrefs)

    seen: dict[str, EntityRecord] = {}
    for row in release_data.evidence:
        e = entity(
            f"CIViC.evidence:{row['evidence_id']}",
            "evidence",
            f"EID{row['evidence_id']}",
        )
        seen[e.id] = e
        disease = disease_id(row)
        if disease:
            seen.setdefault(disease, entity(disease, "disease", row.get("disease", "")))
    for profile in release_data.profiles:
        e = entity(f"CIViC.molecular_profile:{profile['molecular_profile_id']}",
                   "molecular_profile", profile["name"])  # fmt: skip
        seen[e.id] = e
    for variant in release_data.variants:
        e = entity(f"CIViC.variant:{variant['variant_id']}", "variant",
                   f"{variant.get('feature_name', '')} {variant.get('variant', '')}".strip())  # fmt: skip
        seen[e.id] = e
    for item in therapies.values():
        for therapy in item["therapies"]:
            xrefs = (f"NCIt:{therapy['ncitId']}",) if therapy.get("ncitId") else ()
            e = entity(
                f"CIViC.therapy:{therapy['id']}", "therapy", therapy["name"], xrefs
            )
            seen.setdefault(e.id, e)
    return seen.values()


def profile_civic(
    rows: list[dict[str, Any]],
    entities: list[dict[str, Any]] | None = None,
    focus_gene: str = "HGNC:3236",
) -> dict[str, Any]:
    """CIViC-specific quality counts over exported assertion rows."""
    from collections import Counter, defaultdict

    def of(predicate: str) -> list[dict[str, Any]]:
        return [r for r in rows if r["predicate"] == predicate]

    evidence = {r["subject"]: r for r in of("HAS_PROFILE")}
    profile_of = {e: r["object"] for e, r in evidence.items()}
    diseases = {r["subject"]: r["object"] for r in of("IN_DISEASE")}
    therapies: dict[str, list[str]] = defaultdict(list)
    for r in of("WITH_THERAPY"):
        therapies[r["subject"]].append(r["object"])
    attr = {e: r["attributes"] for e, r in evidence.items()}

    # Clinical disagreement: the same profile, therapy set and disease reported
    # both as sensitivity and as resistance by supporting evidence.
    groups: dict[tuple, set[str]] = defaultdict(set)
    for e, a in attr.items():
        if (
            a.get("evidence_type") == "Predictive"
            and a.get("evidence_direction") == "Supports"
        ):
            key = (profile_of[e], tuple(sorted(therapies.get(e, []))), diseases.get(e))
            groups[key].add(a.get("significance", ""))
    conflicts = [
        k for k, s in groups.items() if {"Sensitivity/Response", "Resistance"} <= s
    ]

    focus_variants = {
        r["subject"] for r in of("VARIANT_OF") if r["object"] == focus_gene
    }
    focus_profiles = {
        r["subject"]
        for r in of("HAS_VARIANT")
        if r["object"] in focus_variants and r["attributes"].get("role") == "component"
    }
    focus_evidence = [e for e, p in profile_of.items() if p in focus_profiles]
    names = {x["id"]: x["label"] for x in entities or []}
    therapy_entities = [x for x in entities or [] if x["kind"] == "therapy"]
    report = {
        "evidence_items": len(evidence),
        "evidence_type": dict(Counter(a.get("evidence_type") for a in attr.values()).most_common()),
        "evidence_level": dict(sorted(Counter(a.get("evidence_level") for a in attr.values()).items())),
        "significance": dict(Counter(a.get("significance") for a in attr.values()).most_common(8)),
        "with_disease": len(diseases),
        "disease_without_doid": sum(1 for d in diseases.values() if not d.startswith("DOID:")),
        "therapy_links": sum(len(t) for t in therapies.values()),
        "distinct_therapies": len({t for ts in therapies.values() for t in ts}),
        "therapies_with_ncit": sum(1 for t in therapy_entities if t["xrefs"]),
        "therapy_entities": len(therapy_entities),
        "compound_profiles": len({r["subject"] for r in of("HAS_VARIANT")
                                  if r["attributes"].get("profile_logic") != "single"}),
        "excluded_variant_links": sum(1 for r in of("HAS_VARIANT") if r["attributes"].get("role") == "excluded"),
        "variants_mapped_to_hgnc": sum(1 for r in of("VARIANT_OF") if r["attributes"].get("gene_mapping") == "hgnc"),
        "variants_entrez_only": sum(1 for r in of("VARIANT_OF") if r["attributes"].get("gene_mapping") == "entrez_only"),
        "fusion_partner_links": len(of("FUSION_PARTNER")),
        "fusion_partners_unmapped": sum(1 for r in of("FUSION_PARTNER") if r["object"].startswith("NCBIGene:")),
        "sensitivity_resistance_conflicts": len(conflicts),
        "focus": {
            "gene": focus_gene,
            "evidence_items": len(focus_evidence),
            "evidence_type": dict(Counter(attr[e].get("evidence_type") for e in focus_evidence).most_common()),
            "significance": dict(Counter(attr[e].get("significance") for e in focus_evidence).most_common()),
            "top_therapies": dict(Counter(names.get(t, t) for e in focus_evidence
                                          for t in therapies.get(e, [])).most_common(8)),
            "conflicts": [
                {"profile": names.get(p, p), "therapies": [names.get(t, t) for t in ts],
                 "disease": names.get(d, d) if d else None}
                for p, ts, d in conflicts if p in focus_profiles
            ],
        },
    }  # fmt: skip
    return report
