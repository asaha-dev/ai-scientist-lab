"""Fetch registered dataset files into shared storage and verify their checksums.

Each file in datasets/registry.json carries a download URL. Files with a pinned
sha256 are verified (and reused when already present). A file without one is
only fetched with --pin, which records the observed size and sha256 back into
the registry: use it once, after the source's release and terms are verified.
"""

import argparse
import json
from pathlib import Path

from lab_datasets import fetch_file
from lab_storage import LocalStorage

REGISTRY = Path(__file__).resolve().parents[1] / "datasets/registry.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="+", help="registry dataset ids")
    parser.add_argument("--pin", action="store_true", help="record unpinned checksums")
    args = parser.parse_args()
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    entries = {entry["id"]: entry for entry in registry["datasets"]}
    unknown = set(args.ids) - entries.keys()
    if unknown:
        parser.error(f"Not in registry: {', '.join(sorted(unknown))}")
    storage = LocalStorage()
    changed = False
    for dataset_id in args.ids:
        for record in entries[dataset_id]["files"]:
            pinned = record.get("sha256")
            if not pinned and not args.pin:
                raise SystemExit(f"{record['path']} is unpinned; rerun with --pin")
            if "url" not in record:
                raise SystemExit(f"{record['path']} has no download URL")
            fetched = fetch_file(record["url"], storage.path(record["path"]), pinned)
            action = "downloaded" if fetched.downloaded else "verified existing"
            print(f"{dataset_id}: {action} {record['path']} {fetched.bytes} bytes")
            if not pinned:
                record["bytes"] = fetched.bytes
                record["sha256"] = fetched.sha256
                changed = True
    if changed:
        REGISTRY.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
        print("Pinned new checksums in datasets/registry.json")


if __name__ == "__main__":
    main()
