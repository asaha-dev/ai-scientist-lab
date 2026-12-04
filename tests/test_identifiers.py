import pytest

from lab_biomedical.hgnc import parse_hgnc
from lab_biomedical.identifiers import normalize_identifier


def test_namespace_normalization():
    assert normalize_identifier("UNIPROT:p00533") == "UniProt:P00533"
    assert normalize_identifier("UniProt:P00533-2") == "UniProt:P00533-2"
    with pytest.raises(ValueError):
        normalize_identifier("HGNC:EGFR")


def test_gene_protein_links(tmp_path):
    path = tmp_path / "hgnc.tsv"
    path.write_text("hgnc_id\tsymbol\tstatus\tuniprot_ids\nHGNC:3236\tEGFR\tApproved\tP00533|P00534\n")
    rows = list(parse_hgnc(path, "synthetic"))
    assert len(rows) == 2
    assert rows[0].subject == "HGNC:3236"
    assert rows[0].object == "UniProt:P00533"
    assert rows[0].predicate == "ENCODES"
