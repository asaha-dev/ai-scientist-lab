from lab_biomedical.civic import parse_civic
from lab_biomedical.omnipath import parse_omnipath


def test_omnipath_conflicting_sign(tmp_path):
    path = tmp_path / "interactions.tsv"
    path.write_text("source\ttarget\tis_directed\tis_stimulation\tis_inhibition\tsources\treferences\nP1\tP2\t1\t1\t1\tDemo\t123\n")
    row, = parse_omnipath(path, "fixture")
    assert row.sign is None
    assert row.predicate == "directed_interaction"


def test_civic_preserves_evidence(tmp_path):
    path = tmp_path / "evidence.tsv"
    path.write_text("evidence_id\tmolecular_profile_id\tdisease\tevidence_type\tevidence_direction\tsignificance\tdoid\n1\t2\tDemo\tPredictive\tSupports\tSensitivity\t123\n")
    row, = parse_civic(path, "fixture")
    assert row.object == "DOID:123"
    assert row.sign is None
    assert "Sensitivity" in row.context
