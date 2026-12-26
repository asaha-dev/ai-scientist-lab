"""Publication data contracts.

A SourceRecord is what one source said about one work, kept with its raw payload
for provenance. A Publication is the normalised record that one or more source
records resolve to. Consumers read Publications; the source records explain
where every field came from.
"""

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lab_publications.identifiers import Scheme, canonical_identifiers


class Source(StrEnum):
    EUROPEPMC = "europepmc"
    OPENALEX = "openalex"
    PUBMED = "pubmed"
    ARXIV = "arxiv"
    SEMANTIC_SCHOLAR = "semantic-scholar"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def utc_now() -> datetime:
    return datetime.now(UTC)


class SourceRecord(Record):
    """One source's description of one work."""

    source: Source
    source_id: str = Field(min_length=1)
    identifiers: dict[Scheme, str]
    title: str = Field(min_length=1)
    abstract: str = ""
    published: date | None = None
    venue: str = ""
    cited_by: int | None = Field(default=None, ge=0)
    url: str = ""
    is_preprint: bool = False
    ml_venue: bool = False
    authors: list[str] = []
    affiliations: list[str] = []  # raw author affiliation strings, for auditing
    retrieved_at: datetime = Field(default_factory=utc_now)
    raw: dict[str, Any] = {}  # the source payload, unchanged

    @model_validator(mode="before")
    @classmethod
    def _normalise_identifiers(cls, data: Any) -> Any:
        if isinstance(data, dict) and "identifiers" in data:
            data = {**data, "identifiers": canonical_identifiers(data["identifiers"])}
        return data

    @model_validator(mode="after")
    def _needs_identifier(self) -> "SourceRecord":
        if not self.identifiers:
            raise ValueError(f"{self.source} record {self.source_id} has no identifier")
        return self


class Publication(Record):
    """The normalised record for one work, shared by every consumer."""

    id: str  # "<scheme>:<value>" of the identifier it was first stored under
    identifiers: dict[Scheme, str]
    title: str
    abstract: str = ""
    published: date | None = None
    venue: str = ""
    cited_by: int = Field(default=0, ge=0)
    url: str = ""
    is_preprint: bool = False
    ml_venue: bool = False
    authors: list[str] = []
    affiliations: list[str] = []


def merge(existing: Publication, record: SourceRecord) -> Publication:
    """Fold one more source record into a publication, keeping the fullest fields.

    Pure, so the policy is testable without a database. Identifiers are handled
    by the store, which decides which ones a publication may own.
    """
    openalex_venue = record.venue if record.source is Source.OPENALEX else ""
    dates = [d for d in (existing.published, record.published) if d is not None]
    return existing.model_copy(
        update={
            "title": existing.title or record.title,
            "abstract": max(existing.abstract, record.abstract, key=len),
            "published": min(dates) if dates else None,
            # OpenAlex knows conference venues (NeurIPS, ICML...); prefer it.
            "venue": openalex_venue or existing.venue or record.venue,
            "cited_by": max(existing.cited_by, record.cited_by or 0),
            "url": existing.url or record.url,
            # Once any source has the published version, it is no longer a preprint.
            "is_preprint": existing.is_preprint and record.is_preprint,
            "ml_venue": existing.ml_venue or record.ml_venue,
            "authors": existing.authors or record.authors,
            "affiliations": list(
                dict.fromkeys(existing.affiliations + record.affiliations)
            ),
        }
    )


def from_record(publication_id: str, record: SourceRecord) -> Publication:
    return Publication(
        id=publication_id,
        identifiers=dict(record.identifiers),
        title=record.title,
        abstract=record.abstract,
        published=record.published,
        venue=record.venue,
        cited_by=record.cited_by or 0,
        url=record.url,
        is_preprint=record.is_preprint,
        ml_venue=record.ml_venue,
        authors=list(record.authors),
        affiliations=list(dict.fromkeys(record.affiliations)),
    )
