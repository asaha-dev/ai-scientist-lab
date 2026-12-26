"""Research Landscape: a refreshable map of AI in pharma and biotech.

research-landscape validate       check the curated industry data
research-landscape publications   refresh organisation publications
research-landscape monitor        run the literature and release monitor
"""

import argparse
import os
import sys
from datetime import date, timedelta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="research-landscape")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="validate the curated industry data")
    pubs = commands.add_parser("publications", help="refresh organisation papers")
    pubs.add_argument("--org", action="append", help="organisation id; repeatable")
    pubs.add_argument(
        "--since",
        type=date.fromisoformat,
        default=date.today() - timedelta(days=730),
        help="first run window start (ISO date)",
    )
    commands.add_parser("monitor", help="run the weekly monitor")
    args = parser.parse_args(argv)

    if args.command == "validate":
        from lab_industry import DataError, load_dataset

        try:
            data = load_dataset()
        except DataError as e:
            print(e, file=sys.stderr)
            return 1
        print(f"{len(data.orgs)} organisations, {len(data.deals)} deals: valid")
        return 0
    if args.command == "monitor":
        from research_landscape.monitoring.run import main as monitor

        return monitor()
    return _publications(args.org, args.since)


def _publications(org_ids: list[str] | None, since: date) -> int:
    from lab_datasets.http import default_client
    from lab_industry import load_dataset
    from lab_publications import Source
    from lab_publications import open_store as open_publications
    from lab_publications.sources.europepmc import EuropePMCClient
    from lab_publications.sources.openalex import OpenAlexClient
    from lab_storage import LocalStorage

    from research_landscape.publications import AffiliationSearch, refresh
    from research_landscape.state import LandscapeState, state_path

    orgs = load_dataset().orgs
    unknown = set(org_ids or ()) - orgs.keys()
    if unknown:
        print(f"unknown organisation: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    selected = [orgs[i] for i in org_ids] if org_ids else list(orgs.values())
    storage = LocalStorage()
    with (
        default_client() as http,
        open_publications(storage) as publications,
        LandscapeState(state_path(storage)) as state,
    ):
        clients: dict[Source, AffiliationSearch] = {
            Source.EUROPEPMC: EuropePMCClient(http),
            Source.OPENALEX: OpenAlexClient(
                http, api_key=os.getenv("OPENALEX_API_KEY")
            ),
        }
        for r in refresh(
            selected,
            clients,
            publications,
            state,
            default_start=since,
            today=date.today(),
        ):
            print(
                f"{r.org} {r.source}: {r.fetched} fetched, {r.new} new since {r.start}"
            )
    return 0
