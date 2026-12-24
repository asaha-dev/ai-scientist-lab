from lab_biomedical.clinical import parse_clinical_evidence
from lab_biomedical.crosswalk import parse_crosswalk


def test_contextual_evidence(tmp_path):
    path = tmp_path / "evidence.tsv"
    path.write_text(
        "evidence_id\tprofile_id\tdisease_id\ttherapy_ids\tevidence_type\tdirection\tsignificance\tstatus\n1\t2\tDOID:123\tChEMBL:CHEMBL1|ChEMBL:CHEMBL2\tPredictive\tSupports\tSensitivity\tAccepted\n"
    )
    rows = list(parse_clinical_evidence(path, "synthetic"))
    assert len(rows) == 4
    assert {row.subject for row in rows} == {"CIViC-evidence:1"}
    assert all(row.sign is None for row in rows)
    assert all("Sensitivity" in row.context for row in rows)


def test_explicit_mapping(tmp_path):
    path = tmp_path / "mapping.tsv"
    path.write_text(
        "subject\tpredicate\tobject\tsource\trecord_id\nCIViC-molecular-profile:2\tHAS_VARIANT\tCIViC-variant:3\tfixture\t1\n"
    )
    (row,) = parse_crosswalk(path, "synthetic")
    assert row.predicate == "HAS_VARIANT"
