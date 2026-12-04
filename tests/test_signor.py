from lab_biomedical.signor import parse_signor


def test_signed_assertion(tmp_path):
    path = tmp_path / "signor.tsv"
    path.write_text(
        "IDA\tDATABASEA\tIDB\tDATABASEB\tEFFECT\tSIGNOR_ID\tPMID\n"
        "P1\tUNIPROT\tP2\tUNIPROT\tup-regulates activity\tDEMO1\t123\n"
    )
    assertion, = parse_signor(path, "synthetic-test")
    assert assertion.sign == 1
    assert assertion.subject == "UNIPROT:P1"
    assert assertion.row()["id"] == assertion.id
    assert "123" in assertion.context
