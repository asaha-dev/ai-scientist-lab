"""Versioned, checksum-verified dataset downloads."""

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from lab_storage import LocalStorage


@dataclass(frozen=True)
class Dataset:
    name: str
    version: str
    url: str
    filename: str
    sha256: str
    license: str

    def __post_init__(self) -> None:
        for value in (self.name, self.version, self.filename):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
                raise ValueError("Invalid dataset path component")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", self.sha256):
            raise ValueError("A pinned SHA-256 is required")
        if urlparse(self.url).scheme != "https" or not self.license.strip():
            raise ValueError("HTTPS source and license are required")


def load_registry(path: Path) -> dict[tuple[str, str], Dataset]:
    records = json.loads(path.read_text(encoding="utf-8"))["datasets"]
    result = {}
    for record in records:
        dataset = Dataset(**record)
        key = (dataset.name, dataset.version)
        if key in result:
            raise ValueError(f"Duplicate dataset: {key}")
        result[key] = dataset
    return result


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(dataset: Dataset, storage: LocalStorage) -> Path:
    target = storage.path(f"raw/{dataset.name}/{dataset.version}/{dataset.filename}")
    expected = dataset.sha256.lower()
    if target.exists():
        if checksum(target) == expected:
            return target
        raise ValueError(f"Existing file checksum mismatch: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            with urlopen(dataset.url, timeout=60) as response:
                if urlparse(response.geturl()).scheme != "https":
                    raise ValueError("Insecure redirect")
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        if checksum(temporary) != expected:
            raise ValueError("Downloaded dataset checksum mismatch")
        temporary.replace(target)
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
