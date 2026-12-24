from io import StringIO

import pytest
from lab_datasets.tcga import case_split, read_counts


def test_counts():
    assert read_counts(
        StringIO("# metadata\ngene_id\tunstranded\nN_unmapped\t1\nENSG1.1\t4\n")
    ) == {"ENSG1.1": 4}


def test_duplicate():
    with pytest.raises(ValueError):
        read_counts(StringIO("gene_id\tunstranded\nENSG1\t1\nENSG1\t2\n"))


def test_split():
    assert case_split("case1") == case_split("case1")
    assert case_split("case1") in {"train", "validation", "test"}
