# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Branch

- Integration branch: `integration/local-reconcile`, based on `refactor/research-monorepo` at `701d70a` (PR #1, unmerged).
- `main` is unchanged at `e949172`.

## Completed migrations (local integration branch only, not pushed)

| Source | Destination | How |
| --- | --- | --- |
| Remote December refactor (PR #1) | whole tree | branch base |
| standalone `bio-rl` repo (3 commits + pending mypy override) | `experiments/bio-rl/` | `git subtree add`, history preserved; own uv env and lock |
| standalone `research-radar` (never committed) | `projects/research-radar/` | copied; generated `store/*.json` Git-ignored |
| untracked `projects/causal-treatment-effects/` on `main` | `experiments/causal-treatment-effects/` | copied; generated `data/` Git-ignored |
| standalone `biotech-landscape` repo (7 commits, 2 previously unpushed) | `projects/biotech-landscape/` | `git subtree add`, history preserved; own env for now; to be merged with `biopharma-landscape` |
| `projects/biopharma-landscape/data/biopharma.db` | `data/databases/biopharma.db` | SQLite backup API; integrity ok, 25/25 papers; original kept |

`experiments/bio-rl` and `projects/research-radar` are excluded from the root uv workspace because they need their own dependency sets (bio-rl requires Python 3.12+ and will add training libraries).

## Fixes made during reconciliation

- `lab_datasets.tcga.read_counts` parsed tab-separated STAR count files as CSV, failing `tests/test_tcga.py` and CI. Now reads with `delimiter="\t"`.
- Ruff import ordering in three test files.
- Stale paths in `experiments/bio-rl/notes/setup.md` and one tokenization notebook output.

## Unresolved

- `projects/biotech-landscape` and `projects/biopharma-landscape` overlap; merge design pending. Its curated YAML (`data/curated/`) and `tests/test_curated_data.py` are copied in but not yet committed (work in progress).

- The local staged edit to `projects/biopharma-landscape/plan.md` on `main` (removing one date line) conflicts with the refactor's deletion of that file. The plan now lives in the private planning repository, so the edit is dropped.
- `experiments/bio-rl` keeps its raw data in its own Git-ignored `data/raw`; move it to the shared `data/` root via `lab_storage` when convenient.
- Explorer loads Cytoscape from a CDN, so it needs network access.

## Verification (2026-12-09, local, Python 3.12)

| Check | Result |
| --- | --- |
| `uv sync --all-packages` | ok |
| `LocalStorage().initialize()` | ok |
| `uv run --all-packages pytest tests projects/biopharma-landscape/tests` | 18 passed |
| `uv run ruff check packages tests` | clean |
| `experiments/bio-rl`: `uv run pytest`, `uv run ruff check .` | 2 passed, clean |
| `scripts/data_catalog.py --priority P0` | lists 13 datasets |
| biopharma DB via `DEFAULT_DB_PATH` | resolves to shared `data/databases/`, 25 rows |
| explorer `index.html` and `demo.json` served over HTTP | 200; not rendered in a browser |
| `causal-treatment-effects` `generate_patients` | runs |
| `research-radar` imports (its existing environment) | ok; no live fetch run |

Not yet verified: Neo4j via `infra/local/compose.yaml` (Docker not installed in this WSL environment), schema loading, the explorer in a browser, the Streamlit apps, notebooks, GitHub Actions on the new commits.

## Dataset readiness

All catalog entries are at D0 (identified). None of SIGNOR, OmniPath, CIViC or HGNC has releases, terms or checksums verified yet.

## Next task

Push the integration branch (once approved), confirm CI passes, then merge PR #1. After that: install Docker in WSL2 and verify Neo4j and the schema, then move SIGNOR, OmniPath, CIViC and HGNC from D0 to D2.
