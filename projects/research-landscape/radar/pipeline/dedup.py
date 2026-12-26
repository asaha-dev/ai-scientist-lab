import json
from pathlib import Path

SEEN_PATH = Path(__file__).parent.parent / "store" / "seen.json"


def load_seen() -> set:
    if SEEN_PATH.exists():
        return set(json.loads(SEEN_PATH.read_text()))
    return set()


def save_seen(seen: set) -> None:
    SEEN_PATH.write_text(json.dumps(sorted(seen), indent=2))


def filter_new(items: list, seen: set) -> list:
    return [item for item in items if item.id not in seen]
