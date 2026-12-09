# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Branch

- Remote: `refactor/research-monorepo` (PR #1, open, not merged) is at `83b8c9a`, which contains the consolidation below. `main` is unchanged at `e949172`.
- Local: `integration/local-reconcile` = `83b8c9a` plus local, unpushed commits with the engineering fixes listed under "Since the last push".
- Before PR #1 is merged, the owner is reviewing the branch's public history for confidentiality; do not push or merge until that review is approved.

## Consolidated layout

| Source | Destination | How |
| --- | --- | --- |
| December refactor (PR #1) | whole tree | branch base |
| standalone `bio-rl` repo | `experiments/bio-rl/` | `git subtree add`, history kept; own uv env and lock |
| standalone `research-radar` | `projects/research-radar/` | copied (no prior history); own uv env and lock |
| untracked causal simulation on `main` | `experiments/causal-treatment-effects/` | copied |
| standalone `biotech-landscape` repo | `projects/biotech-landscape/` | `git subtree add`, history kept; root workspace member |
| `projects/biopharma-landscape` | retired into `projects/biotech-landscape` | removed; its Streamlit paper search was dropped |

The root workspace (Python 3.12, `.python-version`) holds the shared packages and `projects/biotech-landscape`. `experiments/bio-rl` and `projects/research-radar` keep their own `pyproject.toml` and `uv.lock`.

## Since the last push (committed locally, not pushed)

- CI: `NEO4J_PASSWORD` set at job level (run #15 failed the Cypher step because Compose could not interpolate it); root sync uses `--locked`; biotech-landscape added to lint; bio-rl (pytest, ruff, mypy) and research-radar (pytest, ruff) run in their own locked environments.
- bio-rl data now lives in the shared root through `lab_storage` (`raw/bio-rl`, `processed/bio-rl`, `results/bio-rl`, `checkpoints/bio-rl`). Existing downloads were copied, not re-fetched, and match the manifest checksums. The downloader skips any source whose files already match the manifest.
- MedMCQA, MedQA-USMLE-4-options and PubMedQA registered in `datasets/catalog.json` (D2), `datasets/registry.json` (pinned revision, licence, per-file sha256) and `project-dependencies.json` (`bio-rl`); a test checks registry entries against the catalog.
- `lab_storage` ships a `py.typed` marker.
- research-radar: `pyproject.toml` + `uv.lock` replace `requirements.txt`; pipeline tests added; lint fixed; the PubMed contact address is read only from `PUBMED_EMAIL`.
- Root `LICENSE` (MIT); README rewritten for the consolidated repo; `.gitignore` extended to logs, SQLite files and Parquet anywhere.

## Unresolved

- biotech-landscape's curated company YAML and its test stay uncommitted until their content review is approved (locally excluded from staging). Before any page is published, records with `status: memory` must be re-verified or left out.
- biotech-landscape's CLI is a placeholder. When built, it should open `PaperStore` at `LocalStorage().path("databases/biotech-landscape.db")`.
- The clinical-knowledge-graph explorer loads Cytoscape from a CDN, so it needs network access.

## Verification (2026-12-09, local, Python 3.12)

| Check | Result |
| --- | --- |
| `uv sync --all-packages --locked` | ok |
| `LocalStorage().initialize()` | ok |
| root `pytest tests` | 14 passed |
| `pytest projects/biotech-landscape/tests` | 192 passed without the uncommitted curated-data test (193 with it) |
| `ruff check packages tests projects/biotech-landscape` | clean |
| `experiments/bio-rl`: `uv sync --locked`, pytest, ruff, mypy | 5 passed, clean, clean |
| `projects/research-radar`: `uv sync --locked`, pytest, ruff | 4 passed, clean |
| bio-rl data in `data/raw/bio-rl` against manifest | all files match sha256 |
| `scripts/data_catalog.py --project bio-rl` | 3 datasets at D2 |
| GitHub Actions run #15 on `83b8c9a` | sync, tests, lint and Docker start passed; Neo4j Cypher step failed (fixed locally, not yet run) |

Not yet verified: the Neo4j steps after the fix (Docker is not installed locally; needs a CI run), schema loading, the explorer in a browser, the Streamlit app, notebooks.

## Dataset readiness

| Dataset | Readiness | Basis |
| --- | --- | --- |
| MedMCQA, MedQA-USMLE-4-options, PubMedQA (labelled) | D2 | pinned Hub revision, licence from the dataset card, files checksummed |
| All other catalog entries | D0 | identified only; SIGNOR, OmniPath, CIViC and HGNC releases, terms and checksums not yet verified |

## Next task

After the confidentiality review is approved: commit and push the fixes, confirm CI is green including Neo4j, then merge PR #1. Then install Docker in WSL2, verify Neo4j and schema loading, and move SIGNOR, OmniPath, CIViC and HGNC from D0 to D2.
