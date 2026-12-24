"""Versioned, checksum-verified dataset downloads."""

import hashlib
import json
import re
import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from urllib.parse import urlparse
from urllib.request import urlopen

from lab_storage import LocalStorage

# Returns a readable response for a URL; injectable so tests never touch the network.
Opener = Callable[[str], AbstractContextManager[BinaryIO]]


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


@dataclass(frozen=True)
class Fetched:
    path: Path
    bytes: int
    sha256: str
    downloaded: bool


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


def https_open(url: str) -> AbstractContextManager[BinaryIO]:
    if urlparse(url).scheme != "https":
        raise ValueError(f"HTTPS source required: {url}")
    return urlopen(url, timeout=60)


def fetch_file(
    url: str, target: Path, sha256: str | None = None, opener: Opener = https_open
) -> Fetched:
    """Download ``url`` to ``target`` atomically, reusing an existing copy.

    With ``sha256`` the content must match it. Without it (first acquisition of a
    source that publishes no checksum) the observed digest is returned so the
    caller can pin it; an existing file is then reused rather than re-fetched.
    """
    expected = sha256.lower() if sha256 else None
    if target.exists():
        digest = checksum(target)
        if expected and digest != expected:
            raise ValueError(f"Existing file checksum mismatch: {target}")
        return Fetched(target, target.stat().st_size, digest, downloaded=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            with opener(url) as response:
                final = getattr(response, "geturl", lambda: url)()
                if urlparse(final).scheme != "https":
                    raise ValueError("Insecure redirect")
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        digest = checksum(temporary)
        if expected and digest != expected:
            raise ValueError(f"Downloaded file checksum mismatch: {url}")
        temporary.replace(target)
        return Fetched(target, target.stat().st_size, digest, downloaded=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def download(
    dataset: Dataset, storage: LocalStorage, opener: Opener = https_open
) -> Path:
    target = storage.path(f"raw/{dataset.name}/{dataset.version}/{dataset.filename}")
    return fetch_file(dataset.url, target, dataset.sha256, opener).path
