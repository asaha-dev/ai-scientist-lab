import pytest
from lab_biomedical.signor import entity_id, parse_signor, parse_signor_entities

HEADER = (
    "ENTITYA\tTYPEA\tIDA\tDATABASEA\tENTITYB\tTYPEB\tIDB\tDATABASEB\tEFFECT\t"
    "MECHANISM\tRESIDUE\tTAX_ID\tCELL_DATA\tTISSUE_DATA\tPMID\tDIRECT\tSIGNOR_ID\n"
)


def write(tmp_path, *rows):
    path = tmp_path / "signor.tsv"
    path.write_text(HEADER + "".join(row + "\n" for row in rows))
    return path


def test_signed_assertion_with_attributes(tmp_path):
    path = write(
        tmp_path,
        "A\tprotein\tP1\tUNIPROT\tB\tprotein\tP2\tUNIPROT\tup-regulates activity\t"
        "phosphorylation\tTyr1068\t9606\tBTO:0000007;BTO:0000567\t\t123|NBK1\tt\tDEMO1",
    )
    (assertion,) = parse_signor(path, "synthetic-test")
    assert assertion.sign == 1
    assert assertion.subject == "UniProt:P1"
    assert assertion.row()["id"] == assertion.id
    assert "123" in assertion.context
    assert assertion.attributes == {
        "evidence_class": "molecular_mechanistic",
        "pmids": ["123"],
        "other_references": ["NBK1"],
        "taxon": "NCBITaxon:9606",
        "taxon_raw": "9606",
        "cell_bto": ["BTO:0000007", "BTO:0000567"],
        "mechanism": "phosphorylation",
        "residue": "Tyr1068",
        "direct": True,
        "subject_type": "protein",
        "object_type": "protein",
    }


@pytest.mark.parametrize(
    ("database", "identifier", "expected"),
    [
        ("ChEBI", "CHEBI:17747", "CHEBI:17747"),
        ("PUBCHEM", "CID:131907", "PubChem.compound:131907"),
        ("SIGNOR", "SIGNOR-C6", "SIGNOR:SIGNOR-C6"),
        ("RNAcentral", "URS000075C808_9606", "RNAcentral:URS000075C808_9606"),
        ("DRUGBANK", "DB00078", "DrugBank:DB00078"),
        ("UNIPROT", "P01189-PRO_0000024969", "UniProt:P01189-PRO_0000024969"),
    ],
)
def test_entity_namespaces(database, identifier, expected):
    assert entity_id(database, identifier) == expected


def test_unsigned_effects_and_unknown_species(tmp_path):
    path = write(
        tmp_path,
        "A\tprotein\tP1\tUNIPROT\tC\tcomplex\tSIGNOR-C1\tSIGNOR\tform complex\t"
        "binding\t\t-1\t\t\tOther\tt\tDEMO2",
    )
    (assertion,) = parse_signor(path, "synthetic-test")
    assert assertion.sign is None
    assert "taxon" not in assertion.attributes
    assert assertion.attributes["taxon_raw"] == "-1"
    assert assertion.attributes["other_references"] == ["Other"]


def test_bad_rows_raise_in_strict_mode_and_are_counted_otherwise(tmp_path):
    good = "A\tprotein\tP1\tUNIPROT\tB\tprotein\tP2\tUNIPROT\tdown-regulates\t\t\t9606\t\t\t1\tf\tOK1"
    bad = "A\tprotein\tP1\tUNIPROT\tX\tthing\tX1\tNEWDB\tup-regulates\t\t\t9606\t\t\t1\tf\tBAD1"
    path = write(tmp_path, good, bad)
    with pytest.raises(ValueError, match="Unsupported SIGNOR database"):
        list(parse_signor(path, "synthetic-test"))
    rejects = []
    (assertion,) = parse_signor(path, "synthetic-test", rejects)
    assert assertion.sign == -1 and assertion.attributes["direct"] is False
    assert [(r.line, r.record_id) for r in rejects] == [(3, "BAD1")]


def test_entities_are_typed_and_deduplicated(tmp_path):
    row = "EGFR\tprotein\tP00533\tUNIPROT\tERK\tproteinfamily\tSIGNOR-PF1\tSIGNOR\tup-regulates\t\t\t9606\t\t\t1\tt\tE1"
    path = write(tmp_path, row, row.replace("E1", "E2"))
    entities = {e.id: (e.kind, e.label) for e in parse_signor_entities(path, "r")}
    assert entities == {
        "UniProt:P00533": ("protein", "EGFR"),
        "SIGNOR:SIGNOR-PF1": ("proteinfamily", "ERK"),
    }
