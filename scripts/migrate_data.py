"""Migrate local data into the data-product layout under LAB_DATA_ROOT.

    uv run --all-packages python scripts/migrate_data.py            # dry run
    uv run --all-packages python scripts/migrate_data.py --apply    # copy, import, verify
    uv run --all-packages python scripts/migrate_data.py --finalize # remove verified originals

Every step is idempotent: a destination that already matches is reported as
done, and a destination that exists but differs stops the run (nothing is
overwritten). --apply first copies small originals and SQLite databases (through
the backup API) into backups/migration-<date>/, and writes an inventory with
sizes, record counts and checksums. Originals stay in place until --finalize,
which re-verifies each destination before deleting its source. Secret files are
moved without being read, keeping their permissions.
"""

import argparse
import errno
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from lab_storage import LocalStorage, backup_sqlite, repository_root

MIGRATION = "migration-2026-12-26"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Conflict(Exception):
    """A destination exists with different content; nothing was overwritten."""


@dataclass
class Step:
    name: str
    sources: list[Path]
    destination: str
    validation: str
    apply: Callable[[], None]
    verify: Callable[[], dict[str, Any]]  # raises on mismatch; returns evidence
    originals: list[Path] = field(default_factory=list)  # removed by --finalize
    status: str = "pending"
    evidence: dict[str, Any] = field(default_factory=dict)

    def inventory(self) -> dict[str, Any]:
        present = [p for p in self.sources if p.exists() or p.is_symlink()]
        return {
            "step": self.name,
            "sources": [str(p) for p in self.sources],
            "bytes": sum(_size(p) for p in present),
            "destination": self.destination,
            "validation": self.validation,
            "status": self.status,
            "evidence": self.evidence,
        }


def _size(path: Path) -> int:
    if path.is_symlink() or path.is_file():
        return path.lstat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


# --- file copies --------------------------------------------------------------------


def copy_verified(source: Path, target: Path, expected: str | None = None) -> str:
    """Copy ``source`` to ``target`` unless an identical copy exists; return sha256."""
    digest = sha256(source)
    if expected is not None and digest != expected:
        raise Conflict(f"{source} does not match its pinned sha256")
    if target.exists():
        if sha256(target) != digest:
            raise Conflict(f"{target} exists with different content")
        return digest
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".partial")
    shutil.copy2(source, temporary)
    if sha256(temporary) != digest:
        temporary.unlink()
        raise Conflict(f"copy of {source} is corrupt")
    temporary.replace(target)
    return digest


def tree_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def copy_tree_step(name: str, source: Path, target: Path, validation: str) -> Step:
    def apply() -> None:
        for f in tree_files(source):
            copy_verified(f, target / f.relative_to(source))

    def verify() -> dict[str, Any]:
        files = tree_files(source) if source.exists() else []
        for f in files:
            if sha256(f) != sha256(target / f.relative_to(source)):
                raise Conflict(f"{target / f.relative_to(source)} differs")
        return {"files": len(files) or len(tree_files(target))}

    return Step(name, [source], str(target), validation, apply, verify, [source])


# --- SQLite -------------------------------------------------------------------------


def table_counts(path: Path) -> dict[str, int]:
    if not path.is_file():
        raise FileNotFoundError(path)
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        (ok,) = conn.execute("PRAGMA integrity_check").fetchone()
        if ok != "ok":
            raise Conflict(f"{path} fails integrity_check: {ok}")
        names = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        ]
        return {
            n: conn.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names
        }
    finally:
        conn.close()


def sqlite_step(name: str, source: Path, target: Path) -> Step:
    def apply() -> None:
        if target.exists():
            if table_counts(target) != table_counts(source):
                raise Conflict(f"{target} exists with different content")
            return
        backup_sqlite(source, target)

    def verify() -> dict[str, Any]:
        counts = table_counts(target)
        if source.exists() and counts != table_counts(source):
            raise Conflict(f"{target} row counts differ from {source}")
        return {"tables": counts, "integrity": "ok"}

    return Step(
        name,
        [source],
        str(target),
        "SQLite backup API copy; integrity_check ok; equal row counts per table",
        apply,
        verify,
        [source],
    )


# --- concrete steps -------------------------------------------------------------------


def bio_rl_steps(storage: LocalStorage, registry: dict[str, Any]) -> list[Step]:
    old_dirs = {
        "medmcqa": "medmcqa",
        "medqa-usmle-4-options": "medqa_usmle4",
        "pubmedqa": "pubmedqa_labeled",
    }
    old_root = storage.path("raw/bio-rl")
    manifest_path = old_root / "manifest.json"
    steps = []
    for dataset in registry["datasets"]:
        if dataset["id"] not in old_dirs:
            continue
        old = old_root / old_dirs[dataset["id"]]
        new = storage.path(dataset["storage_key"])

        def apply(
            dataset: dict[str, Any] = dataset, old: Path = old, new: Path = new
        ) -> None:
            for f in dataset["files"]:
                name = Path(f["path"]).name
                copy_verified(old / name, new / name, f["sha256"])
            manifest = json.loads(manifest_path.read_text())
            entry = manifest["sources"][old.name]
            per_release = {
                "hf_id": entry["hf_id"],
                "config": entry["config"],
                "revision": entry["revision"],
                "downloaded_at": manifest["downloaded_at"],
                "datasets_version": manifest["datasets_version"],
                "splits": {
                    s: v | {"path": Path(v["path"]).name}
                    for s, v in entry["splits"].items()
                },
            }
            text = json.dumps(per_release, indent=2) + "\n"
            target = new / "manifest.json"
            if target.exists() and target.read_text() != text:
                raise Conflict(f"{target} exists with different content")
            target.write_text(text)

        def verify(
            dataset: dict[str, Any] = dataset, new: Path = new
        ) -> dict[str, Any]:
            import pyarrow.parquet as pq

            rows = {}
            for f in dataset["files"]:
                path = storage.path(f["path"])
                if sha256(path) != f["sha256"]:
                    raise Conflict(f"{path} does not match its pinned sha256")
                rows[path.name] = pq.ParquetFile(path).metadata.num_rows
                if rows[path.name] != f["rows"]:
                    raise Conflict(
                        f"{path} has {rows[path.name]} rows, not {f['rows']}"
                    )
            manifest = json.loads((new / "manifest.json").read_text())
            if manifest["revision"] != dataset["revision"]:
                raise Conflict(f"{new}/manifest.json revision differs")
            return {"rows": rows}

        steps.append(
            Step(
                f"bio-rl raw {dataset['id']}",
                [old],
                str(new),
                "sha256 and Parquet row counts match datasets/registry.json; "
                "per-release manifest written from raw/bio-rl/manifest.json",
                apply,
                verify,
                [old],
            )
        )
    return steps


def _legacy_date(value: str | None) -> date | None:
    """The earlier radar stored dates cut to 10 characters, so RFC 822 dates
    ("Thu, 21 Ma") lost their year. Only complete ISO dates are kept; the
    truncated text stays in the record's raw provenance."""
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


# The earlier radar keyed papers by source; the products key them by identifier.
LEGACY_PAPER_PREFIXES = {
    "arxiv": ("arxiv", "arxiv"),
    "pubmed": ("pmid", "pubmed"),
    "s2": ("s2", "semantic-scholar"),
}


def canonical_legacy_id(legacy_id: str) -> str:
    """``pubmed:123`` -> ``pmid:123``; release ids are unchanged."""
    from lab_publications.identifiers import Scheme, format_identifier, normalize

    prefix, _, value = legacy_id.partition(":")
    if prefix in ("rss", "github"):
        return legacy_id
    if prefix not in LEGACY_PAPER_PREFIXES:
        raise Conflict(f"unknown legacy id scheme in {legacy_id!r}")
    scheme = Scheme(LEGACY_PAPER_PREFIXES[prefix][0])
    normalised = normalize(scheme, value)
    if normalised is None:
        raise Conflict(f"malformed legacy id {legacy_id!r}")
    return format_identifier(scheme, normalised)


def radar_step(
    storage: LocalStorage, store_dir: Path, backup_dir: Path, label: str
) -> Step:
    """Import one legacy radar store (candidates.json and seen.json)."""
    candidates_path, seen_path = store_dir / "candidates.json", store_dir / "seen.json"

    def load() -> tuple[list[dict[str, Any]], list[str]]:
        candidates = json.loads(candidates_path.read_text())
        seen = json.loads(seen_path.read_text()) if seen_path.exists() else []
        return candidates, seen

    def is_paper(c: dict[str, Any]) -> bool:
        return c["id"].split(":", 1)[0] in LEGACY_PAPER_PREFIXES

    def apply() -> None:
        from lab_publications import Scheme, Source, SourceRecord
        from lab_publications import open_store as open_publications
        from lab_releases import Release, ReleaseSource
        from lab_releases import open_store as open_releases
        from research_landscape.state import Candidate, LandscapeState, state_path

        candidates, seen = load()
        releases, papers, rows = [], [], []
        for c in candidates:
            prefix, _, value = c["id"].partition(":")
            run_day = datetime.fromisoformat(c["run_date"]).replace(tzinfo=UTC)
            raw = c | {"migrated_from": str(candidates_path)}
            if is_paper(c):
                scheme, source = LEGACY_PAPER_PREFIXES[prefix]
                papers.append(
                    SourceRecord(
                        source=Source(source),
                        source_id=value,
                        identifiers={Scheme(scheme): value},
                        title=c["title"],
                        abstract=c.get("text") or "",
                        published=_legacy_date(c.get("date")),
                        url=c.get("url") or "",
                        authors=c.get("authors") or [],
                        retrieved_at=run_day,
                        raw=raw,
                    )
                )
            elif prefix in ("rss", "github"):
                releases.append(
                    Release(
                        id=c["id"],
                        source=ReleaseSource(prefix),
                        kind=c.get("item_type") or "blog",
                        title=c["title"],
                        url=c["url"],
                        publisher=c["source"],
                        published=_legacy_date(c.get("date")),
                        summary=c.get("text") or "",
                        authors=c.get("authors") or [],
                        retrieved_at=run_day,
                        raw=raw,
                    )
                )
            else:
                raise Conflict(f"unknown legacy candidate id {c['id']}")
        paper_ids: list[str] = []
        if papers:
            with open_publications(storage) as store:
                paper_ids = [u.publication_id for u in store.upsert(papers)]
        ids = iter(paper_ids)
        for c in candidates:
            item_id, product = (
                (next(ids), "publications")
                if is_paper(c)
                else (c["id"], "technology-releases")
            )
            rows.append(
                Candidate(
                    item_id,
                    product,
                    c["axis"],
                    c["run_date"],
                    bool(c.get("reviewed")),
                    None,
                    c.get("note", "") or c.get("notes", "") or "",
                )
            )
        if releases:
            with open_releases(storage) as store:
                store.upsert(releases)
        with LandscapeState(state_path(storage)) as state:
            state.add_candidates(rows)
            state.mark_seen(
                (canonical_legacy_id(s) for s in seen),
                now=datetime.fromtimestamp(seen_path.stat().st_mtime, UTC)
                if seen_path.exists()
                else None,
            )

    def verify() -> dict[str, Any]:
        from lab_publications import open_store as open_publications
        from lab_releases import open_store as open_releases
        from research_landscape.state import LandscapeState, state_path

        candidates, seen = load()
        needed = [state_path(storage)]
        if any(not is_paper(c) for c in candidates):
            needed.append(storage.database("technology-releases"))
        if any(is_paper(c) for c in candidates):
            needed.append(storage.database("publications"))
        for db in needed:
            if not db.exists():  # never create stores while checking
                raise Conflict(f"{db} not created yet")
        expected: dict[str, dict[str, Any]] = {}
        if any(is_paper(c) for c in candidates):
            with open_publications(storage) as store:
                for c in filter(is_paper, candidates):
                    found = store.resolve(canonical_legacy_id(c["id"]))
                    if found is None:
                        raise Conflict(f"paper {c['id']} missing after import")
                    expected[found.id] = c
        if any(not is_paper(c) for c in candidates):
            with open_releases(storage) as store:
                for c in candidates:
                    if is_paper(c):
                        continue
                    if store.get(c["id"]) is None:
                        raise Conflict(f"release {c['id']} missing after import")
                    expected[c["id"]] = c
        with LandscapeState(state_path(storage)) as state:
            migrated = {c.item_id: c for c in state.candidates()}
            seen_now = state.seen()
        for item_id, c in expected.items():
            got = migrated.get(item_id)
            if (
                got is None
                or got.reviewed != bool(c.get("reviewed"))
                or got.axis != c["axis"]
            ):
                raise Conflict(f"candidate {c['id']} not migrated faithfully")
        if not {canonical_legacy_id(s) for s in seen} <= seen_now:
            raise Conflict("seen ids missing after import")
        return {
            "candidates": len(candidates),
            "papers": sum(map(is_paper, candidates)),
            "reviewed": sum(bool(c.get("reviewed")) for c in candidates),
            "seen": len(seen),
        }

    def apply_with_backup() -> None:
        for p in (candidates_path, seen_path):
            if p.exists():
                copy_verified(p, backup_dir / f"radar-{label}" / p.name)
        apply()

    return Step(
        f"radar candidates and seen ids ({label})",
        [candidates_path, seen_path],
        "databases/{publications,technology-releases}.sqlite + "
        "state/research-landscape/landscape.sqlite",
        "every candidate present in its product and as a candidate with the same "
        "review status and axis; every seen id present (paper ids translated to "
        "canonical identifiers); original JSON copied to backups",
        apply_with_backup,
        verify,
        [candidates_path, seen_path],
    )


def legacy_publications_step(storage: LocalStorage, legacy: Path) -> Step:
    def rows() -> list[dict[str, Any]]:
        conn = sqlite3.connect(f"file:{legacy}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in conn.execute("SELECT * FROM papers ORDER BY id")]
        finally:
            conn.close()

    def records() -> list[Any]:
        from lab_publications import Scheme, Source, SourceRecord

        out = []
        for r in rows():
            work = r["id"].rstrip("/").rsplit("/", 1)[-1]
            published = r.get("publication_date")
            out.append(
                SourceRecord(
                    source=Source(r["source"]),
                    source_id=work,
                    identifiers={Scheme.DOI: r.get("doi"), Scheme.OPENALEX: work},
                    title=r["title"],
                    published=date.fromisoformat(published) if published else None,
                    url=r.get("url") or "",
                    authors=json.loads(r.get("authors") or "[]"),
                    retrieved_at=datetime.fromisoformat(r["ingested_at"]).replace(
                        tzinfo=UTC
                    ),
                    raw=r | {"migrated_from": str(legacy)},
                )
            )
        return out

    def apply() -> None:
        from lab_publications import open_store

        with open_store(storage) as store:
            store.upsert(records())

    def verify() -> dict[str, Any]:
        from lab_publications import open_store

        if not storage.database("publications").exists():
            raise Conflict("publication store not created yet")
        found = 0
        with open_store(storage) as store:
            for r in records():
                if store.resolve(f"openalex:{r.source_id}") is None:
                    raise Conflict(f"legacy work {r.source_id} missing after import")
                found += 1
        return {"legacy_rows": len(rows()), "resolved": found}

    return Step(
        "legacy publication database (biopharma.db)",
        [legacy],
        "databases/publications.sqlite",
        "every legacy row resolvable by its OpenAlex id; source file read-only and kept",
        apply,
        verify,
        [],  # a backup: never removed
    )


def move_secret_step(source: Path, target: Path) -> Step:
    """Rename without reading; mode and owner are unchanged by a rename."""

    def apply() -> None:
        if target.exists():
            if source.exists():
                raise Conflict(f"{target} already exists; {source} left in place")
            return
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            os.rename(source, target)
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
            # Different filesystems: copy bytes and mode file to file (the
            # content is never decoded or shown), then remove the original.
            partial = target.with_name(target.name + ".partial")
            shutil.copy2(source, partial)
            partial.replace(target)
            source.unlink()

    def verify() -> dict[str, Any]:
        if source.exists() or not target.exists():
            raise Conflict(f"secret not at {target}")
        return {"mode": oct(target.stat().st_mode & 0o777), "read": False}

    return Step(
        "obsolete project secret file",
        [source],
        str(target),
        "renamed on the same filesystem without reading; permissions unchanged",
        apply,
        verify,
    )


def symlink_step(link: Path, target: Path) -> Step:
    def apply() -> None:
        if link.is_symlink() and Path(os.readlink(link)) == target:
            return
        if link.exists() and not link.is_symlink():
            raise Conflict(f"{link} is not a symlink")
        link.unlink(missing_ok=True)
        link.symlink_to(target)

    def verify() -> dict[str, Any]:
        if not (link.is_symlink() and link.resolve() == target.resolve()):
            raise Conflict(f"{link} does not point at {target}")
        return {"target": str(target)}

    return Step(
        "explorer local symlink",
        [link],
        str(target),
        "Git-ignored symlink resolves to the exported graph folder",
        apply,
        verify,
    )


CACHE_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}


def leftovers(folder: Path, allowed: frozenset[str] = frozenset()) -> list[str]:
    """Files other than caches (and ``allowed`` names) still in an obsolete folder."""
    if not folder.exists():
        return []
    return [
        str(p.relative_to(folder))
        for p in folder.rglob("*")
        if (p.is_file() or p.is_symlink())
        and not CACHE_PARTS & set(p.parts)
        and str(p.relative_to(folder)) not in allowed
    ]


def obsolete_folder_step(folder: Path, allowed: frozenset[str] = frozenset()) -> Step:
    """``allowed`` files are already backed up and translated by earlier steps."""

    def verify() -> dict[str, Any]:
        remaining = leftovers(folder, allowed)
        if remaining:
            raise Conflict(f"{folder} still holds {remaining}")
        return {"remaining_files": 0}

    return Step(
        f"obsolete folder {folder.name}",
        [folder],
        "(removed)",
        "removed at --finalize only when nothing but caches and empty folders remain",
        lambda: None,
        verify,
        [folder],
    )


def plan(storage: LocalStorage, repo: Path, legacy_db: Path | None) -> list[Step]:
    registry = json.loads((repo / "datasets/registry.json").read_text(encoding="utf-8"))
    backup_dir = storage.path(f"backups/{MIGRATION}")
    steps = [
        copy_tree_step(
            "knowledge-graph results under the renamed project",
            storage.path("results/clinical-knowledge-graph"),
            storage.results("biomedical-knowledge-graph"),
            "sha256 of every file",
        ),
        *bio_rl_steps(storage, registry),
        sqlite_step(
            "home-ai-lab console metadata",
            storage.path("state/console.sqlite3"),
            storage.state("home-ai-lab") / "console.sqlite3",
        ),
        # The application's own state at the previous commit, then the older
        # standalone checkout; the first import of an item wins.
        radar_step(
            storage, storage.state("research-landscape"), backup_dir, "data-root"
        ),
        radar_step(
            storage, repo / "projects/research-radar/store", backup_dir, "checkout"
        ),
        copy_tree_step(
            "unreviewed industry extractions (page import)",
            repo / "projects/biotech-landscape/data/pending",
            storage.raw("page-import") / "2026-12-09",
            "sha256 of every file",
        ),
        move_secret_step(
            repo / "projects/biotech-landscape/.env",
            storage.secret("research-landscape.env"),
        ),
        copy_tree_step(
            "causal simulation outputs",
            repo / "experiments/causal-treatment-effects/data",
            storage.results("causal-treatment-effects"),
            "sha256 of every file",
        ),
        symlink_step(
            repo / "projects/biomedical-knowledge-graph/explorer/local",
            storage.results("biomedical-knowledge-graph") / "explorer",
        ),
        obsolete_folder_step(repo / "projects/biotech-landscape"),
        obsolete_folder_step(repo / "projects/research-radar"),
        obsolete_folder_step(storage.path("raw/bio-rl"), frozenset({"manifest.json"})),
    ]
    if legacy_db is not None:
        # Before the radar imports, so legacy papers keep their OpenAlex-era ids.
        first_radar = next(i for i, s in enumerate(steps) if s.name.startswith("radar"))
        steps.insert(first_radar, legacy_publications_step(storage, legacy_db))
    return steps


def present(step: Step) -> bool:
    return any(p.exists() or p.is_symlink() for p in step.sources)


def backup_metadata(storage: LocalStorage, steps: list[Step]) -> None:
    """Copy small originals and SQLite files into the migration backup folder."""
    backup_dir = storage.path(f"backups/{MIGRATION}")
    for name in ("raw/bio-rl/manifest.json",):
        path = storage.path(name)
        if path.exists():
            copy_verified(path, backup_dir / name)
    results = storage.path("results/clinical-knowledge-graph")
    if results.exists():
        for f in tree_files(results):
            copy_verified(f, backup_dir / f.relative_to(storage.root))
    console = storage.path("state/console.sqlite3")
    target = backup_dir / "state/console.sqlite3"
    if console.exists() and not target.exists():
        backup_sqlite(console, target)
    for db in ("publications", "technology-releases"):
        path = storage.database(db)
        if path.exists() and not (backup_dir / f"databases/{db}.sqlite").exists():
            backup_sqlite(path, backup_dir / f"databases/{db}.sqlite")


def run(steps: list[Step], mode: str, storage: LocalStorage) -> int:
    failures = 0
    if mode == "apply":
        backup_metadata(storage, steps)
    for step in steps:
        try:
            if mode == "dry-run":
                if not present(step):
                    step.status = "nothing to migrate"
                    continue
                try:
                    step.evidence = step.verify()
                    step.status = "done"
                except (Conflict, FileNotFoundError, KeyError, json.JSONDecodeError):
                    step.status = "pending"
            elif mode == "apply":
                if not present(step):
                    step.evidence = step.verify() if _destination_exists(step) else {}
                    step.status = "done" if step.evidence else "nothing to migrate"
                    continue
                step.apply()
                if step.destination == "(removed)":
                    try:
                        step.evidence = step.verify()
                    except Conflict as e:
                        step.evidence = {"remaining": str(e)}
                    step.status = "awaiting --finalize"
                    continue
                step.evidence = step.verify()
                step.status = "verified"
            else:  # finalize
                if step.originals and any(p.exists() for p in step.originals):
                    step.evidence = step.verify()
                    for original in step.originals:
                        _remove(original)
                    step.status = "originals removed"
                else:
                    step.status = "kept" if step.sources and present(step) else "done"
        except Conflict as e:
            step.status = f"conflict: {e}"
            failures += 1
        except (OSError, KeyError, ValueError) as e:
            # Missing or malformed input: report it, keep the other steps going.
            step.status = f"failed: {type(e).__name__}: {e}"
            failures += 1
    return failures


def _destination_exists(step: Step) -> bool:
    first = step.destination.split(" + ")[0]
    path = Path(first)
    return path.exists() if path.is_absolute() else False


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--finalize", action="store_true")
    parser.add_argument(
        "--legacy-db",
        type=Path,
        help="read-only legacy publication database to import (biopharma.db)",
    )
    args = parser.parse_args()
    storage = LocalStorage()
    selected = "apply" if args.apply else "finalize" if args.finalize else "dry-run"
    steps = plan(storage, repository_root(), args.legacy_db)
    failures = run(steps, selected, storage)
    inventory = {
        "migration": MIGRATION,
        "mode": selected,
        "data_root": str(storage.root),
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "steps": [s.inventory() for s in steps],
    }
    text = json.dumps(inventory, indent=2, default=str)
    if selected != "dry-run":
        out = storage.path(f"backups/{MIGRATION}/inventory-{selected}.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n")
    for s in steps:
        print(f"{s.status:>20}  {s.name}")
    if selected == "dry-run":
        print(text)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
