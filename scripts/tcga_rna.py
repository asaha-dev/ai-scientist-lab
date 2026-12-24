"""Export verified STAR counts to a gene-by-file matrix and case mapping."""

import argparse
import csv
import json
import tempfile
from pathlib import Path

from lab_datasets.gdc import validate, verified
from lab_datasets.tcga import case_split, read_counts
from lab_storage import LocalStorage


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    storage = LocalStorage()
    data = json.loads(storage.path("manifests/tcga/" + a.manifest).read_text())
    if data["modality"] != "rna":
        p.error("RNA manifest required")
    output = storage.path("processed/tcga/" + a.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        p.error("Output already exists")
    rows, columns = [], []
    for row in data["files"]:
        validate(row)
        path = storage.path("raw/tcga/" + row["file_id"] + "/" + row["file_name"])
        if not verified(path, row):
            raise ValueError("Unverified input")
        cases = {c["case_id"] for c in row["cases"]}
        if len(cases) != 1:
            raise ValueError("Ambiguous case")
        case = cases.pop()
        with path.open() as stream:
            counts = read_counts(stream)
        if columns and counts.keys() != columns[0].keys():
            raise ValueError("Gene sets differ")
        columns.append(counts)
        rows.append(
            {
                "file_id": row["file_id"],
                "case_id": case,
                "split": case_split(case),
                "associated_entities": row.get("associated_entities", []),
            }
        )
    if not rows or len({r["file_id"] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate files")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        with (stage / "counts.tsv").open("w") as stream:
            writer = csv.writer(stream, delimiter=chr(9))
            writer.writerow(["gene_id", *[r["file_id"] for r in rows]])
            for gene in sorted(columns[0]):
                writer.writerow([gene, *[c[gene] for c in columns]])
        (stage / "samples.json").write_text(json.dumps(rows, indent=2))
        (stage / "manifest.json").write_text(json.dumps(data, indent=2))
        (stage / "qc.json").write_text(
            json.dumps(
                {
                    "genes": len(columns[0]),
                    "files": len(rows),
                    "cases": len({r["case_id"] for r in rows}),
                },
                indent=2,
            )
        )
        stage.rename(output)


if __name__ == "__main__":
    main()
