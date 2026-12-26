"""Publications data product.

Adapters in ``lab_publications.sources`` turn PubMed, Europe PMC, OpenAlex,
arXiv and Semantic Scholar responses into SourceRecords. ``PublicationStore``
resolves them to deduplicated Publications through exact identifiers and keeps
each source's raw payload for provenance. ``open_store`` opens the shared store
under the data root; ``VectorIndex`` holds derived embeddings separately.
"""

from pathlib import Path

from lab_storage import LocalStorage

from lab_publications.identifiers import Scheme, canonical_identifiers, parse_identifier
from lab_publications.schema import Publication, Source, SourceRecord, merge
from lab_publications.store import PRODUCT, PublicationStore, Upserted

__all__ = [
    "PRODUCT",
    "Publication",
    "PublicationStore",
    "Scheme",
    "Source",
    "SourceRecord",
    "Upserted",
    "canonical_identifiers",
    "embeddings_path",
    "merge",
    "open_store",
    "parse_identifier",
]


def open_store(storage: LocalStorage | None = None) -> PublicationStore:
    """The shared publication store: databases/publications.sqlite."""
    return PublicationStore((storage or LocalStorage()).database(PRODUCT))


def embeddings_path(storage: LocalStorage | None = None) -> Path:
    """indexes/publications/embeddings.sqlite, a derived index."""
    return (storage or LocalStorage()).index(PRODUCT) / "embeddings.sqlite"
