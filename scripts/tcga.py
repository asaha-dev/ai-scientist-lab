import argparse
import json
import math
import shutil

from lab_datasets.gdc import MODALITIES, discover, download, validate
from lab_storage import LocalStorage


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["plan", "fetch"])
    p.add_argument("--manifest", required=True)
    p.add_argument("--project", default="TCGA-LUAD")
    p.add_argument("--modality", choices=MODALITIES, default="rna")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--max-gb", type=float, default=1)
    a = p.parse_args()
    storage = LocalStorage()
    manifest = storage.path("manifests/tcga/" + a.manifest)
    if a.action == "plan":
        data = discover(a.project, a.modality, a.limit)
        manifest.parent.mkdir(parents=True, exist_ok=True)
        with manifest.open("x") as stream:
            json.dump(data, stream, indent=2)
        print(
            len(data["files"]),
            "files;",
            sum(r["file_size"] for r in data["files"]),
            "bytes",
        )
        return
    rows = json.loads(manifest.read_text())["files"]
    for row in rows:
        validate(row)
    root = storage.path("raw/tcga")
    root.mkdir(parents=True, exist_ok=True)
    total = sum(r["file_size"] for r in rows)
    if (
        not math.isfinite(a.max_gb)
        or not 0 < a.max_gb <= 1000
        or total > min(a.max_gb * 10**9, shutil.disk_usage(root).free)
    ):
        p.error("Download exceeds budget or free disk")
    for row in rows:
        print(download(row, root))


if __name__ == "__main__":
    main()
