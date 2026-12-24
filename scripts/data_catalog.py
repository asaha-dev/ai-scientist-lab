"""Inspect planned datasets and project dependencies without downloading data."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project")
    parser.add_argument("--priority", choices=["P0", "P1", "P2"])
    args = parser.parse_args()
    catalog = json.loads((ROOT / "datasets/catalog.json").read_text())["datasets"]
    dependencies = json.loads((ROOT / "datasets/project-dependencies.json").read_text())
    if args.project and args.project not in dependencies:
        parser.error("Unknown project")
    selected = (
        set(dependencies[args.project]) if args.project else {d["id"] for d in catalog}
    )
    for row in catalog:
        if row["id"] in selected and (
            not args.priority or row["priority"] == args.priority
        ):
            print(
                f"{row['id']:22} {row['priority']} {row['readiness']} {row['access']}"
            )


if __name__ == "__main__":
    main()
