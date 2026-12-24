"""Snapshot therapy identifiers for accepted CIViC evidence items.

CIViC's release TSVs name therapies only as text. Its GraphQL API returns each
evidence item's therapies with CIViC ids and NCIt codes, so this takes one
dated snapshot instead of matching names. The API is live, not versioned: the
snapshot is identified by retrieval date and SHA-256 (record both in
datasets/registry.json), and the adapter joins it to a release by evidence id.
"""

import argparse
import datetime
import hashlib
import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from lab_storage import LocalStorage

ENDPOINT = "https://civicdb.org/api/graphql"
QUERY = """query($after: String) {
  evidenceItems(first: 100, after: $after, status: ACCEPTED) {
    pageInfo { hasNextPage endCursor }
    nodes { id therapyInteractionType therapies { id name ncitId } }
  }
}"""
Post = Callable[[dict[str, Any]], dict[str, Any]]


def post_json(payload: dict[str, Any]) -> dict[str, Any]:
    request = Request(
        ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:  # fixed HTTPS endpoint
        return json.loads(response.read())


def fetch_items(post: Post = post_json, max_pages: int = 200) -> list[dict[str, Any]]:
    """All accepted evidence items with their therapies, following the cursor."""
    items: list[dict[str, Any]] = []
    after = None
    for _ in range(max_pages):
        body = post({"query": QUERY, "variables": {"after": after}})
        if "errors" in body:
            raise RuntimeError(f"CIViC API error: {body['errors']}")
        page = body["data"]["evidenceItems"]
        items.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return items
        after = page["pageInfo"]["endCursor"]
    raise RuntimeError(f"Stopped after {max_pages} pages; raise max_pages if expected")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.date.today().isoformat())
    args = parser.parse_args()
    target = LocalStorage().path(f"raw/civic/api-{args.date}/evidence-therapies.json")
    if target.exists():
        raise SystemExit(f"{target} exists; snapshots are never overwritten")
    items = sorted(fetch_items(), key=lambda item: int(item["id"]))
    document = {
        "endpoint": ENDPOINT,
        "retrieved": args.date,
        "query": QUERY,
        "items": items,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False) as out:
        json.dump(document, out, indent=1, sort_keys=True)
        temporary = Path(out.name)
    temporary.replace(target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(f"{len(items)} items -> {target}")
    print(f"bytes={target.stat().st_size} sha256={digest}")


if __name__ == "__main__":
    main()
