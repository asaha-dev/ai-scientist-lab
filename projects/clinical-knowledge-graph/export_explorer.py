"""Export canonical assertions to a bounded static graph; no patient data."""
import argparse
import json

from lab_storage import LocalStorage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("key")
    parser.add_argument("output")
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    if not 1 <= args.limit <= 5000:
        parser.error("limit must be between 1 and 5000")
    storage = LocalStorage()
    nodes = {}
    edges = []
    with storage.path(args.key).open(encoding="utf-8") as stream:
        for line in stream:
            if len(edges) >= args.limit:
                break
            row = json.loads(line)
            for key in ("subject", "object"):
                identifier = row[key]
                nodes[identifier] = {"data": {"id": identifier, "label": identifier}}
            edges.append({"data": {"id": "assertion:" + row["id"], "source": row["subject"], "target": row["object"], "predicate": row["predicate"], "provenance": row["source"], "release": row["release"], "record_id": row["record_id"], "sign": row.get("sign"), "context": row.get("context")}})
    target = storage.path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"notice": "Bounded export; inspect source provenance. Not clinical guidance.", "elements": list(nodes.values()) + edges}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
