from datetime import datetime, timedelta

import requests

from .base import Item

API = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,authors,year,publicationDate,externalIds,abstract,venue"


def _papers_by_author(author_id: str, days_back: int = 14) -> list[dict]:
    resp = requests.get(
        f"{API}/author/{author_id}/papers",
        params={"fields": FIELDS, "limit": 20},
        timeout=20,
    )
    if resp.status_code != 200:
        return []

    cutoff = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    papers = []
    for p in resp.json().get("data", []):
        pub_date = p.get("publicationDate") or ""
        if pub_date >= cutoff:
            papers.append(p)
    return papers


def fetch(axis: str, config: dict) -> list[Item]:
    author_ids = config.get("author_ids", [])
    items = []
    seen_ids = set()

    for author_id in author_ids:
        for paper in _papers_by_author(author_id):
            pid = paper.get("paperId", "")
            if pid in seen_ids:
                continue
            seen_ids.add(pid)

            doi = (paper.get("externalIds") or {}).get("DOI", "")
            arxiv_id = (paper.get("externalIds") or {}).get("ArXiv", "")
            url = (
                f"https://doi.org/{doi}"
                if doi
                else f"https://arxiv.org/abs/{arxiv_id}"
                if arxiv_id
                else f"https://www.semanticscholar.org/paper/{pid}"
            )
            authors = [a.get("name", "") for a in paper.get("authors", [])]

            items.append(
                Item(
                    id=f"s2:{pid}",
                    title=paper.get("title", "").strip(),
                    url=url,
                    source=paper.get("venue", "Semantic Scholar"),
                    date=paper.get("publicationDate", "")[:10],
                    axis=axis,
                    text=paper.get("abstract", "") or "",
                    authors=authors,
                    item_type="paper",
                )
            )
    return items
