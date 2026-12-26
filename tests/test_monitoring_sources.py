"""arXiv, PubMed, Semantic Scholar, GitHub and RSS adapters against mocked APIs."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
from lab_publications import Scheme, Source
from lab_publications.sources.arxiv import ArxivClient
from lab_publications.sources.arxiv import build_query as arxiv_query
from lab_publications.sources.pubmed import PubMedClient
from lab_publications.sources.pubmed import build_query as pubmed_query
from lab_publications.sources.semantic_scholar import SemanticScholarClient
from lab_releases import Release, ReleaseSource, ReleaseStore, rss_id
from lab_releases.sources.github import GitHubClient
from lab_releases.sources.rss import Feed, FeedClient

Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return httpx.Client(transport=httpx.MockTransport(record)), seen


def no_sleep(_: float) -> None:
    pass


ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2401.01234v2</id>
    <published>2026-01-02T00:00:00Z</published>
    <title>Agents that
      plan</title>
    <summary>We study planning.</summary>
    <author><name>A. Author</name></author>
    <arxiv:doi>10.1038/s41586-026-0002</arxiv:doi>
    <arxiv:journal_ref>Nature 1 (2026)</arxiv:journal_ref>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/hep-th/9901001v1</id>
    <published>1999-01-01T00:00:00Z</published>
    <title>Old style</title>
    <summary>Strings.</summary>
  </entry>
</feed>"""


def test_arxiv_query_and_parsing() -> None:
    assert arxiv_query(["cs.LG"], ["agentic"]) == (
        '(cat:cs.LG) AND (ti:"agentic" OR abs:"agentic")'
    )
    with pytest.raises(ValueError):
        arxiv_query([], [])
    http, seen = client(lambda _: httpx.Response(200, text=ATOM))
    records = list(ArxivClient(http, sleep=no_sleep).search(["cs.LG"], ["agentic"]))
    assert [r.source_id for r in records] == ["2401.01234", "hep-th/9901001"]
    first = records[0]
    assert first.source is Source.ARXIV
    assert first.identifiers == {
        Scheme.ARXIV: "2401.01234",
        Scheme.DOI: "10.1038/s41586-026-0002",
    }
    assert first.title == "Agents that plan" and not first.is_preprint
    assert first.venue == "Nature 1 (2026)" and first.authors == ["A. Author"]
    assert records[1].is_preprint
    params = seen[0].url.params
    assert params["sortBy"] == "submittedDate" and params["max_results"] == "50"


def test_arxiv_waits_between_requests() -> None:
    sleeps: list[float] = []
    http, _ = client(lambda _: httpx.Response(200, text=ATOM))
    arxiv = ArxivClient(http, sleep=sleeps.append)
    list(arxiv.search(["cs.LG"], []))
    list(arxiv.search(["cs.LG"], []))
    assert sleeps and sleeps[0] > 0


def test_pubmed_search_then_summary() -> None:
    assert pubmed_query(["Neoplasms"], ["foundation model"]) == (
        '("Neoplasms"[MeSH]) AND ("foundation model"[Title/Abstract])'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["123"]}})
        return httpx.Response(
            200,
            json={
                "result": {
                    "uids": ["123"],
                    "123": {
                        "uid": "123",
                        "title": "Oncology model",
                        "fulljournalname": "Nature Medicine",
                        "sortpubdate": "2026/05/18 00:00",
                        "pubdate": "2026 May 18",
                        "authors": [{"name": "Smith J"}],
                        "articleids": [
                            {"idtype": "pubmed", "value": "123"},
                            {"idtype": "doi", "value": "10.1038/s41591-026-0001"},
                            {"idtype": "pmc", "value": "PMC999"},
                        ],
                    },
                }
            },
        )

    http, seen = client(handler)
    pubmed = PubMedClient(http, email="lab@example.org", sleep=no_sleep)
    [r] = list(pubmed.search("q", date(2026, 5, 1), date(2026, 5, 31)))
    assert r.identifiers == {
        Scheme.PMID: "123",
        Scheme.DOI: "10.1038/s41591-026-0001",
        Scheme.PMCID: "PMC999",
    }
    assert r.published == date(2026, 5, 18) and r.venue == "Nature Medicine"
    search = seen[0].url.params
    assert search["mindate"] == "2026/05/01" and search["maxdate"] == "2026/05/31"
    assert search["email"] == "lab@example.org" and "api_key" not in search


def test_pubmed_empty_search_makes_one_request() -> None:
    http, seen = client(
        lambda _: httpx.Response(200, json={"esearchresult": {"idlist": []}})
    )
    assert (
        list(PubMedClient(http, sleep=no_sleep).search("q", date.min, date.max)) == []
    )
    assert len(seen) == 1


def test_semantic_scholar_filters_by_date_and_skips_bad_authors() -> None:
    paper = {
        "paperId": "b" * 40,
        "title": "Recent",
        "publicationDate": "2026-05-20",
        "externalIds": {"DOI": "10.1000/s2", "ArXiv": "2605.00001", "PubMed": "77"},
        "authors": [{"name": "A"}],
        "citationCount": 4,
    }
    old = paper | {"paperId": "c" * 40, "publicationDate": "2020-01-01"}

    def handler(request: httpx.Request) -> httpx.Response:
        if "/author/404/" in request.url.path:
            return httpx.Response(404, json={"error": "not found"})
        return httpx.Response(200, json={"data": [paper, old, paper]})

    http, _ = client(handler)
    s2 = SemanticScholarClient(http, sleep=no_sleep)
    records = list(s2.papers_by_authors(["404", "1", "2"], since=date(2026, 5, 1)))
    assert [r.source_id for r in records] == ["b" * 40]  # once, despite two authors
    assert records[0].identifiers == {
        Scheme.S2: "b" * 40,
        Scheme.DOI: "10.1000/s2",
        Scheme.ARXIV: "2605.00001",
        Scheme.PMID: "77",
    }
    assert records[0].cited_by == 4


def test_github_recent_repositories() -> None:
    repos = [
        {
            "full_name": "org/new",
            "html_url": "https://github.com/org/new",
            "pushed_at": "2026-05-20T10:00:00Z",
            "description": "fresh",
        },
        {"full_name": "org/stale", "pushed_at": "2025-01-01T00:00:00Z"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if "/orgs/missing/" in request.url.path:
            return httpx.Response(404)
        return httpx.Response(200, json=repos)

    http, seen = client(handler)
    gh = GitHubClient(http, token="t", sleep=no_sleep)
    since = datetime(2026, 5, 1, tzinfo=UTC)
    found = list(gh.recent_repositories(["missing", "org"], since))
    assert [r.id for r in found] == ["github:org/new"]
    assert found[0].publisher == "GitHub / org" and found[0].kind == "repo"
    assert seen[0].headers["Authorization"] == "Bearer t"


RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>
<item><title> Post </title><link>https://blog.example/post</link>
<pubDate>Mon, 18 May 2026 10:00:00 GMT</pubDate><description>Summary</description></item>
<item><title>No link</title></item>
</channel></rss>"""


def test_rss_entries_keep_legacy_ids_and_skip_failed_feeds() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "down.example":
            return httpx.Response(503)
        return httpx.Response(200, text=RSS)

    http, _ = client(handler)
    feeds = [
        Feed("https://down.example/rss", "Down"),
        Feed("https://blog.example/rss", "Blog"),
    ]
    [item] = list(FeedClient(http, sleep=no_sleep).entries(feeds))
    # Same id scheme as the earlier radar, so its seen ids still deduplicate.
    assert item.id == rss_id("https://blog.example/post")
    assert item.id.startswith("rss:") and len(item.id) == 4 + 16
    assert item.title == "Post" and item.published == date(2026, 5, 18)
    assert item.publisher == "Blog" and item.summary == "Summary"


def test_release_store_upsert_and_refresh(tmp_path: Path) -> None:
    release = Release(
        id="github:org/new",
        source=ReleaseSource.GITHUB,
        kind="repo",
        title="org/new",
        url="https://github.com/org/new",
        publisher="GitHub / org",
        published=date(2026, 5, 20),
        raw={"full_name": "org/new"},
    )
    path = tmp_path / "technology-releases.sqlite"
    with ReleaseStore(path) as store:
        assert store.upsert([release]) == 1
        assert store.upsert([release.model_copy(update={"summary": "now"})]) == 0
    with ReleaseStore(path) as store:
        got = store.get("github:org/new")
        assert got is not None and got.summary == "now" and store.count() == 1
        assert got.raw == {"full_name": "org/new"}


def test_malformed_items_are_skipped_not_fatal() -> None:
    repos = [
        {"full_name": "org/bad", "pushed_at": "not a date"},
        {"full_name": "org/ok", "pushed_at": "2026-05-20T10:00:00Z"},
    ]
    http, _ = client(lambda _: httpx.Response(200, json=repos))
    gh = GitHubClient(http, sleep=no_sleep)
    found = list(gh.recent_repositories(["org"], datetime(2026, 5, 1, tzinfo=UTC)))
    assert [r.id for r in found] == ["github:org/ok"]


def test_redirect_loop_skips_only_that_feed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "loop.example":
            return httpx.Response(302, headers={"Location": str(request.url)})
        return httpx.Response(200, text=RSS)

    http = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    feeds = [
        Feed("https://loop.example/rss", "Loop"),
        Feed("https://blog.example/rss", "Blog"),
    ]
    assert [r.publisher for r in FeedClient(http, sleep=no_sleep).entries(feeds)] == [
        "Blog"
    ]
