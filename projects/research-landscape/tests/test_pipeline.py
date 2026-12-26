from biotech_landscape.radar.fetchers.base import Item
from biotech_landscape.radar.pipeline import dedup
from biotech_landscape.radar.pipeline import filter as pfilter


def make(id_: str, title: str = "", text: str = "", axis: str = "a") -> Item:
    return Item(id_, title, "https://example.org", "src", "2026-01-01", axis, text)


def test_filter_new_drops_seen_ids():
    items = [make("x"), make("y")]
    assert [i.id for i in dedup.filter_new(items, {"x"})] == ["y"]


def test_seen_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(dedup, "SEEN_PATH", tmp_path / "seen.json")
    assert dedup.load_seen() == set()
    dedup.save_seen({"b", "a"})
    assert dedup.load_seen() == {"a", "b"}


def test_keyword_filter_is_case_insensitive_over_title_and_text():
    config = {"keywords": ["Foundation Model"]}
    assert pfilter.passes(make("1", title="A foundation model for cells"), config)
    assert pfilter.passes(make("2", text="new FOUNDATION MODEL"), config)
    assert not pfilter.passes(make("3", title="Unrelated"), config)


def test_axis_without_keywords_passes_everything():
    items = [make("1", axis="open"), make("2", axis="strict", title="nothing")]
    config = {"strict": {"keywords": ["gpu"]}}
    assert [i.id for i in pfilter.apply(items, config)] == ["1"]
