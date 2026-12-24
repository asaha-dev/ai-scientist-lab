import io
from contextlib import contextmanager

import pytest
from lab_biomedical.graph import apply_schema, load_rows, schema_statements
from lab_datasets import fetch_file


class RecordingDriver:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict | None]] = []

    def execute_query(self, query_, parameters_=None, **kwargs):
        self.calls.append((query_, parameters_))


def test_schema_statements_skip_comments_and_blanks():
    text = "// header\nCREATE CONSTRAINT a IF NOT EXISTS FOR (n:A) REQUIRE n.id IS UNIQUE;\n\n;"
    assert schema_statements(text) == [
        "CREATE CONSTRAINT a IF NOT EXISTS FOR (n:A) REQUIRE n.id IS UNIQUE"
    ]
    driver = RecordingDriver()
    assert apply_schema(driver, text) == 1


def test_load_rows_batches_and_flushes_remainder():
    driver = RecordingDriver()
    rows = [{"id": str(i)} for i in range(5)]
    assert load_rows(driver, "UPSERT", rows, batch_size=2) == 5
    assert [len(params["rows"]) for _, params in driver.calls] == [2, 2, 1]
    with pytest.raises(ValueError):
        load_rows(driver, "UPSERT", rows, batch_size=0)


def fake_opener(payload: bytes, final_url: str = "https://example.org/data"):
    @contextmanager
    def opener(url):
        response = io.BytesIO(payload)
        response.geturl = lambda: final_url
        yield response

    return opener


def test_fetch_file_pins_then_reuses(tmp_path):
    target = tmp_path / "raw/source/v1/data.tsv"
    first = fetch_file(
        "https://example.org/data", target, opener=fake_opener(b"a\tb\n")
    )
    assert first.downloaded and first.bytes == 4 and len(first.sha256) == 64
    again = fetch_file(
        "https://example.org/data", target, first.sha256, opener=fake_opener(b"changed")
    )
    assert not again.downloaded and again.sha256 == first.sha256


def test_fetch_file_rejects_mismatch_and_insecure_redirect(tmp_path):
    with pytest.raises(ValueError, match="checksum"):
        fetch_file("https://example.org/d", tmp_path / "a", "0" * 64, fake_opener(b"x"))
    assert not (tmp_path / "a").exists()
    with pytest.raises(ValueError, match="redirect"):
        fetch_file(
            "https://example.org/d",
            tmp_path / "b",
            opener=fake_opener(b"x", "http://x"),
        )
    assert list(tmp_path.iterdir()) == []
