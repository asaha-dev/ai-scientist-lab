from lab_biomedical import Assertion
from lab_biomedical.quality import base_accession, profile_assertions


def test_profile_counts_conflicts_mapping_and_focus():
    rows = [
        Assertion(
            "UniProt:P1",
            "up-regulates",
            "UniProt:P2",
            "s",
            "r",
            "1",
            sign=1,
            attributes={"pmids": ["1"], "taxon": "NCBITaxon:9606"},
        ).row(),
        Assertion(
            "UniProt:P1",
            "down-regulates",
            "UniProt:P2",
            "s",
            "r",
            "2",
            sign=-1,
            attributes={"other_references": ["Other"]},
        ).row(),
        Assertion("UniProt:P3-2", "form complex", "SIGNOR:C1", "s", "r", "3").row(),
    ]
    report = profile_assertions(
        rows,
        [{"reason": "bad id"}],
        gene_mapped_proteins={"P1", "P3"},
        focus="UniProt:P1",
    )
    assert report["pairs_with_conflicting_signs"] == 1
    assert report["uniprot_without_hgnc_gene"] == 1  # P2; the P3 isoform maps via P3
    assert report["uniprot_isoform_or_chain"] == 1
    assert report["with_pubmed"] == 1 and report["only_non_pubmed_reference"] == 1
    assert report["taxon"] == {"unspecified": 2, "NCBITaxon:9606": 1}
    assert report["focus"]["assertions"] == 2
    assert report["reject_reasons"] == {"bad id": 1}


def test_base_accession_strips_isoform_and_chain():
    assert base_accession("UniProt:P01189-PRO_0000024969") == "P01189"
    assert base_accession("UniProt:P00533-2") == "P00533"
