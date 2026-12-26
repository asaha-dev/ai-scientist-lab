"""Migration: dry run writes nothing, apply is idempotent and verified, conflicts
never overwrite, finalize removes only verified originals."""

import hashlib
import importlib.util
import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from lab_storage import LocalStorage

spec = importlib.util.spec_from_file_location(
    "migrate_data", Path(__file__).resolve().parents[1] / "scripts/migrate_data.py"
)
assert spec and spec.loader
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)

REVISION = "a" * 40


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def world(tmp_path: Path) -> tuple[LocalStorage, Path, Path]:
    """A data root and a repository with one of each kind of legacy data."""
    storage, repo = LocalStorage(tmp_path / "data"), tmp_path / "repo"
    root = storage.root
    (root / "results/clinical-knowledge-graph/quality").mkdir(parents=True)
    (root / "results/clinical-knowledge-graph/quality/signor.json").write_text("{}")
    (root / "results/clinical-knowledge-graph/explorer").mkdir()
    old = root / "raw/bio-rl/medmcqa"
    old.mkdir(parents=True)
    pq.write_table(pa.table({"q": ["a", "b", "c"]}), old / "train.parquet")
    (root / "raw/bio-rl/manifest.json").write_text(
        json.dumps(
            {
                "downloaded_at": "2026-11-12T18:32:28+00:00",
                "datasets_version": "5.1.0",
                "sources": {
                    "medmcqa": {
                        "hf_id": "x/medmcqa",
                        "config": None,
                        "revision": REVISION,
                        "splits": {
                            "train": {"path": "medmcqa/train.parquet", "rows": 3}
                        },
                    }
                },
            }
        )
    )
    (root / "state").mkdir()
    with sqlite3.connect(root / "state/console.sqlite3") as db:
        db.execute("CREATE TABLE executions (created REAL, model TEXT)")
        db.execute("INSERT INTO executions VALUES (1.0, 'm')")
    store = repo / "projects/research-radar/store"
    store.mkdir(parents=True)
    candidate = {
        "id": "rss:00ca115fd268b5c3",
        "title": "Post",
        "url": "https://blog.example/p",
        "source": "Blog",
        "date": "2026-05-20",
        "axis": "leadership_craft",
        "text": "x",
        "authors": [],
        "item_type": "blog",
        "reviewed": True,
        "run_date": "2026-05-25",
    }
    truncated = candidate | {"id": "rss:00000000000000ff", "date": "Thu, 21 Ma"}
    (store / "candidates.json").write_text(json.dumps([candidate, truncated]))
    (store / "seen.json").write_text(json.dumps(["rss:00ca115fd268b5c3", "rss:01"]))
    pending = repo / "projects/biotech-landscape/data/pending"
    pending.mkdir(parents=True)
    (pending / "deals.yaml").write_text("- id: x\n")
    secret = repo / "projects/biotech-landscape/.env"
    secret.write_text("TOKEN=do-not-read\n")
    secret.chmod(0o640)
    (repo / "projects/biotech-landscape/src/__pycache__").mkdir(parents=True)
    (repo / "projects/biotech-landscape/src/__pycache__/x.pyc").write_bytes(b"0")
    (repo / "experiments/causal-treatment-effects/data").mkdir(parents=True)
    (repo / "experiments/causal-treatment-effects/data/oracle.csv").write_text("a\n1\n")
    (repo / "projects/biomedical-knowledge-graph/explorer").mkdir(parents=True)
    (repo / "projects/biomedical-knowledge-graph/explorer/local").symlink_to(
        "../../../data/results/clinical-knowledge-graph/explorer"
    )
    (repo / "datasets").mkdir()
    (repo / "datasets/registry.json").write_text(
        json.dumps(
            {
                "datasets": [
                    {
                        "id": "medmcqa",
                        "revision": REVISION,
                        "storage_key": f"raw/medmcqa/{REVISION}",
                        "files": [
                            {
                                "path": f"raw/medmcqa/{REVISION}/train.parquet",
                                "rows": 3,
                                "sha256": digest(old / "train.parquet"),
                            }
                        ],
                    }
                ]
            }
        )
    )
    legacy = tmp_path / "backups/biopharma.db"
    legacy.parent.mkdir()
    with sqlite3.connect(legacy) as db:
        db.execute(
            "CREATE TABLE papers (id TEXT PRIMARY KEY, title TEXT, doi TEXT, "
            "publication_date TEXT, authors TEXT, url TEXT, source TEXT, ingested_at TEXT)"
        )
        db.execute(
            "INSERT INTO papers VALUES ('https://openalex.org/W1', 'Legacy', "
            "'https://doi.org/10.1000/legacy', '2026-01-01', '[\"A\"]', '', 'openalex', "
            "'2026-10-18 00:32:53')"
        )
    return storage, repo, legacy


def snapshot(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): (digest(p) if p.is_file() else "dir")
        for p in sorted(root.rglob("*"))
        if not p.is_symlink()
    }


def statuses(steps: list) -> dict[str, str]:
    return {s.name: s.status for s in steps}


def test_dry_run_writes_nothing(world) -> None:
    storage, repo, legacy = world
    before = snapshot(storage.root), snapshot(repo)
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "dry-run", storage) == 0
    expected = {s.name: "pending" for s in steps}
    expected["radar candidates and seen ids (data-root)"] = "nothing to migrate"
    assert statuses(steps) == expected
    assert (snapshot(storage.root), snapshot(repo)) == before


def test_apply_is_verified_and_idempotent(world) -> None:
    storage, repo, legacy = world
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "apply", storage) == 0, statuses(steps)
    root = storage.root
    new = root / f"raw/medmcqa/{REVISION}"
    assert pq.ParquetFile(new / "train.parquet").metadata.num_rows == 3
    manifest = json.loads((new / "manifest.json").read_text())
    assert manifest["splits"]["train"]["path"] == "train.parquet"
    assert (root / "results/biomedical-knowledge-graph/quality/signor.json").exists()
    assert (root / "state/home-ai-lab/console.sqlite3").exists()
    assert (root / f"backups/{migrate.MIGRATION}/state/console.sqlite3").exists()
    assert (root / f"backups/{migrate.MIGRATION}/radar-checkout/seen.json").exists()
    secret = root / "secrets/research-landscape.env"
    assert secret.stat().st_mode & 0o777 == 0o640  # moved, not rewritten
    assert (repo / "projects/biomedical-knowledge-graph/explorer/local").resolve() == (
        root / "results/biomedical-knowledge-graph/explorer"
    ).resolve()

    from lab_publications import PublicationStore
    from research_landscape.state import LandscapeState

    with PublicationStore(storage.database("publications")) as p:
        found = p.resolve("doi:10.1000/legacy")
        assert found is not None and found.id == "doi:10.1000/legacy"
        [prov] = p.source_records(found.id)
        assert prov["raw"]["migrated_from"] == str(legacy)
    with LandscapeState(root / "state/research-landscape/landscape.sqlite") as s:
        assert {c.item_id for c in s.candidates()} == {
            "rss:00ca115fd268b5c3",
            "rss:00000000000000ff",
        }
        assert all(c.reviewed for c in s.candidates()) and s.seen() == {
            "rss:00ca115fd268b5c3",
            "rss:01",
        }

    from lab_releases import ReleaseStore

    with ReleaseStore(storage.database("technology-releases")) as r:
        kept = r.get("rss:00000000000000ff")
        assert kept is not None and kept.published is None
        assert kept.raw["date"] == "Thu, 21 Ma"  # nothing invented
        dated = r.get("rss:00ca115fd268b5c3")
        assert dated is not None and str(dated.published) == "2026-05-20"

    again = migrate.plan(storage, repo, legacy)
    assert migrate.run(again, "apply", storage) == 0
    with PublicationStore(storage.database("publications")) as p:
        assert p.count() == 1


def test_conflicting_destination_is_never_overwritten(world) -> None:
    storage, repo, legacy = world
    target = storage.root / "results/biomedical-knowledge-graph/quality/signor.json"
    target.parent.mkdir(parents=True)
    target.write_text('{"different": true}')
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "apply", storage) == 1
    assert statuses(steps)[
        "knowledge-graph results under the renamed project"
    ].startswith("conflict")
    assert target.read_text() == '{"different": true}'


def test_finalize_removes_only_verified_originals(world) -> None:
    storage, repo, legacy = world
    migrate.run(migrate.plan(storage, repo, legacy), "apply", storage)
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "finalize", storage) == 0, statuses(steps)
    root = storage.root
    assert not (root / "results/clinical-knowledge-graph").exists()
    assert not (root / "raw/bio-rl").exists()  # old manifest is in the backup
    assert not (root / "state/console.sqlite3").exists()
    assert not (repo / "projects/research-radar").exists()
    assert not (repo / "projects/biotech-landscape").exists()
    assert legacy.exists()  # backups are never removed
    assert (root / f"backups/{migrate.MIGRATION}/state/console.sqlite3").exists()
    # A rerun after finalisation is a no-op.
    assert migrate.run(migrate.plan(storage, repo, legacy), "apply", storage) == 0


def test_finalize_keeps_a_folder_with_unexpected_files(world) -> None:
    storage, repo, legacy = world
    migrate.run(migrate.plan(storage, repo, legacy), "apply", storage)
    (repo / "projects/biotech-landscape/notes.md").write_text("mine")
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "finalize", storage) == 1
    assert (repo / "projects/biotech-landscape/notes.md").exists()


def test_copy_verified_rejects_pinned_mismatch(tmp_path: Path) -> None:
    source = tmp_path / "a"
    source.write_text("x")
    with pytest.raises(migrate.Conflict, match="pinned"):
        migrate.copy_verified(source, tmp_path / "b", expected="0" * 64)
    assert not (tmp_path / "b").exists()


def test_data_root_radar_papers_keep_review_and_seen_ids_are_translated(world) -> None:
    storage, repo, legacy = world
    state = storage.state("research-landscape")
    state.mkdir(parents=True)
    paper = {
        "id": "pubmed:39000001",
        "title": "Reviewed paper",
        "url": "https://pubmed.ncbi.nlm.nih.gov/39000001/",
        "source": "PubMed",
        "date": "2026-11-30",
        "axis": "healthcare_onco_ai",
        "text": "abstract",
        "authors": ["A"],
        "item_type": "paper",
        "reviewed": True,
        "run_date": "2026-12-01",
    }
    (state / "candidates.json").write_text(json.dumps([paper]))
    (state / "seen.json").write_text(json.dumps(["pubmed:39000001", "s2:" + "A" * 40]))
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "apply", storage) == 0, statuses(steps)

    from lab_publications import PublicationStore
    from research_landscape.state import LandscapeState

    with PublicationStore(storage.database("publications")) as p:
        found = p.resolve("pmid:39000001")
        assert found is not None and found.title == "Reviewed paper"
    with LandscapeState(state / "landscape.sqlite") as s:
        candidate = {c.item_id: c for c in s.candidates()}[found.id]
        assert candidate.reviewed and candidate.product == "publications"
        assert {"pmid:39000001", "s2:" + "a" * 40} <= s.seen()
    assert migrate.run(migrate.plan(storage, repo, legacy), "finalize", storage) == 0
    assert not (state / "candidates.json").exists()
    assert (state / "landscape.sqlite").exists()


def test_finalize_keeps_radar_folder_with_unexpected_files(world) -> None:
    storage, repo, legacy = world
    migrate.run(migrate.plan(storage, repo, legacy), "apply", storage)
    (repo / "projects/research-radar/.env").write_text("KEY=x\n")
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "finalize", storage) == 1
    assert (repo / "projects/research-radar/.env").exists()
    assert not (repo / "projects/research-radar/store/candidates.json").exists()


def test_secret_moves_across_filesystems_keeping_its_mode(world, monkeypatch) -> None:
    import errno
    import os

    storage, repo, legacy = world

    def cross_device(*_: object) -> None:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(os, "rename", cross_device)
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "apply", storage) == 0, statuses(steps)
    secret = storage.root / "secrets/research-landscape.env"
    assert secret.stat().st_mode & 0o777 == 0o640
    assert not (repo / "projects/biotech-landscape/.env").exists()


def test_a_failing_step_does_not_stop_the_others(world) -> None:
    storage, repo, legacy = world
    (storage.root / "raw/bio-rl/manifest.json").unlink()
    steps = migrate.plan(storage, repo, legacy)
    assert migrate.run(steps, "apply", storage) == 1
    status = statuses(steps)
    assert status["bio-rl raw medmcqa"].startswith("failed: FileNotFoundError")
    assert status["causal simulation outputs"] == "verified"
