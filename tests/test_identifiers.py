import pytest
from lab_biomedical.hgnc import parse_hgnc, parse_hgnc_genes, profile_hgnc
from lab_biomedical.identifiers import normalize_identifier


def test_namespace_normalization():
    assert normalize_identifier("UNIPROT:p00533") == "UniProt:P00533"
    assert normalize_identifier("UniProt:P00533-2") == "UniProt:P00533-2"
    with pytest.raises(ValueError):
        normalize_identifier("HGNC:EGFR")


def test_gene_protein_links(tmp_path):
    path = tmp_path / "hgnc.tsv"
    path.write_text(
        "hgnc_id\tsymbol\tstatus\tuniprot_ids\nHGNC:3236\tEGFR\tApproved\tP00533|P00534\n"
    )
    rows = list(parse_hgnc(path, "synthetic"))
    assert len(rows) == 2
    assert rows[0].subject == "HGNC:3236"
    assert rows[0].object == "UniProt:P00533"
    assert rows[0].predicate == "ENCODES"


HGNC_HEADER = (
    "hgnc_id\tsymbol\tname\tlocus_group\tlocus_type\tstatus\talias_symbol\t"
    "prev_symbol\tentrez_id\tensembl_gene_id\tuniprot_ids\n"
)


def test_gene_attributes_keep_synonyms_as_properties(tmp_path):
    path = tmp_path / "hgnc.tsv"
    path.write_text(
        HGNC_HEADER + "HGNC:3236\tEGFR\tepidermal growth factor receptor\t"
        "protein-coding gene\tgene with protein product\tApproved\tERBB1|ERRP\tERBB\t"
        "1956\tENSG00000146648\tP00533\n"
    )
    (gene,) = parse_hgnc_genes(path, "synthetic")
    assert gene.id == "HGNC:3236" and gene.kind == "gene" and gene.label == "EGFR"
    assert gene.synonyms == ("ERBB1", "ERRP", "ERBB")
    assert gene.xrefs == ("NCBIGene:1956", "Ensembl:ENSG00000146648")


def test_profile_counts_shared_and_malformed_accessions(tmp_path):
    path = tmp_path / "hgnc.tsv"
    rows = [
        "HGNC:1\tA\ta\tprotein-coding gene\tgene with protein product\tApproved\t\t\t\t\tP12345",
        "HGNC:2\tB\tb\tother\treadthrough\tApproved\t\t\t\t\tP12345|bad-id",
        "HGNC:3\tC\tc\tprotein-coding gene\tgene with protein product\tApproved\t\t\t\t\t",
    ]
    path.write_text(HGNC_HEADER + "\n".join(rows) + "\n")
    profile = profile_hgnc(path)
    assert profile["uniprot_shared_by_multiple_genes"] == 1
    assert profile["malformed_uniprot"] == ["bad-id"]
    assert profile["protein_coding_without_uniprot"] == 1
    assert profile["non_coding_with_uniprot"] == {"readthrough": 1}
    assert profile["genes_with_multiple_uniprot"] == 1
