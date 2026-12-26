#!/usr/bin/env python3
"""
Weekly research radar — fetches new items across all axes,
deduplicates against seen.json, filters by keywords,
and appends results to store/candidates.json.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime
from importlib.resources import files

import yaml
from lab_storage import LocalStorage

from biotech_landscape.radar.fetchers import arxiv, github, pubmed, rss, semantic_scholar
from biotech_landscape.radar.fetchers.base import Item
from biotech_landscape.radar.pipeline import dedup
from biotech_landscape.radar.pipeline import filter as pfilter

CONFIG_PATH = files("biotech_landscape.radar").joinpath("config.yaml")
CANDIDATES_PATH = LocalStorage().path("state/research-landscape/candidates.json")


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text())["axes"]


def fetch_axis(axis: str, axis_cfg: dict) -> list[Item]:
    items = []

    if "arxiv" in axis_cfg:
        items += arxiv.fetch(axis, axis_cfg["arxiv"])

    if "github" in axis_cfg:
        items += github.fetch(axis, axis_cfg["github"])

    if "rss" in axis_cfg:
        items += rss.fetch(axis, axis_cfg["rss"])

    if "journal_rss" in axis_cfg:
        items += rss.fetch(axis, axis_cfg["journal_rss"])

    if "pubmed" in axis_cfg:
        items += pubmed.fetch(axis, axis_cfg["pubmed"])

    if "semantic_scholar" in axis_cfg:
        items += semantic_scholar.fetch(axis, axis_cfg["semantic_scholar"])

    return items


def to_candidate(item: Item) -> dict:
    d = asdict(item)
    d["reviewed"] = False
    d["run_date"] = datetime.now().strftime("%Y-%m-%d")
    return d


def main():
    print(f"[{datetime.now():%Y-%m-%d %H:%M}] starting research radar run")
    axes = load_config()

    # Fetch all axes in parallel
    raw: list[Item] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(fetch_axis, ax, cfg): ax for ax, cfg in axes.items()}
        for future in as_completed(futures):
            ax = futures[future]
            try:
                result = future.result()
                print(f"  {ax}: {len(result)} raw items")
                raw.extend(result)
            except Exception as e:
                print(f"  {ax}: fetch error — {e}", file=sys.stderr)

    print(f"  total raw: {len(raw)}")

    # Dedup
    seen = dedup.load_seen()
    new_items = dedup.filter_new(raw, seen)
    print(f"  after dedup: {len(new_items)} new items")

    # Keyword filter
    filtered = pfilter.apply(new_items, axes)
    print(f"  after filter: {len(filtered)} items")

    if not filtered:
        print("  nothing new — done")
        return

    # Load existing candidates and append
    existing = (
        json.loads(CANDIDATES_PATH.read_text()) if CANDIDATES_PATH.exists() else []
    )
    candidates = [to_candidate(item) for item in filtered]
    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CANDIDATES_PATH.write_text(json.dumps(existing + candidates, indent=2))

    # Mark all fetched items (not just filtered) as seen so we don't re-fetch noise
    for item in raw:
        seen.add(item.id)
    dedup.save_seen(seen)

    print(f"  wrote {len(candidates)} candidates to store/candidates.json")
    print("[done]")


if __name__ == "__main__":
    main()
