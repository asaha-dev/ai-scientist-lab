"""Evidence-preserving biomedical interchange schema."""
import hashlib
import json
from dataclasses import asdict, dataclass

from lab_biomedical.identifiers import normalize_identifier


@dataclass(frozen=True)
class Assertion:
    subject: str
    predicate: str
    object: str
    source: str
    release: str
    record_id: str
    context: str = ""
    sign: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "subject", normalize_identifier(self.subject))
        object.__setattr__(self, "object", normalize_identifier(self.object))
        if not all((self.predicate, self.source, self.release, self.record_id)):
            raise ValueError("Missing assertion provenance")
        if self.sign not in (-1, 0, 1, None):
            raise ValueError("Invalid sign")

    @property
    def id(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()

    def row(self) -> dict:
        return {"id": self.id, **asdict(self)}
