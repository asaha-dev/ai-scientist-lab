"""Export a locally staged SIGNOR release to graph-ready JSON Lines."""

import argparse
import json

from lab_biomedical.signor import parse_signor
from lab_storage import LocalStorage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("release")
    parser.add_argument("filename")
    args = parser.parse_args()
    storage = LocalStorage()
    source = storage.path(f"raw/signor/{args.release}/{args.filename}")
    target = storage.path(f"processed/signor/{args.release}/assertions.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            for assertion in parse_signor(source, args.release):
                stream.write(json.dumps(assertion.row()) + "\n")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
