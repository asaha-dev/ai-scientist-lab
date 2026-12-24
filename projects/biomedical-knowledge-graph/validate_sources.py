"""Run each staged source release through its existing adapter and report the outcome.

This checks whether the adapters accept real releases; it does not normalize or
repair records. The JSON report goes to results/biomedical-knowledge-graph/.
"""

import argparse
import json
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

from lab_biomedical import Assertion
from lab_biomedical.hgnc import parse_hgnc
from lab_biomedical.omnipath import parse_omnipath
from lab_biomedical.signor import parse_signor
from lab_storage import LocalStorage

CIVIC_THERAPIES = "raw/civic/api-2026-12-19/evidence-therapies.json"


def parse_civic_release(path: Path, release: str) -> Iterator[Assertion]:
    """CIViC reads its whole release directory; rejects are counted, not raised."""
    from export_assertions import export_civic  # sibling script in this directory

    assertions, _ = export_civic(
        LocalStorage(), release, CIVIC_THERAPIES, "2026-10-06", []
    )
    return assertions


Parser = Callable[[Path, str], Iterator[Assertion]]

# (adapter, release, file) for the artifacts pinned in datasets/registry.json.
SOURCES: dict[str, tuple[Parser, str, str]] = {
    "hgnc": (parse_hgnc, "2026-10-06", "hgnc_complete_set_2026-10-06.tsv"),
    "signor": (parse_signor, "Oct2026", "Oct2026_release.txt"),
    "civic": (
        parse_civic_release,
        "01-Dec-2026",
        "01-Dec-2026-AcceptedClinicalEvidenceSummaries.tsv",
    ),
    "omnipath": (
        parse_omnipath,
        "webservice-2026-12-09",
        "interactions_omnipath_9606.tsv",
    ),
}


def validate(parser: Parser, path: Path, release: str) -> dict[str, object]:
    with path.open(encoding="utf-8-sig") as stream:
        header = stream.readline().rstrip("\n").split("\t")
    predicates: Counter[str] = Counter()
    namespaces: Counter[str] = Counter()
    count = 0
    error = None
    try:
        for assertion in parser(path, release):
            count += 1
            predicates[assertion.predicate] += 1
            for identifier in (assertion.subject, assertion.object):
                namespaces[identifier.partition(":")[0]] += 1
    except (ValueError, KeyError) as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "file": str(path.name),
        "columns": header,
        "assertions_before_stop": count,
        "completed": error is None,
        "first_error": error,
        "predicates": dict(predicates.most_common()),
        "namespaces": dict(namespaces.most_common()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("sources", nargs="*", default=list(SOURCES))
    args = parser.parse_args()
    storage = LocalStorage()
    output = storage.path("results/biomedical-knowledge-graph/source-validation")
    output.mkdir(parents=True, exist_ok=True)
    for name in args.sources:
        adapter, release, filename = SOURCES[name]
        report = {"source": name, "release": release}
        report |= validate(
            adapter, storage.path(f"raw/{name}/{release}/{filename}"), release
        )
        (output / f"{name}-{release}.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        status = "ok" if report["completed"] else f"stopped: {report['first_error']}"
        print(
            f"{name} {release}: {report['assertions_before_stop']} assertions; {status}"
        )


if __name__ == "__main__":
    main()
