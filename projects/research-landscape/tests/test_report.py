import importlib
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import pytest
import research_landscape
from lab_datasets.http import TransientSourceError
from lab_industry import Dataset, load_dataset
from lab_industry.schemas import Money
from lab_publications import Publication, Scheme
from research_landscape.monitoring import RunReport
from research_landscape.report import deal_rows, format_money, render

TODAY = date(2026, 12, 26)


class Page(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.links: list[str] = []
        self.loaded: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(values["id"] or "")
        if tag == "a":
            self.links.append(values.get("href") or "")
        if values.get("src") or tag == "link":
            self.loaded.append(tag)


@pytest.fixture(scope="module")
def data() -> Dataset:
    return load_dataset()


def paper(title: str, url: str) -> Publication:
    return Publication(
        id="doi:10.1/x", identifiers={Scheme.DOI: "10.1/x"}, title=title, url=url
    )


@pytest.mark.parametrize(
    ("millions", "currency", "expected"),
    [
        ("115", "USD", "$115M"),
        ("2750", "USD", "$2.75B"),
        ("1000", "EUR", "EUR 1B"),
        ("0", "USD", "$0M"),
    ],
)
def test_format_money(millions: str, currency: str, expected: str) -> None:
    assert format_money(Money(millions=Decimal(millions), currency=currency)) == (
        expected
    )


def test_undisclosed_money_is_empty() -> None:
    assert format_money(None) == ""


def test_deals_are_newest_first_and_complete(data: Dataset) -> None:
    rows = deal_rows(data)
    assert len(rows) == len(data.deals)
    assert [r.order for r in rows] == sorted((r.order for r in rows), reverse=True)


def test_page_is_self_contained_with_a_section_per_organisation(data: Dataset) -> None:
    page = Page(render(data, {}, TODAY))
    assert page.loaded == []
    assert len(page.ids) == len(set(page.ids))
    assert {f"org-{o}" for o in data.orgs} <= set(page.ids)
    internal = {link[1:] for link in page.links if link.startswith("#")}
    assert internal <= set(page.ids)


def test_fetched_text_is_escaped_and_unsafe_urls_are_not_linked(data: Dataset) -> None:
    org = next(iter(data.orgs))
    html = render(
        data, {org: [paper("<script>alert(1)</script>", "javascript:alert(1)")]}, TODAY
    )
    assert "<script>alert(1)" not in html
    assert "&lt;script&gt;alert(1)" in html
    assert "javascript:alert" not in html


def test_build_writes_the_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAB_DATA_ROOT", str(tmp_path))
    assert research_landscape.main(["build"]) == 0
    assert (tmp_path / "results/research-landscape/index.html").exists()


def test_publication_outage_is_reported_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise TransientSourceError("Europe PMC still failing")

    monkeypatch.setenv("LAB_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr("research_landscape.publications.refresh", fail)
    assert research_landscape.main(["publications", "--org", "insilico"]) == 1
    assert "Europe PMC still failing" in capsys.readouterr().err


@pytest.mark.parametrize(("feed_items", "code"), [(0, 1), (3, 0)])
def test_monitor_fails_only_when_nothing_was_fetched(
    feed_items: int, code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = importlib.import_module("research_landscape.monitoring.run")
    report = RunReport(fetched={"feeds": feed_items}, errors={"papers": "down"})
    monkeypatch.setenv("LAB_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(module, "run", lambda *_args: report)
    assert module.main() == code
