import os
import time
from datetime import datetime, timedelta

import requests

from .base import Item

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
# NCBI asks for a contact address; set PUBMED_EMAIL rather than hard-coding one.
EMAIL = os.getenv("PUBMED_EMAIL")


def _contact() -> dict[str, str]:
    return {"email": EMAIL} if EMAIL else {}


def _search(query: str, days_back: int = 14) -> list[str]:
    since = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
    resp = requests.get(
        f"{BASE}/esearch.fcgi",
        params={
            "db": "pubmed",
            "term": query,
            "mindate": since,
            "datetype": "pdat",
            "retmax": 50,
            "retmode": "json",
            **_contact(),
        },
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()["esearchresult"]["idlist"]


def _fetch_details(pmids: list[str]) -> list[dict]:
    if not pmids:
        return []
    resp = requests.get(
        f"{BASE}/esummary.fcgi",
        params={
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "json",
            **_contact(),
        },
        timeout=20,
    )
    resp.raise_for_status()
    result = resp.json().get("result", {})
    return [result[pmid] for pmid in pmids if pmid in result]


def fetch(axis: str, config: dict) -> list[Item]:
    mesh_terms = config.get("mesh_terms", [])
    keywords = config.get("keywords", [])

    mesh_q = " AND ".join(f'"{t}"[MeSH]' for t in mesh_terms)
    kw_q = " OR ".join(f'"{k}"[Title/Abstract]' for k in keywords)

    query = f"({mesh_q}) AND ({kw_q})" if mesh_q and kw_q else mesh_q or kw_q

    pmids = _search(query)
    time.sleep(0.4)  # NCBI rate limit: max 3 requests/sec without API key
    details = _fetch_details(pmids)

    items = []
    for rec in details:
        pmid = rec.get("uid", "")
        title = rec.get("title", "").strip()
        pub_date = rec.get("pubdate", "")[:10] if rec.get("pubdate") else ""
        authors = [a.get("name", "") for a in rec.get("authors", [])]
        items.append(
            Item(
                id=f"pubmed:{pmid}",
                title=title,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                source="PubMed",
                date=pub_date,
                axis=axis,
                text=rec.get("fulljournalname", "") + " " + title,
                authors=authors,
                item_type="paper",
            )
        )
    return items
