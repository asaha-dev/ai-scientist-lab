"""Descriptive entity attributes, kept apart from assertions.

Synonyms and cross-references are stored as properties for search and display;
they are never used to merge entities.
"""

from dataclasses import dataclass

from lab_biomedical.identifiers import normalize_identifier


@dataclass(frozen=True)
class EntityRecord:
    id: str
    kind: str
    label: str
    source: str
    release: str
    name: str = ""
    synonyms: tuple[str, ...] = ()
    xrefs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", normalize_identifier(self.id))
        if not all((self.kind, self.label, self.source, self.release)):
            raise ValueError(f"Incomplete entity record: {self.id}")

    def row(self) -> dict[str, object]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "name": self.name,
            "synonyms": list(self.synonyms),
            "xrefs": list(self.xrefs),
            "source": self.source,
            "release": self.release,
        }
