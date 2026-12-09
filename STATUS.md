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
| standalone `biotech-landscape` repo (7 commits, 2 previously unpushed) | `projects/biotech-landscape/` | `git subtree add`, history preserved; root workspace member |
| `projects/biopharma-landscape` (from the refactor) | retired into `projects/biotech-landscape` | removed; its OpenAlex fetch is covered by biotech-landscape's sources and its one-page Streamlit paper search was dropped (in Git history). Its 25-paper `biopharma.db` was not carried over; a backup is kept outside the repo. |

The root workspace (Python 3.12, pinned in `.python-version`) holds the shared packages and `projects/biotech-landscape`. `experiments/bio-rl` and `projects/research-radar` are excluded because they need their own dependency sets (bio-rl will add training libraries).

## Fixes made during reconciliation

- `lab_datasets.tcga.read_counts` parsed tab-separated STAR count files as CSV, failing `tests/test_tcga.py` and CI. Now reads with `delimiter="\t"`.
- Ruff import ordering in three test files.
- Stale paths in `experiments/bio-rl/notes/setup.md` and one tokenization notebook output.

## Unresolved

- biotech-landscape's curated YAML (`data/curated/`) and `tests/test_curated_data.py` are copied in but not yet committed (step 7, work in progress, awaiting review).
- biotech-landscape's CLI is a placeholder. When built, it should open `PaperStore` at `LocalStorage().path("databases/biotech-landscape.db")` so the store lives in the shared data root.
- The local staged edit to `projects/biopharma-landscape/plan.md` on `main` (removing one date line) conflicts with the refactor's deletion of that file. The plan now lives in the private planning repository, so the edit is dropped.
- `experiments/bio-rl` keeps its raw data in its own Git-ignored `data/raw`; move it to the shared `data/` root via `lab_storage` when convenient.
- Explorer loads Cytoscape from a CDN, so it needs network access.

## Verification (2026-12-09, local, Python 3.12)

| Check | Result |
| --- | --- |
| `uv sync --all-packages` | ok |
| `LocalStorage().initialize()` | ok |
| `uv run --all-packages pytest tests projects/biotech-landscape/tests` | 206 passed (13 + 193) |
| `uv run ruff check packages tests projects/biotech-landscape` | clean |
| `mypy src/` in `projects/biotech-landscape` (strict) | clean |
| `experiments/bio-rl`: `uv run pytest`, `uv run ruff check .` | 2 passed, clean |
| `scripts/data_catalog.py --priority P0` | lists 13 datasets |
| explorer `index.html` and `demo.json` served over HTTP | 200; not rendered in a browser |
| `causal-treatment-effects` `generate_patients` | runs |
| `research-radar` imports (its existing environment) | ok; no live fetch run |

Not yet verified: Neo4j via `infra/local/compose.yaml` (Docker not installed in this WSL environment), schema loading, the explorer in a browser, the research-radar Streamlit app, notebooks, GitHub Actions on the new commits.

## Dataset readiness

All catalog entries are at D0 (identified). None of SIGNOR, OmniPath, CIViC or HGNC has releases, terms or checksums verified yet.

## Next task

Push the integration branch (once approved), confirm CI passes, then merge PR #1. After that: install Docker in WSL2 and verify Neo4j and the schema, then move SIGNOR, OmniPath, CIViC and HGNC from D0 to D2.
