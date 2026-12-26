"""Load the curated YAML into one validated, typed Dataset.

Layout: one list file per record type (segments.yaml, deals.yaml, compute.yaml,
assets.yaml, regulatory.yaml) and one file per org profile (orgs/<id>.yaml). A
missing file means "none yet"; an unrecognised .yaml file is an error, because its
records would otherwise vanish from the page without anyone noticing.

Every problem in every file is collected and raised together as one DataError, so
a run that adds many extracted records shows all the bad ones at once. Checks
happen in two passes: each record against its model, then references between
records (unique ids, known orgs and segments, filename matching the org id).
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from lab_industry.schemas import (
    ClinicalAsset,
    ComputeCluster,
    Deal,
    Org,
    RegulatoryEvent,
    Segment,
    is_slug,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
LIST_FILES = ("segments", "deals", "compute", "assets", "regulatory")
ORGS_DIR = "orgs"


@dataclass(frozen=True)
class Problem:
    file: str  # relative to the data directory
    record: str  # the record's id, "#n" when it has no usable id, "" for the file
    message: str

    def __str__(self) -> str:
        return "  ".join(
            part for part in (self.file, self.record, self.message) if part
        )


class DataError(Exception):
    """The curated data has problems; `problems` lists every one found."""

    def __init__(self, problems: Sequence[Problem]) -> None:
        self.problems = list(problems)
        lines = "\n".join(f"  {p}" for p in self.problems)
        super().__init__(f"{len(self.problems)} problem(s) in curated data:\n{lines}")


@dataclass(frozen=True)
class Dataset:
    segments: Mapping[str, Segment]
    orgs: Mapping[str, Org]
    deals: tuple[Deal, ...]
    compute: tuple[ComputeCluster, ...]
    assets: tuple[ClinicalAsset, ...]
    regulatory: tuple[RegulatoryEvent, ...]


def load_dataset(data_dir: Path = DATA_DIR) -> Dataset:
    """Load and validate everything under `data_dir`; raise DataError on problems."""
    if not data_dir.is_dir():
        raise FileNotFoundError(f"curated data directory not found: {data_dir}")
    problems: list[Problem] = []
    _check_layout(data_dir, problems)

    segments, segment_ids = _load_list(data_dir, "segments", Segment, problems)
    deals, _ = _load_list(data_dir, "deals", Deal, problems)
    compute, _ = _load_list(data_dir, "compute", ComputeCluster, problems)
    assets, _ = _load_list(data_dir, "assets", ClinicalAsset, problems)
    regulatory, _ = _load_list(data_dir, "regulatory", RegulatoryEvent, problems)
    orgs, org_ids = _load_orgs(data_dir, problems)

    by_segment = {s.id: s for s in segments}
    for org in orgs:
        _check_segment(org, by_segment, segment_ids, problems)
    for deal in deals:
        _check_org_ref("deals.yaml", deal.id, "pharma", deal.pharma, org_ids, problems)
        if is_slug(deal.partner):
            _check_org_ref(
                "deals.yaml", deal.id, "partner", deal.partner, org_ids, problems
            )
    for cluster in compute:
        _check_org_ref(
            "compute.yaml", cluster.id, "org", cluster.org, org_ids, problems
        )
    for asset in assets:
        if is_slug(asset.developer):
            _check_org_ref(
                "assets.yaml", asset.id, "developer", asset.developer, org_ids, problems
            )

    if problems:
        raise DataError(problems)
    return Dataset(
        segments=by_segment,
        orgs={o.id: o for o in orgs},
        deals=tuple(deals),
        compute=tuple(compute),
        assets=tuple(assets),
        regulatory=tuple(regulatory),
    )


# --- Reading YAML -----------------------------------------------------------------


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects a key repeated within one mapping.

    Plain safe_load keeps the last value silently, so a duplicated field would lose
    data before validation could ever see it.
    """


def _construct_unique_mapping(
    loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    seen: set[Hashable] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if isinstance(key, Hashable):
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key {key!r}", key_node.start_mark
                )
            seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)

_INVALID = object()  # returned by _read_yaml when the file could not be parsed


def _read_yaml(path: Path, rel: str, problems: list[Problem]) -> Any:
    """Parse one file; on a syntax error record a problem and return _INVALID."""
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except yaml.MarkedYAMLError as e:
        where = f"line {e.problem_mark.line + 1}: " if e.problem_mark else ""
        problems.append(Problem(rel, "", f"invalid YAML: {where}{e.problem}"))
    except yaml.YAMLError as e:
        problems.append(Problem(rel, "", f"invalid YAML: {e}"))
    return _INVALID


# --- Files and records ------------------------------------------------------------


def _check_layout(data_dir: Path, problems: list[Problem]) -> None:
    """Flag .yaml/.yml files the loader would otherwise ignore.

    Other files (a README) are left alone.
    """
    expected = ", ".join(f"{name}.yaml" for name in LIST_FILES)
    for path in sorted(data_dir.glob("*.y*ml")):
        if path.suffix != ".yaml" or path.stem not in LIST_FILES:
            problems.append(
                Problem(
                    path.name,
                    "",
                    f"unrecognised file (expected {expected} or {ORGS_DIR}/<id>.yaml)",
                )
            )
    for path in sorted((data_dir / ORGS_DIR).glob("*.yml")):
        problems.append(
            Problem(f"{ORGS_DIR}/{path.name}", "", "org files must end in .yaml")
        )


def _record_label(item: object, index: int) -> str:
    if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]:
        return str(item["id"])
    return f"#{index + 1}"


def _validation_problems(
    rel: str, record: str, error: ValidationError
) -> list[Problem]:
    """One Problem per Pydantic error, located by field path, e.g. upfront.millions."""
    problems = []
    for err in error.errors():
        field = ".".join(str(part) for part in err["loc"])
        message = f"{field}: {err['msg']}" if field else err["msg"]
        problems.append(Problem(rel, record, message))
    return problems


def _load_list[M: BaseModel](
    data_dir: Path, name: str, model: type[M], problems: list[Problem]
) -> tuple[list[M], set[str]]:
    """Validate a list file's records.

    Returns the valid records plus every id the file declares, valid or not, so
    references to a record that failed validation aren't reported a second time
    as unknown.
    """
    path = data_dir / f"{name}.yaml"
    rel = path.name
    if not path.exists():
        return [], set()
    raw = _read_yaml(path, rel, problems)
    if raw is _INVALID:
        return [], set()
    if raw is None:  # an empty file
        return [], set()
    if not isinstance(raw, list):
        problems.append(Problem(rel, "", "expected a list of records"))
        return [], set()

    records: list[M] = []
    declared: set[str] = set()
    seen: set[str] = set()
    for index, item in enumerate(raw):
        label = _record_label(item, index)
        if not label.startswith("#"):
            declared.add(label)
            if label in seen:
                problems.append(Problem(rel, label, "duplicate id"))
            seen.add(label)
        try:
            records.append(model.model_validate(item))
        except ValidationError as e:
            problems.extend(_validation_problems(rel, label, e))
    return records, declared


def _load_orgs(data_dir: Path, problems: list[Problem]) -> tuple[list[Org], set[str]]:
    """Validate orgs/<id>.yaml files.

    The known ids come from the filenames, so a profile that fails validation still
    counts as existing for reference checks.
    """
    orgs: list[Org] = []
    paths = sorted((data_dir / ORGS_DIR).glob("*.yaml"))
    for path in paths:
        rel = f"{ORGS_DIR}/{path.name}"
        raw = _read_yaml(path, rel, problems)
        if raw is _INVALID:
            continue
        if not isinstance(raw, dict):
            problems.append(Problem(rel, "", "expected one org record (a mapping)"))
            continue
        try:
            org = Org.model_validate(raw)
        except ValidationError as e:
            problems.extend(_validation_problems(rel, path.stem, e))
            continue
        if org.id != path.stem:
            problems.append(
                Problem(rel, org.id, f"id does not match filename {path.name!r}")
            )
            continue
        orgs.append(org)
    return orgs, {path.stem for path in paths}


# --- References between records ---------------------------------------------------


def _check_org_ref(
    rel: str,
    record: str,
    field: str,
    value: str,
    org_ids: set[str],
    problems: list[Problem],
) -> None:
    if value not in org_ids:
        problems.append(
            Problem(
                rel,
                record,
                f"{field}: unknown org {value!r} (no {ORGS_DIR}/{value}.yaml; "
                "use the display name for organisations without a profile)",
            )
        )


def _check_segment(
    org: Org,
    by_segment: Mapping[str, Segment],
    segment_ids: set[str],
    problems: list[Problem],
) -> None:
    rel = f"{ORGS_DIR}/{org.id}.yaml"
    segment = by_segment.get(org.segment)
    if segment is None:
        if org.segment not in segment_ids:  # else: segments.yaml already reported it
            problems.append(
                Problem(rel, org.id, f"segment: unknown segment {org.segment!r}")
            )
    elif segment.group != org.group:
        problems.append(
            Problem(
                rel,
                org.id,
                f"segment: {org.segment!r} is a {segment.group} segment, "
                f"but this org is {org.group}",
            )
        )
