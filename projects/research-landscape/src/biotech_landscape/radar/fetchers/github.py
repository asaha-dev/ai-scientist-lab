import os
from datetime import UTC, datetime, timedelta

import requests

from .base import Item

API = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


def _auth_headers() -> dict:
    token = os.getenv("GITHUB_TOKEN")
    if token:
        return {**HEADERS, "Authorization": f"Bearer {token}"}
    return HEADERS


def fetch(axis: str, config: dict, days_back: int = 14) -> list[Item]:
    orgs = config.get("orgs", [])
    since = (datetime.now(UTC) - timedelta(days=days_back)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    items = []
    headers = _auth_headers()

    for org in orgs:
        resp = requests.get(
            f"{API}/orgs/{org}/repos",
            headers=headers,
            params={"sort": "pushed", "per_page": 30},
            timeout=20,
        )
        if resp.status_code != 200:
            continue

        for repo in resp.json():
            pushed = repo.get("pushed_at", "")
            if pushed < since:
                continue

            repo_id = repo.get("full_name", "")
            items.append(
                Item(
                    id=f"github:{repo_id}",
                    title=repo.get("full_name", ""),
                    url=repo.get("html_url", ""),
                    source=f"GitHub / {org}",
                    date=pushed[:10] if pushed else "",
                    axis=axis,
                    text=repo.get("description", "") or "",
                    item_type="repo",
                )
            )
    return items
