"""RNA parsing and stable case-level split assignment."""

import csv
import hashlib


def read_counts(stream):
    # GDC STAR gene-count files are tab-separated.
    reader = csv.DictReader(
        (line for line in stream if not line.startswith("#")), delimiter="\t"
    )
    if not {"gene_id", "unstranded"} <= set(reader.fieldnames or []):
        raise ValueError("Unexpected STAR schema")
    counts = {}
    for row in reader:
        gene = row["gene_id"]
        if not gene.startswith("ENSG"):
            continue
        count = int(row["unstranded"])
        if gene in counts or count < 0:
            raise ValueError("Duplicate gene or negative count")
        counts[gene] = count
    if not counts:
        raise ValueError("No genes")
    return counts


def case_split(case_id, seed="tcga-v1"):
    value = (
        int(hashlib.sha256(f"{seed}:{case_id}".encode()).hexdigest()[:16], 16) / 2**64
    )
    return "train" if value < 0.8 else "validation" if value < 0.9 else "test"
