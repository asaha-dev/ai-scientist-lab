"""Evidence-preserving biomedical interchange schema."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from lab_biomedical.identifiers import normalize_identifier

# Properties the graph sets on every Assertion node; attributes may not reuse them.
CORE_PROPERTIES = frozenset(
    {
        "id",
        "subject",
        "predicate",
        "object",
        "source",
        "release",
        "record_id",
        "context",
        "sign",
    }
)
SCALARS = (str, int, float, bool)


def clean_attributes(attributes: dict[str, Any]) -> dict[str, Any]:
    """Validate queryable qualifiers: graph-storable values, no empty or None values."""
    result: dict[str, Any] = {}
    for key, value in attributes.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or key in CORE_PROPERTIES:
            raise ValueError(f"Invalid attribute name: {key}")
        if value is None or value == [] or value == "":
            continue
        if isinstance(value, list):
            if not all(
                isinstance(item, type(value[0])) for item in value
            ) or not isinstance(value[0], SCALARS):
                raise TypeError(f"Attribute {key} must be a homogeneous scalar list")
        elif not isinstance(value, SCALARS):
            raise TypeError(f"Attribute {key} must be a scalar or list")
        result[key] = value
    return result


@dataclass(frozen=True)
class Assertion:
    """One source statement. ``context`` keeps the original record for provenance;
    ``attributes`` holds normalised qualifiers (species, publications, mechanism)
    that queries can filter on."""

    subject: str
    predicate: str
    object: str
    source: str
    release: str
    record_id: str
    context: str = ""
    sign: int | None = None
    attributes: dict[str, Any] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "subject", normalize_identifier(self.subject))
        object.__setattr__(self, "object", normalize_identifier(self.object))
        object.__setattr__(self, "attributes", clean_attributes(self.attributes))
        if not all((self.predicate, self.source, self.release, self.record_id)):
            raise ValueError("Missing assertion provenance")
        if self.sign not in (-1, 0, 1, None):
            raise ValueError("Invalid sign")

    @property
    def id(self) -> str:
        return hashlib.sha256(
            json.dumps(asdict(self), sort_keys=True).encode()
        ).hexdigest()

    def row(self) -> dict[str, Any]:
        return {"id": self.id, **asdict(self)}


@dataclass(frozen=True)
class Reject:
    """A source record the adapter could not represent, kept for the quality report."""

    line: int
    reason: str
    record_id: str = ""
