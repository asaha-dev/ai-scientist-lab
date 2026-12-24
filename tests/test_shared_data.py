import hashlib

import pytest
from lab_datasets import Dataset, download
from lab_storage import LocalStorage


def test_storage(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.initialize()
    assert storage.path("databases").is_dir()
    with pytest.raises(ValueError):
        storage.path("../escape")


def test_cached_dataset(tmp_path):
    storage = LocalStorage(tmp_path)
    data = b"example"
    dataset = Dataset(
        "example",
        "v1",
        "https://example.org/data",
        "data.csv",
        hashlib.sha256(data).hexdigest(),
        "CC0",
    )
    target = storage.path("raw/example/v1/data.csv")
    target.parent.mkdir(parents=True)
    target.write_bytes(data)
    assert download(dataset, storage) == target
    target.write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        download(dataset, storage)
