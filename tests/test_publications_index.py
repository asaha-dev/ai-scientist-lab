from pathlib import Path

import numpy as np
import pytest
from lab_publications.index import VectorIndex

DIM = 4


def vec(*xs: float) -> np.ndarray:
    return np.asarray(xs, dtype=np.float32)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return tmp_path / "indexes" / "publications" / "embeddings.sqlite"


def test_add_get_round_trip(db: Path) -> None:
    index = VectorIndex(db, space="m|p", dim=DIM)
    index.add({"a": vec(1, 0, 0, 0), "b": vec(0, 1, 0, 0)})
    got = index.get(["a", "b", "missing"])
    assert set(got) == {"a", "b"}
    np.testing.assert_array_equal(got["a"], vec(1, 0, 0, 0))
    assert index.count() == 2


def test_add_replaces_existing_vector(db: Path) -> None:
    index = VectorIndex(db, space="m|p", dim=DIM)
    index.add({"a": vec(1, 0, 0, 0)})
    index.add({"a": vec(0, 0, 0, 1)})
    np.testing.assert_array_equal(index.get(["a"])["a"], vec(0, 0, 0, 1))
    assert index.count() == 1


def test_spaces_are_isolated(db: Path) -> None:
    qwen = VectorIndex(db, space="qwen|x", dim=DIM)
    bge = VectorIndex(db, space="bge|x", dim=DIM)
    qwen.add({"a": vec(1, 0, 0, 0)})
    assert bge.get(["a"]) == {}
    assert bge.nearest(vec(1, 0, 0, 0)) == []


def test_nearest_orders_by_cosine_distance(db: Path) -> None:
    index = VectorIndex(db, space="m|p", dim=DIM)
    index.add(
        {"same": vec(1, 0, 0, 0), "close": vec(1, 0.2, 0, 0), "far": vec(0, 0, 1, 0)}
    )
    result = index.nearest(vec(2, 0, 0, 0), k=2)  # magnitude doesn't matter for cosine
    assert [key for key, _ in result] == ["same", "close"]
    assert result[0][1] == pytest.approx(0.0, abs=1e-6)


def test_nearest_can_be_restricted_to_a_set(db: Path) -> None:
    index = VectorIndex(db, space="m|p", dim=DIM)
    index.add({"g1": vec(1, 0, 0, 0), "g2": vec(0, 1, 0, 0), "r1": vec(1, 0.01, 0, 0)})
    found = index.nearest(vec(1, 0, 0, 0), k=5, among={"g1", "g2"})
    assert [k for k, _ in found] == ["g1", "g2"]


def test_wrong_dimension_is_rejected(db: Path) -> None:
    index = VectorIndex(db, space="m|p", dim=DIM)
    with pytest.raises(ValueError, match="4-dim"):
        index.add({"a": vec(1, 0, 0)})


def test_vectors_survive_reopening(db: Path) -> None:
    with VectorIndex(db, space="m|p", dim=DIM) as index:
        index.add({"a": vec(1, 2, 3, 4)})
    with VectorIndex(db, space="m|p", dim=DIM) as index:
        np.testing.assert_array_equal(index.get(["a"])["a"], vec(1, 2, 3, 4))
