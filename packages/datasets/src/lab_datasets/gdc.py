"""Bounded open-access GDC acquisition."""

import hashlib
import json
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import UUID

API = "https://api.gdc.cancer.gov"
MODALITIES = {
    "rna": {
        "data_type": "Gene Expression Quantification",
        "analysis.workflow_type": "STAR - Counts",
    },
    "mutation": {"data_type": "Masked Somatic Mutation"},
    "copy-number": {"data_type": "Gene Level Copy Number"},
    "clinical": {"data_category": "Clinical"},
}


def query(endpoint, payload=None):
    req = Request(
        API + endpoint,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def validate(row):
    if row["access"] != "open" or str(UUID(row["file_id"])) != row["file_id"]:
        raise ValueError("Invalid access or UUID")
    name = row["file_name"]
    if not name or name in (".", "..") or "/" in name or chr(92) in name:
        raise ValueError("Unsafe filename")
    if (
        not re.fullmatch("[0-9a-fA-F]{32}", row["md5sum"])
        or type(row["file_size"]) is not int
        or row["file_size"] < 0
    ):
        raise ValueError("Invalid checksum or size")


def discover(project, modality, limit):
    if not re.fullmatch("TCGA-[A-Z0-9]+", project) or not 1 <= limit <= 10000:
        raise ValueError("Invalid project or limit")
    filters = {
        "access": "open",
        "cases.project.project_id": project,
        **MODALITIES[modality],
    }
    payload = {
        "filters": {
            "op": "and",
            "content": [
                {"op": "in", "content": {"field": k, "value": [v]}}
                for k, v in filters.items()
            ],
        },
        "fields": "file_id,file_name,file_size,md5sum,access,data_type,cases.case_id,cases.submitter_id,associated_entities.entity_id,associated_entities.entity_type,associated_entities.case_id",
        "sort": "file_id:asc",
    }
    status = query("/status")
    rows = []
    while len(rows) < limit:
        data = query(
            "/files",
            {**payload, "from": len(rows), "size": min(500, limit - len(rows))},
        )["data"]
        rows.extend(data["hits"])
        if not data["hits"] or len(rows) >= data["pagination"]["total"]:
            break
    if query("/status").get("data_release") != status.get("data_release"):
        raise RuntimeError("Release changed")
    for row in rows:
        validate(row)
    if len({r["file_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate files")
    return {
        "project": project,
        "modality": modality,
        "status": status,
        "query": payload,
        "files": rows,
    }


def verified(path, row):
    if not path.is_file() or path.stat().st_size != row["file_size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "md5").hexdigest() == row["md5sum"].lower()


def download(row, root: Path):
    validate(row)
    target = root / row["file_id"] / row["file_name"]
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("Unsafe path")
    if target.exists():
        if verified(target, row):
            return target
        raise ValueError("Existing file is corrupt")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temp = Path(output.name)
            with urlopen(API + "/data/" + row["file_id"], timeout=120) as response:
                size = 0
                while chunk := response.read(1048576):
                    size += len(chunk)
                    if size > row["file_size"]:
                        raise ValueError("Size exceeded")
                    output.write(chunk)
        if not verified(temp, row):
            raise ValueError("Checksum or size mismatch")
        temp.replace(target)
        return target
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
