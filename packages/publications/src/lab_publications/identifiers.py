"""Canonical publication identifiers.

Records from different sources are linked only through exact, normalised
identifiers: DOI, PMID, PMCID, arXiv id and the sources' own ids. Titles and
author lists are never used to merge records, so a preprint and its journal
version stay separate unless a source links them with a shared identifier.

Each normaliser returns None for a value it cannot recognise, so a malformed
identifier is dropped rather than stored in a form that could collide.
"""

import re
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Any


class Scheme(StrEnum):
    DOI = "doi"
    PMID = "pmid"
    PMCID = "pmcid"
    ARXIV = "arxiv"
    OPENALEX = "openalex"
    S2 = "s2"
    EUROPEPMC = "europepmc"


# Strongest first. The first identifier a publication is stored under becomes
# its id; later records join it through any identifier they share.
PRIORITY: tuple[Scheme, ...] = tuple(Scheme)

_DOI_PREFIX = re.compile(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_DOI = re.compile(r"^10\.\d{4,9}(\.\d+)*/\S+$")
_ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(.+)$")
_ARXIV_URL = re.compile(
    r"^(https?://(www\.|export\.)?arxiv\.org/(abs|pdf)/|arxiv:)", re.I
)
_ARXIV_NEW = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$")
_ARXIV_OLD = re.compile(r"^([a-z][a-z.-]*(\.[a-z]{2})?/\d{7})(v\d+)?$", re.I)
_PMID = re.compile(r"^(pmid:\s*)?(\d{1,9})$", re.IGNORECASE)
_PMCID = re.compile(r"^(pmcid:\s*)?(pmc)?(\d{1,9})$", re.IGNORECASE)
_OPENALEX = re.compile(r"^(https?://openalex\.org/)?(W\d+)$", re.IGNORECASE)
_S2 = re.compile(r"^[0-9a-f]{40}$")
_EUROPEPMC = re.compile(r"^[A-Z]{3}/[A-Za-z0-9]+$")


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    doi = _DOI_PREFIX.sub("", value.strip()).strip().lower()
    return doi if _DOI.match(doi) else None


def normalize_arxiv(value: str | None) -> str | None:
    """arXiv id without version: ``2401.01234`` or ``hep-th/9901001``."""
    if not value:
        return None
    text = _ARXIV_URL.sub("", value.strip()).removesuffix(".pdf").strip()
    if m := _ARXIV_NEW.match(text):
        return m.group(1)
    if m := _ARXIV_OLD.match(text):
        archive, number = m.group(1).rsplit("/", 1)
        return f"{archive.lower()}/{number}"
    return None


def normalize_pmid(value: str | int | None) -> str | None:
    if value is None or value == "":
        return None
    m = _PMID.match(str(value).strip())
    return str(int(m.group(2))) if m and int(m.group(2)) > 0 else None


def normalize_pmcid(value: str | None) -> str | None:
    if not value:
        return None
    m = _PMCID.match(value.strip())
    return f"PMC{int(m.group(3))}" if m and int(m.group(3)) > 0 else None


def normalize_openalex(value: str | None) -> str | None:
    if not value:
        return None
    m = _OPENALEX.match(value.strip().rstrip("/"))
    return m.group(2).upper() if m else None


def normalize_s2(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip().lower()
    return text if _S2.match(text) else None


def normalize_europepmc(value: str | None) -> str | None:
    """Europe PMC record id as ``SOURCE/ID``, e.g. ``PPR/PPR123456``."""
    if not value:
        return None
    text = value.strip()
    return text if _EUROPEPMC.match(text) else None


_NORMALISERS: dict[Scheme, Callable[[Any], str | None]] = {
    Scheme.DOI: normalize_doi,
    Scheme.PMID: normalize_pmid,
    Scheme.PMCID: normalize_pmcid,
    Scheme.ARXIV: normalize_arxiv,
    Scheme.OPENALEX: normalize_openalex,
    Scheme.S2: normalize_s2,
    Scheme.EUROPEPMC: normalize_europepmc,
}


def normalize(scheme: Scheme, value: str | int | None) -> str | None:
    return _NORMALISERS[scheme](value)


def canonical_identifiers(raw: Mapping[Scheme, str | int | None]) -> dict[Scheme, str]:
    """Normalise a record's identifiers, dropping any that are malformed.

    An arXiv DOI (10.48550/arXiv.<id>) also yields the arXiv id, so an arXiv
    listing and a DataCite record of the same preprint share an identifier.
    """
    result: dict[Scheme, str] = {}
    for scheme in PRIORITY:
        value = normalize(scheme, raw.get(scheme))
        if value is not None:
            result[scheme] = value
    doi = result.get(Scheme.DOI)
    if doi and Scheme.ARXIV not in result and (m := _ARXIV_DOI.match(doi)):
        arxiv = normalize_arxiv(m.group(1))
        if arxiv:
            result[Scheme.ARXIV] = arxiv
    return result


def format_identifier(scheme: Scheme, value: str) -> str:
    return f"{scheme.value}:{value}"


def parse_identifier(text: str) -> tuple[Scheme, str]:
    """``doi:10.1/x`` -> (Scheme.DOI, "10.1/x"), normalised."""
    prefix, sep, rest = text.partition(":")
    if not sep:
        raise ValueError(f"identifier needs a scheme prefix: {text!r}")
    try:
        scheme = Scheme(prefix.lower())
    except ValueError:
        raise ValueError(f"unknown identifier scheme: {prefix!r}") from None
    value = normalize(scheme, rest)
    if value is None:
        raise ValueError(f"malformed {scheme.value} identifier: {rest!r}")
    return scheme, value


def primary(identifiers: Mapping[Scheme, str]) -> tuple[Scheme, str]:
    for scheme in PRIORITY:
        if scheme in identifiers:
            return scheme, identifiers[scheme]
    raise ValueError("a publication needs at least one identifier")
