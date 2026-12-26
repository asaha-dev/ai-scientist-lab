"""Weekly monitoring run: fetch every axis, store the records, queue new candidates.

    uv run python -m research_landscape.monitoring.run

Optional environment: GITHUB_TOKEN, PUBMED_EMAIL, NCBI_API_KEY, S2_API_KEY.
"""

import logging
import os
import sys
from datetime import date

from lab_datasets.http import default_client
from lab_publications import open_store as open_publications
from lab_publications.sources.arxiv import ArxivClient
from lab_publications.sources.pubmed import PubMedClient
from lab_publications.sources.semantic_scholar import SemanticScholarClient
from lab_releases import open_store as open_releases
from lab_releases.sources.github import GitHubClient
from lab_releases.sources.rss import FeedClient
from lab_storage import LocalStorage

from research_landscape.monitoring import Clients, load_profiles, run
from research_landscape.state import LandscapeState, state_path


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="  %(levelname)s %(message)s")
    storage = LocalStorage()
    axes = load_profiles()
    with default_client(timeout_s=30.0) as http:
        clients = Clients(
            arxiv=ArxivClient(http),
            pubmed=PubMedClient(
                http,
                email=os.getenv("PUBMED_EMAIL"),
                api_key=os.getenv("NCBI_API_KEY"),
            ),
            semantic_scholar=SemanticScholarClient(
                http, api_key=os.getenv("S2_API_KEY")
            ),
            github=GitHubClient(http, token=os.getenv("GITHUB_TOKEN")),
            feeds=FeedClient(http),
        )
        with (
            open_publications(storage) as publications,
            open_releases(storage) as releases,
            LandscapeState(state_path(storage)) as state,
        ):
            report = run(axes, clients, publications, releases, state, date.today())
    for axis, count in report.fetched.items():
        print(f"  {axis}: {count} items")
    for axis, error in report.errors.items():
        print(f"  {axis}: fetch error: {error}", file=sys.stderr)
    print(f"  new: {report.new}, queued for review: {report.candidates}")
    if report.conflicts:
        print(f"  identifier conflicts left unmerged: {report.conflicts}")
    # A feeds-only axis reports 0 items when every feed fails, so count items.
    return 1 if report.errors and not any(report.fetched.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
