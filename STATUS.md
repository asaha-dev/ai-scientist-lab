# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Branch

- `main`: PR #1 (the consolidation and the fixes below) was merged on 2026-12-09 as `de8561c`, with a merge commit so the imported histories are kept. CI on `main` is green.
- Work on feature branches; merge to `main` only with the owner's approval.
- `kg-04-05-neo4j-datasets` (2026-12-09, uncommitted at time of writing): KG-04 Neo4j validation and KG-05 source acquisition. Not merged.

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

## KG-04 / KG-05 (branch `kg-04-05-neo4j-datasets`)

- Graph loading moved into `lab_biomedical.graph` (injected driver, bounded batches); `load_graph.py` uses it. `upsert.cypher` now stores source, release and record id on each assertion and names/releases on `Source` nodes; two indexes added to `schema.cypher`.
- New queries: `neighbourhood.cypher` (upstream/downstream with sign and source record), `conflicts.cypher` (opposite signs for the same ordered pair), `export.cypher` (canonical rows restricted to listed `name:release` sources).
- `tests/integration/test_neo4j_graph.py` (marker `neo4j`, runs only with `NEO4J_URI` and `NEO4J_PASSWORD`): schema constraints, one subject/object/source per assertion, duplicate rows merged, idempotent reload, neighbourhood, conflicts, export round trip. Fixture nodes are namespaced and cleanup touches only them. Against the original `upsert.cypher` two of the six fail, so the tests detect the lost provenance. CI runs them after the Compose connectivity check; ruff now also covers `scripts` and the knowledge-graph project.
- `lab_datasets.fetch_file` (injected opener, atomic write, reuse of existing files, sha256 verification or first-acquisition pinning); `download()` keeps its behaviour. `scripts/fetch_sources.py` fetches registry files and pins checksums with `--pin`.
- HGNC, SIGNOR, CIViC and OmniPath pinned in `datasets/registry.json` (URL, bytes, sha256, licence basis, citation, redistribution) and moved to D2.
- `validate_sources.py` runs each release through its existing adapter; findings below.

## Unresolved

- biotech-landscape's curated data was reviewed and committed. Ten records not yet backed by a source (one deal, one compute cluster, six clinical assets, two regulatory events) are held back locally until each is sourced; `assets.yaml` is empty until then. Six single-source deals and three profile points remain marked unverified.
- biotech-landscape's CLI is a placeholder. When built, it should open `PaperStore` at `LocalStorage().path("databases/biotech-landscape.db")`.
- The clinical-knowledge-graph explorer loads Cytoscape from a CDN, so it needs network access.
- Adapter failures on real releases (KG-06): SIGNOR stops on its first record (`ChEBI` + `CHEBI:17747` makes a doubled namespace); CIViC stops after 3,436 of 5,030 items (Functional evidence has no disease; 310 items lack a DOID); OmniPath turns 53,646 `COMPLEX:` endpoints into `UniProt:COMPLEX:` without error. HGNC parses cleanly.
- OmniPath has no licence of its own and integrates non-commercial resources; `license=commercial` and `license=academic` returned identical files. Local use only until per-resource licences are filtered.
- Docker is not installed in WSL (`sudo` needs the owner's password). Neo4j was validated with the Neo4j 5.26.23 Community tarball and Temurin JDK 21 in a temporary directory, not with `infra/local/compose.yaml`; CI covers the Compose path.
- `export_signor.py` duplicates `export_assertions.py signor`. The CIViC raw adapter emits `clinical_evidence` while `clinical_evidence.cypher` expects the interchange adapter's `BIOMARKER`. `export_explorer.py` sets neither `kind` nor `evidence_type`, which the explorer's styling and filters expect. `lab_datasets.load_registry` reads a flat schema that `datasets/registry.json` does not use.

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

Not yet verified: the explorer in a browser, the Streamlit app, notebooks.

### 2026-12-09, branch `kg-04-05-neo4j-datasets`

| Check | Result |
| --- | --- |
| `uv lock --check`, `uv sync --all-packages --locked` | ok, lock unchanged |
| root `pytest tests` with local Neo4j 5.26.23 | 24 passed (6 Neo4j integration) |
| root and biotech-landscape `pytest`, no Neo4j | 211 passed, 1 skipped (integration module) |
| `ruff check packages tests scripts projects/biotech-landscape projects/clinical-knowledge-graph` | clean |
| integration tests against the original `upsert.cypher` | 2 of 6 fail, as intended |
| `fetch_sources.py hgnc signor civic omnipath`, second run | all files reused and checksum-verified |
| HGNC file md5 against the GCS object hash | match |
| HGNC 2026-10-06 export and load into Neo4j, twice | 20,377 assertions, 40,539 entities, unchanged on reload |
| GitHub Actions on this branch | not run (branch not pushed) |

## Dataset readiness

| Dataset | Readiness | Basis |
| --- | --- | --- |
| MedMCQA, MedQA-USMLE-4-options, PubMedQA (labelled) | D2 | pinned Hub revision, licence from the dataset card, files checksummed |
| HGNC quarterly 2026-10-06 | D2 | CC0; parses with existing adapter (D3 needs the quality report) |
| SIGNOR Oct2026 | D2 | CC BY 4.0; adapter fails on chemical identifiers |
| CIViC 01-Dec-2026 (5 TSVs) | D2 | CC0; adapter stops on evidence without a disease |
| OmniPath web service 2026-12-09 | D2 | per-resource licences, local only; complex identifiers mislabelled |
| All other catalog entries | D0 | identified only |

## Next task

KG-06: fix the SIGNOR, CIViC and OmniPath adapters against the recorded failures, write a data-quality report per source (unmapped and ambiguous identifiers, parse errors, unsupported relationship types, species/tissue context), and move sources that pass to D3. Separately, install Docker in WSL and run the integration tests through `infra/local/compose.yaml`.
