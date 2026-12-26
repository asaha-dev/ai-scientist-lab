import json
from lab_storage import LocalStorage

SEEN_PATH = LocalStorage().path("state/research-landscape/seen.json")


def load_seen() -> set:
    if SEEN_PATH.exists():
        return set(json.loads(SEEN_PATH.read_text()))
    return set()


def save_seen(seen: set) -> None:
    SEEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEEN_PATH.write_text(json.dumps(sorted(seen), indent=2))


def filter_new(items: list, seen: set) -> list:
    return [item for item in items if item.id not in seen]
