"""GitHub REST client: an organisation's recently pushed repositories.

The token is optional (it raises the rate limit) and passed in, never read here.
An organisation that fails is logged and skipped until a later run.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import datetime
from typing import Any

import httpx
from lab_datasets.http import SourceError, TransientSourceError, get_json

from lab_releases import Release, ReleaseSource

log = logging.getLogger(__name__)

API = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


class GitHubClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        token: str | None = None,
        base_url: str = API,
        max_attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http
        self._base_url = base_url
        self._headers = HEADERS | (
            {"Authorization": f"Bearer {token}"} if token else {}
        )
        self._max_attempts = max_attempts
        self._sleep = sleep

    def recent_repositories(
        self, orgs: Sequence[str], since: datetime
    ) -> Iterator[Release]:
        """Repositories pushed at or after ``since`` (timezone-aware)."""
        for org in orgs:
            try:
                repos = get_json(
                    self._http,
                    f"{self._base_url}/orgs/{org}/repos",
                    {"sort": "pushed", "per_page": 30},
                    name="GitHub",
                    max_attempts=self._max_attempts,
                    sleep=self._sleep,
                    headers=self._headers,
                )
            except TransientSourceError as e:
                log.warning("skipping GitHub org %s until the next run: %s", org, e)
                continue
            except SourceError as e:
                log.warning("skipping GitHub org %s: %s", org, e)
                continue
            if not isinstance(repos, list):
                log.warning("skipping GitHub org %s: unexpected payload", org)
                continue
            for repo in repos:
                try:
                    release = _parse_repo(repo, org, since)
                except (ValueError, TypeError, AttributeError) as e:
                    log.warning("skipping malformed GitHub repo in %s: %s", org, e)
                    continue
                if release is not None:
                    yield release


def _parse_repo(repo: Any, org: str, since: datetime) -> Release | None:
    pushed = repo.get("pushed_at") or ""
    name = repo.get("full_name") or ""
    if not (pushed and name):
        return None
    pushed_at = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
    if pushed_at < since:
        return None
    return Release(
        id=f"github:{name}",
        source=ReleaseSource.GITHUB,
        kind="repo",
        title=name,
        url=repo.get("html_url", ""),
        publisher=f"GitHub / {org}",
        published=pushed_at.date(),
        summary=repo.get("description") or "",
        raw=repo,
    )
