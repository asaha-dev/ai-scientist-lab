# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Branch

- `main`: PR #1 (the consolidation and the fixes below) was merged on 2026-12-09 as `de8561c`, with a merge commit so the imported histories are kept. CI on `main` is green.
- Work on feature branches; merge to `main` only with the owner's approval.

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

## Fixes merged with PR #1

- CI: `NEO4J_PASSWORD` set at job level (run #15 failed the Cypher step because Compose could not interpolate it); root sync uses `--locked`; biotech-landscape added to lint; bio-rl (pytest, ruff, mypy) and research-radar (pytest, ruff) run in their own locked environments.
- bio-rl data now lives in the shared root through `lab_storage` (`raw/bio-rl`, `processed/bio-rl`, `results/bio-rl`, `checkpoints/bio-rl`). Existing downloads were copied, not re-fetched, and match the manifest checksums. The downloader skips any source whose files already match the manifest.
- MedMCQA, MedQA-USMLE-4-options and PubMedQA registered in `datasets/catalog.json` (D2), `datasets/registry.json` (pinned revision, licence, per-file sha256) and `project-dependencies.json` (`bio-rl`); a test checks registry entries against the catalog.
- `lab_storage` ships a `py.typed` marker.
- research-radar: `pyproject.toml` + `uv.lock` replace `requirements.txt`; pipeline tests added; lint fixed; the PubMed contact address is read only from `PUBMED_EMAIL`.
- Root `LICENSE` (MIT); README rewritten for the consolidated repo; `.gitignore` extended to logs, SQLite files and Parquet anywhere.

## Unresolved

- biotech-landscape's curated data was reviewed and committed. Ten records not yet backed by a source (one deal, one compute cluster, six clinical assets, two regulatory events) are held back locally until each is sourced; `assets.yaml` is empty until then. Six single-source deals and three profile points remain marked unverified.
- biotech-landscape's CLI is a placeholder. When built, it should open `PaperStore` at `LocalStorage().path("databases/biotech-landscape.db")`.
- The clinical-knowledge-graph explorer loads Cytoscape from a CDN, so it needs network access.

## Verification (2026-12-09, local, Python 3.12)

| Check | Result |
| --- | --- |
| `uv sync --all-packages --locked` | ok |
| `LocalStorage().initialize()` | ok |
| root `pytest tests` | 14 passed |
| `pytest projects/biotech-landscape/tests` | 193 passed, including the committed curated-data check |
| `ruff check packages tests projects/biotech-landscape` | clean |
| `experiments/bio-rl`: `uv sync --locked`, pytest, ruff, mypy | 5 passed, clean, clean |
| `projects/research-radar`: `uv sync --locked`, pytest, ruff | 4 passed, clean |
| bio-rl data in `data/raw/bio-rl` against manifest | all files match sha256 |
| `scripts/data_catalog.py --project bio-rl` | 3 datasets at D2 |
| GitHub Actions on PR #1 head and on `main` after merge | all steps passed, including Neo4j start and the Cypher connectivity check (run #15 had failed only the Cypher step) |

Not yet verified: Neo4j schema loading (Docker is not installed locally), the explorer in a browser, the Streamlit app, notebooks.

## Dataset readiness

| Dataset | Readiness | Basis |
| --- | --- | --- |
| MedMCQA, MedQA-USMLE-4-options, PubMedQA (labelled) | D2 | pinned Hub revision, licence from the dataset card, files checksummed |
| All other catalog entries | D0 | identified only; SIGNOR, OmniPath, CIViC and HGNC releases, terms and checksums not yet verified |

## Next task

Install Docker in WSL2, verify Neo4j and schema loading, and move SIGNOR, OmniPath, CIViC and HGNC from D0 to D2.
