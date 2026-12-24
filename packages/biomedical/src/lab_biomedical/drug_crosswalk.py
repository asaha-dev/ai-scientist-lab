"""Link CIViC therapies to molecular-layer drug entities by identifier.

CIViC names a therapy by NCIt code; SIGNOR names drugs by ChEBI, PubChem or
DrugBank id. Two published routes connect them, both read from one dated
snapshot (see fetch_drug_crosswalk.py):

- ncit: the NCIt concept's own CHEBI_ID property (NCIt, CC BY 4.0);
- wikidata: NCIt concept -> FDA UNII -> the Wikidata item carrying that UNII
  -> its ChEBI, DrugBank and PubChem ids (Wikidata, CC0).

No names are compared. A link is emitted only to an entity already in the graph,
and a therapy whose routes reach two different graph entities is rejected
rather than guessed. Links are SAME_AS assertions, so nodes are never merged.
"""

import json
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from lab_biomedical import Assertion, Reject

SOURCE = "drug-crosswalk"


@dataclass(frozen=True)
class Candidate:
    target: str
    route: str
    via: str  # the identifier that produced the link: a UNII or Wikidata item


def wikidata_targets(row: Mapping[str, str]) -> Iterator[str]:
    if row.get("chebi"):
        yield f"CHEBI:{row['chebi']}"
    if row.get("drugbank"):
        yield f"DrugBank:{row['drugbank']}"
    if row.get("pubchem"):
        yield f"PubChem.compound:{row['pubchem']}"


def candidates(ncit: str, snapshot: Mapping[str, Any]) -> list[Candidate]:
    """Every identifier either route reaches from one NCIt code."""
    concept = snapshot["ncit"]["concepts"].get(ncit, {})
    found = []
    if concept.get("CHEBI_ID"):
        found.append(Candidate(concept["CHEBI_ID"], "ncit", f"NCIt:{ncit}"))
    unii = concept.get("FDA_UNII_Code")
    if unii:
        for row in snapshot["wikidata"]["rows"]:
            if row["unii"] == unii:
                found += [
                    Candidate(target, "wikidata", f"wikidata:{row['item']}")
                    for target in wikidata_targets(row)
                ]
    return found


def therapy_ncit(entities: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """CIViC therapy entity id -> NCIt code, from the CIViC export's xrefs."""
    result = {}
    for entity in entities:
        if entity.get("kind") != "therapy":
            continue
        for xref in entity.get("xrefs", []):
            if xref.startswith("NCIt:"):
                result[entity["id"]] = xref.removeprefix("NCIt:")
    return result


def parse_drug_crosswalk(
    snapshot: Mapping[str, Any],
    therapies: Mapping[str, str],
    known: set[str],
    release: str,
    rejects: list[Reject],
) -> Iterator[Assertion]:
    """SAME_AS from each CIViC therapy to the one graph entity its routes reach."""
    unii_of = {
        code: concept.get("FDA_UNII_Code", "")
        for code, concept in snapshot["ncit"]["concepts"].items()
    }
    for line, (therapy, ncit) in enumerate(sorted(therapies.items()), start=1):
        by_target: dict[str, list[Candidate]] = defaultdict(list)
        for candidate in candidates(ncit, snapshot):
            if candidate.target in known:
                by_target[candidate.target].append(candidate)
        if not by_target:
            continue
        if len(by_target) > 1:
            reason = (
                f"NCIt:{ncit} reaches {len(by_target)} graph entities: "
                + ", ".join(sorted(by_target))
            )
            rejects.append(Reject(line, reason, therapy))
            continue
        ((target, found),) = by_target.items()
        routes = sorted({c.route for c in found})
        via = sorted({c.via for c in found})
        yield Assertion(
            subject=therapy,
            predicate="SAME_AS",
            object=target,
            source=SOURCE,
            release=release,
            record_id=f"NCIt:{ncit}",
            context=json.dumps({"ncit": ncit, "routes": routes, "via": via}),
            attributes={
                "evidence_class": "identity_mapping",
                "routes": routes,
                "ncit": f"NCIt:{ncit}",
                "unii": unii_of.get(ncit, ""),
                "via": via,
            },
        )
