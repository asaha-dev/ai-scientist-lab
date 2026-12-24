from lab_biomedical.civic import (
    CivicRelease,
    parse_civic,
    parse_civic_entities,
    profile_roles,
    therapies_agree,
)
from lab_biomedical.omnipath import parse_omnipath


def test_omnipath_conflicting_sign(tmp_path):
    path = tmp_path / "interactions.tsv"
    path.write_text(
        "source\ttarget\tis_directed\tis_stimulation\tis_inhibition\tsources\treferences\nP1\tP2\t1\t1\t1\tDemo\t123\n"
    )
    (row,) = parse_omnipath(path, "fixture")
    assert row.sign is None
    assert row.predicate == "directed_interaction"


def evidence(
    eid, mp, therapies="", disease="Lung Cancer", doid="1324", etype="Predictive"
):
    return {"evidence_id": eid, "molecular_profile_id": mp, "disease": disease, "doid": doid,
            "therapies": therapies, "evidence_type": etype, "evidence_direction": "Supports",
            "significance": "Sensitivity/Response", "evidence_level": "B", "rating": "4",
            "source_type": "PubMed", "citation_id": "123", "nct_ids": "", "variant_origin": "Somatic",
            "therapy_interaction_type": "", "is_flagged": "false"}  # fmt: skip


RELEASE = CivicRelease(
    evidence=[
        evidence("1", "10", therapies="Drug A,Inhibitor 1,2"),  # second name has a comma
        evidence("2", "11", disease="", doid="", etype="Functional"),
        evidence("3", "10", therapies="Drug B"),  # snapshot disagrees
    ],
    profiles=[
        {"molecular_profile_id": "10", "name": "EGFR L858R", "variant_ids": "100"},
        {"molecular_profile_id": "11", "name": "CD274 Expression AND NOT EGFR L858R",
         "variant_ids": "101, 100"},
        {"molecular_profile_id": "12", "name": "MET Amplification AND ( MET Splice Site (c.1A>T) OR EGFR L858R )",
         "variant_ids": "102, 103, 100"},
    ],
    variants=[
        {"variant_id": "100", "feature_type": "Gene", "feature_id": "1", "feature_name": "EGFR", "variant": "L858R", "entrez_id": "1956"},
        {"variant_id": "101", "feature_type": "Gene", "feature_id": "2", "feature_name": "CD274", "variant": "Expression", "entrez_id": "29126"},
        {"variant_id": "102", "feature_type": "Gene", "feature_id": "3", "feature_name": "MET", "variant": "Amplification", "entrez_id": "4233"},
        {"variant_id": "103", "feature_type": "Gene", "feature_id": "3", "feature_name": "MET", "variant": "Splice Site (c.1A>T)", "entrez_id": "4233"},
        {"variant_id": "104", "feature_type": "Fusion", "feature_id": "4", "feature_name": "BCR::ABL1", "variant": "Fusion", "entrez_id": ""},
    ],
    features=[{"feature_id": "4", "five_prime_gene_entrez_id": "613", "three_prime_gene_entrez_id": "25"}],
)  # fmt: skip
THERAPIES = {
    "1": {"id": 1, "therapyInteractionType": "COMBINATION", "therapies": [
        {"id": 7, "name": "Drug A", "ncitId": "C1"}, {"id": 8, "name": "Inhibitor 1,2", "ncitId": None}]},
    "3": {"id": 3, "therapyInteractionType": None, "therapies": []},
}  # fmt: skip
ENTREZ = {
    "1956": "HGNC:3236",
    "29126": "HGNC:17635",
    "4233": "HGNC:7029",
    "613": "HGNC:1014",
}


def by(rows, predicate):
    return [r for r in rows if r.predicate == predicate]


def test_civic_evidence_nodes_keep_combinations_and_context():
    rejects = []
    rows = list(parse_civic(RELEASE, THERAPIES, ENTREZ, "r", rejects))
    therapies = by(rows, "WITH_THERAPY")
    assert {r.object for r in therapies} == {"CIViC.therapy:7", "CIViC.therapy:8"}
    assert {r.subject for r in therapies} == {
        "CIViC.evidence:1"
    }  # one claim, two drugs
    assert therapies[0].attributes["therapy_interaction"] == "combination"
    assert therapies[0].attributes["evidence_class"] == "clinical"
    assert therapies[0].attributes["pmids"] == ["123"] and therapies[0].sign is None
    diseases = by(rows, "IN_DISEASE")
    assert [r.subject for r in diseases] == [
        "CIViC.evidence:1",
        "CIViC.evidence:3",
    ]  # 2 has none
    assert diseases[0].object == "DOID:1324"
    assert [(r.reason, r.record_id) for r in rejects] == [
        ("therapies differ between release and API snapshot", "EID3")
    ]


def test_civic_profiles_respect_not_and_brackets():
    rows = list(parse_civic(RELEASE, THERAPIES, ENTREZ, "r", []))
    roles = {
        (r.subject, r.object): r.attributes["role"] for r in by(rows, "HAS_VARIANT")
    }
    assert roles[("CIViC.molecular_profile:11", "CIViC.variant:100")] == "excluded"
    assert roles[("CIViC.molecular_profile:11", "CIViC.variant:101")] == "component"
    assert roles[("CIViC.molecular_profile:12", "CIViC.variant:103")] == "component"
    assert (
        profile_roles("A X AND ( B Y OR C Z )", {"1": "A X", "2": "B Y", "3": "C Z"})[0]
        == "mixed"
    )


def test_civic_variants_link_to_hgnc_genes_and_fusion_partners():
    rows = list(parse_civic(RELEASE, THERAPIES, ENTREZ, "r", []))
    genes = {r.subject: r.object for r in by(rows, "VARIANT_OF")}
    assert genes["CIViC.variant:100"] == "HGNC:3236"
    partners = {
        (r.object, r.attributes["fusion_end"]) for r in by(rows, "FUSION_PARTNER")
    }
    assert partners == {
        ("HGNC:1014", "5_prime"),
        ("NCBIGene:25", "3_prime"),
    }  # 25 unmapped


def test_civic_therapy_comparison_and_entities():
    assert therapies_agree("Drug A,Inhibitor 1,2", ["Inhibitor 1,2", "Drug A"])
    assert not therapies_agree("Drug B", [])
    entities = {e.id: e for e in parse_civic_entities(RELEASE, THERAPIES, "r")}
    assert entities["CIViC.therapy:7"].xrefs == ("NCIt:C1",)
    assert (
        entities["CIViC.molecular_profile:11"].label
        == "CD274 Expression AND NOT EGFR L858R"
    )
    assert entities["CIViC.evidence:2"].kind == "evidence"
