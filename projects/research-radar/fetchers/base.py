from dataclasses import dataclass, field


@dataclass
class Item:
    id: str           # stable unique ID: arxiv ID, "org/repo", URL hash, etc.
    title: str
    url: str
    source: str       # human label: "arXiv", "GitHub / mahmoodlab", "Nature Medicine"
    date: str         # ISO date: "2026-05-18"
    axis: str         # which axis config produced this item
    text: str         # abstract / description / excerpt — used for keyword filtering
    authors: list[str] = field(default_factory=list)
    item_type: str = "paper"  # paper | preprint | blog | repo | essay | policy
