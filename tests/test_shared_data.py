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


def test_layout_helpers_and_secret_permissions(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.initialize()
    assert (
        storage.database("publications") == tmp_path / "databases/publications.sqlite"
    )
    assert storage.state("research-landscape") == tmp_path / "state/research-landscape"
    assert storage.index("publications") == tmp_path / "indexes/publications"
    assert (tmp_path / "secrets").stat().st_mode & 0o777 == 0o700
    with pytest.raises(ValueError):
        storage.processed("../x")
    with pytest.raises(ValueError):
        storage.raw("Has Spaces")


def test_initialize_leaves_existing_secret_permissions_alone(tmp_path):
    (tmp_path / "secrets").mkdir(mode=0o750)
    (tmp_path / "secrets").chmod(0o750)
    LocalStorage(tmp_path).initialize()
    assert (tmp_path / "secrets").stat().st_mode & 0o777 == 0o750


def test_backup_sqlite_copies_an_open_database_and_never_overwrites(tmp_path):
    import sqlite3

    from lab_storage import backup_sqlite

    source = tmp_path / "live.sqlite"
    conn = sqlite3.connect(source)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (x)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    target = backup_sqlite(source, tmp_path / "backups" / "live.sqlite")
    copy = sqlite3.connect(target)
    assert copy.execute("SELECT x FROM t").fetchall() == [(1,)]
    copy.close()
    conn.close()
    with pytest.raises(FileExistsError):
        backup_sqlite(source, target)
