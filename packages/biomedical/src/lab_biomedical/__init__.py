"""Evidence-preserving biomedical interchange schema."""
import hashlib
import json
from dataclasses import asdict, dataclass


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

    @property
    def id(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()

    def row(self) -> dict:
        return {"id": self.id, **asdict(self)}
