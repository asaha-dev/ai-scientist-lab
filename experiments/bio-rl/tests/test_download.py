import hashlib
import re

from bio_rl.data.download import is_current, sha256_of
from bio_rl.data.sources import SOURCES


def test_sha256_matches_hashlib(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"medqa" * 1000)
    assert sha256_of(path) == hashlib.sha256(b"medqa" * 1000).hexdigest()


def test_sources_are_pinned_and_unique():
    assert len({s.name for s in SOURCES}) == len(SOURCES)
    for s in SOURCES:
        assert re.fullmatch(r"[0-9a-f]{40}", s.revision), s.name


def _entry(tmp_path, source, content=b"rows"):
    split = tmp_path / source.name / "train.parquet"
    split.parent.mkdir(parents=True)
    split.write_bytes(content)
    return {
        "hf_id": source.hf_id,
        "config": source.config,
        "revision": source.revision,
        "splits": {
            "train": {
                "path": f"{source.name}/train.parquet",
                "rows": 1,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        },
    }


def test_is_current_when_files_match_manifest(tmp_path):
    source = SOURCES[0]
    assert is_current(source, _entry(tmp_path, source), tmp_path)


def test_not_current_when_file_changed_or_missing(tmp_path):
    source = SOURCES[0]
    entry = _entry(tmp_path, source)
    (tmp_path / source.name / "train.parquet").write_bytes(b"edited")
    assert not is_current(source, entry, tmp_path)
    (tmp_path / source.name / "train.parquet").unlink()
    assert not is_current(source, entry, tmp_path)


def test_not_current_when_revision_differs_or_no_entry(tmp_path):
    source = SOURCES[0]
    entry = _entry(tmp_path, source) | {"revision": "0" * 40}
    assert not is_current(source, entry, tmp_path)
    assert not is_current(source, None, tmp_path)
