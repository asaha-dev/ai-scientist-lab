"""Literature and release monitoring across research axes.

Each axis in ``profiles.yaml`` names the sources to watch: arXiv categories and
keywords, PubMed MeSH queries, Semantic Scholar authors, GitHub organisations
and RSS feeds. A run fetches every axis through the shared adapters, stores what
it finds in the publications and technology-releases products, and adds the
items it has not seen before, after the axis's keyword filter, as candidates for
review. Only the candidates, their review status and the seen ids are
application state; the records themselves are reusable by other projects.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from importlib.resources import files

import yaml
from lab_datasets.http import SourceError
from lab_publications import PublicationStore, SourceRecord
from lab_publications.identifiers import format_identifier
from lab_publications.sources.arxiv import ArxivClient
from lab_publications.sources.pubmed import PubMedClient, build_query
from lab_publications.sources.semantic_scholar import SemanticScholarClient
from lab_releases import Release, ReleaseStore
from lab_releases.sources.github import GitHubClient
from lab_releases.sources.rss import Feed, FeedClient
from pydantic import BaseModel, ConfigDict, model_validator

from research_landscape.state import Candidate, LandscapeState

log = logging.getLogger(__name__)

DAYS_BACK = 14


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ArxivWatch(_Config):
    categories: list[str] = []
    keywords: list[str] = []

    @model_validator(mode="after")
    def _has_query(self) -> "ArxivWatch":
        if not (self.categories or self.keywords):
            raise ValueError("an arXiv watch needs categories or keywords")
        return self


class PubMedWatch(_Config):
    mesh_terms: list[str] = []
    keywords: list[str] = []

    @model_validator(mode="after")
    def _has_query(self) -> "PubMedWatch":
        if not (self.mesh_terms or self.keywords):
            raise ValueError("a PubMed watch needs MeSH terms or keywords")
        return self


class AuthorWatch(_Config):
    # YAML reads bare numeric ids as integers; they are identifiers, not numbers.
    model_config = ConfigDict(extra="forbid", frozen=True, coerce_numbers_to_str=True)

    author_ids: list[str]


class OrgWatch(_Config):
    orgs: list[str]


class FeedWatch(_Config):
    url: str
    source: str
    type: str = "blog"


class Axis(_Config):
    arxiv: ArxivWatch | None = None
    pubmed: PubMedWatch | None = None
    semantic_scholar: AuthorWatch | None = None
    github: OrgWatch | None = None
    rss: list[FeedWatch] = []
    journal_rss: list[FeedWatch] = []
    keywords: list[str] = []  # empty: every item passes


def load_profiles(text: str | None = None) -> dict[str, Axis]:
    """Axes from ``profiles.yaml`` (or the given YAML text), validated."""
    if text is None:
        text = (
            files("research_landscape.monitoring").joinpath("profiles.yaml").read_text()
        )
    axes = yaml.safe_load(text)["axes"]
    return {name: Axis.model_validate(cfg) for name, cfg in axes.items()}


@dataclass
class Clients:
    arxiv: ArxivClient
    pubmed: PubMedClient
    semantic_scholar: SemanticScholarClient
    github: GitHubClient
    feeds: FeedClient


@dataclass(frozen=True)
class Item:
    """One fetched item, by product id, with the text the keyword filter reads.

    ``aliases`` are the item's other identifiers (``pmid:…``, ``arxiv:…``), so an
    item seen under one of them, or before it gained a DOI, is still recognised.
    """

    item_id: str
    product: str
    axis: str
    text: str
    aliases: frozenset[str] = frozenset()

    @property
    def keys(self) -> frozenset[str]:
        return self.aliases | {self.item_id}


@dataclass
class RunReport:
    fetched: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    new: int = 0
    candidates: int = 0
    conflicts: int = 0


def passes(text: str, keywords: Sequence[str]) -> bool:
    """Case-insensitive substring match; no keywords means everything passes."""
    if not keywords:
        return True
    haystack = text.lower()
    return any(k.lower() in haystack for k in keywords)


def fetch_axis(
    axis: Axis, clients: Clients, today: date
) -> tuple[list[SourceRecord], list[Release]]:
    since = today - timedelta(days=DAYS_BACK)
    records: list[SourceRecord] = []
    releases: list[Release] = []
    if axis.arxiv:
        records += clients.arxiv.search(axis.arxiv.categories, axis.arxiv.keywords)
    if axis.pubmed:
        query = build_query(axis.pubmed.mesh_terms, axis.pubmed.keywords)
        records += clients.pubmed.search(query, since, today)
    if axis.semantic_scholar:
        records += clients.semantic_scholar.papers_by_authors(
            axis.semantic_scholar.author_ids, since
        )
    if axis.github:
        start = datetime.combine(since, datetime.min.time(), tzinfo=UTC)
        releases += clients.github.recent_repositories(axis.github.orgs, start)
    feeds = [Feed(f.url, f.source, f.type) for f in axis.rss + axis.journal_rss]
    if feeds:
        releases += clients.feeds.entries(feeds)
    return records, releases


def run(
    axes: dict[str, Axis],
    clients: Clients,
    publications: PublicationStore,
    releases: ReleaseStore,
    state: LandscapeState,
    today: date,
) -> RunReport:
    report = RunReport()
    fetched: list[Item] = []
    for name, axis in axes.items():
        try:
            records, rels = fetch_axis(axis, clients, today)
        except SourceError as e:
            report.errors[name] = str(e)
            log.warning("%s: fetch error: %s", name, e)
            continue
        stored = publications.upsert(records)
        report.conflicts += sum(len(s.conflicts) for s in stored)
        releases.upsert(rels)
        report.fetched[name] = len(records) + len(rels)
        fetched += [
            Item(
                s.publication_id,
                "publications",
                name,
                _text(r),
                frozenset(format_identifier(k, v) for k, v in r.identifiers.items()),
            )
            for s, r in zip(stored, records, strict=True)
        ]
        fetched += [
            Item(r.id, "technology-releases", name, f"{r.title} {r.summary}")
            for r in rels
        ]
    seen = state.seen()
    grouped: dict[str, list[Item]] = {}
    for item in fetched:
        grouped.setdefault(item.item_id, []).append(item)
    # Seen if any copy, from any source, carries an identifier seen before.
    by_id = {
        item_id: found
        for item_id, found in grouped.items()
        if not frozenset().union(*(i.keys for i in found)) & seen
    }
    report.new = len(by_id)
    # An item found by several axes is a candidate for the first axis (in
    # profile order) whose keyword filter it passes.
    keep = [
        next(i for i in found if passes(i.text, axes[i.axis].keywords))
        for found in by_id.values()
        if any(passes(i.text, axes[i.axis].keywords) for i in found)
    ]
    report.candidates = state.add_candidates(
        [Candidate(i.item_id, i.product, i.axis, today.isoformat()) for i in keep]
    )
    # Mark everything fetched as seen, not just what passed, so noise is not
    # proposed again; failed axes are retried next run.
    state.mark_seen(key for i in fetched for key in i.keys)
    return report


def _text(record: SourceRecord) -> str:
    return f"{record.title} {record.abstract} {record.venue}"
