import hashlib
import re

from bio_rl.data.download import sha256_of
from bio_rl.data.sources import SOURCES


def test_sha256_matches_hashlib(tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"medqa" * 1000)
    assert sha256_of(path) == hashlib.sha256(b"medqa" * 1000).hexdigest()


def test_sources_are_pinned_and_unique():
    assert len({s.name for s in SOURCES}) == len(SOURCES)
    for s in SOURCES:
        assert re.fullmatch(r"[0-9a-f]{40}", s.revision), s.name
