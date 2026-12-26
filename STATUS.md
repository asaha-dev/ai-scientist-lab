# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Current state (2026-12-26)

- `main` is the only long-lived branch. Work on feature branches; merge to `main` only with the owner's approval. The branches named in the dated sections below were merged and deleted on 2026-12-26.
- Layout: `packages/` (shared data products), `projects/biomedical-knowledge-graph`, `projects/research-landscape`, `experiments/`, `infra/home-ai-lab`, `infra/local` (Neo4j), one root workspace and lock.
- The standalone `home-ai-lab` and `biotech-landscape` repositories are superseded by `infra/home-ai-lab/` and by `projects/research-landscape/` with `packages/`.
- Latest verification: "Consolidation validation (2026-12-26)" at the end of this file. Sections before it are dated records.

## Consolidated layout

| Source | Destination | How |
| --- | --- | --- |
| December refactor (PR #1) | whole tree | branch base |
| standalone `bio-rl` repo | `experiments/bio-rl/` | `git subtree add`, history kept; own uv env and lock |
| standalone `research-radar` | `projects/research-radar/` | copied (no prior history); own uv env and lock |
| untracked causal simulation on `main` | `experiments/causal-treatment-effects/` | copied |
| standalone `biotech-landscape` repo | `projects/biotech-landscape/` | `git subtree add`, history kept; root workspace member |
| `projects/biopharma-landscape` | retired into `projects/biotech-landscape` | removed; its Streamlit paper search was dropped |

This table records the original December consolidation. The current layout is described under "Data-centric refactor (2026-12-26)" below: one root workspace and lock, Research Landscape in `projects/research-landscape/`, Home AI Lab in `infra/home-ai-lab/`.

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

## KG-06 progress (branch `kg-06-normalisation`)

- `Assertion` gains `attributes`: normalised, queryable qualifiers stored as node properties (`SET a += row.attributes`), while `context` keeps the original record. Assertion ids hash attributes too, so all assertion ids changed; reload with `--replace`.
- `Reject` records and `rejects.jsonl`: an adapter given a rejects list counts unrepresentable rows instead of aborting (strict mode still raises).
- `EntityRecord` and `upsert_entities.cypher`: labels, kinds, synonyms and cross-references as entity properties, never used to merge. HGNC supplies gene symbols; SIGNOR supplies endpoint labels and types.
- `load_graph.py --replace` deletes a release's assertions before reloading (found when a re-normalised HGNC export doubled the release to 40,754 assertions); `--entities` loads entity attributes.
- `export.cypher` returns node properties and `lab_biomedical.graph.export_rows` rebuilds canonical rows, attributes included.
- SIGNOR adapter rewritten: namespaces per source database (UniProt, CHEBI, PubChem.compound, SIGNOR, RNAcentral, DrugBank), complexes/families/phenotypes kept as SIGNOR entities (not expanded to members), species/BTO/mechanism/residue/directness/PubMed as attributes, `evidence_class = molecular_mechanistic`.
- `lab_biomedical.quality.profile_assertions` and `quality_report.py` write per-source reports to `data/results/biomedical-knowledge-graph/quality/`.

## Explorer (branch `kg-09-egfr-explorer`, stacked on `kg-06-normalisation`)

- `lab_biomedical.subgraph`: neighbourhood selection by identifier (optional species filter that keeps unrecorded species) and conflicting-pair detection.
- `export_explorer.py` rewritten: reads processed releases, refuses any release not pinned with redistribution permitted (OmniPath is refused), embeds licence and citation, adds labels, kinds, sign, context attributes and conflict flags.
- Explorer page: colour by entity kind and sign, dashed conflicting pairs, filters for source, relationship, sign, species and conflicts, details with PubMed/UniProt/HGNC/ChEBI links built from validated ids, source attribution. `?data=` takes a same-origin relative path; `explorer/local` is a Git-ignored symlink to the export folder.
- Checked with jsdom and headless Cytoscape 3.30.4 against the real EGFR export (load, every filter, details links, text-only rendering of hostile input); not yet viewed in a real browser.

## CIViC clinical layer (merged to `main` 2026-12-24, `8a9b6e4`)

- `lab_biomedical.civic` rewritten: each accepted evidence item is a node with HAS_PROFILE, IN_DISEASE and WITH_THERAPY assertions carrying type, direction, significance, level and citation (`evidence_class = clinical`, unsigned); profile -HAS_VARIANT-> variant (role component/excluded, profile logic read from names with AND, OR, NOT and brackets) -VARIANT_OF-> HGNC gene via Entrez cross-references; fusions -FUSION_PARTNER-> partner genes. Pure functions over read rows; rejects counted.
- `fetch_civic_therapies.py`: dated GraphQL snapshot of accepted evidence therapies (5,061 items, `raw/civic/api-2026-12-19/evidence-therapies.json`, pinned in the registry with a `retrieval` field; `fetch_sources.py` verifies such files instead of downloading them). Joined to the release by evidence id; therapy names are compared by comma-split pieces because three names contain commas.
- `queries/clinical_projection.cypher` and `lab_biomedical.subgraph.clinical_layer`: evidence -> profile -> therapy projection under an explicit rule; combinations flagged, excluded variants not followed.
- Explorer: `--clinical` adds EGFR's CIViC layer (variants, profiles, 210 projected edges); Layer filter; clinical colours; CIViC evidence links; species filter applies to molecular records only; rings by hop distance from the focus.
- `quality_report.py civic` adds a CIViC profile (evidence types and levels, disease and therapy coverage, compound profiles, gene mapping, sensitivity/resistance conflicts, EGFR subset).

## Drug crosswalk (merged to `main` 2026-12-24, `8a9b6e4`)

- `fetch_drug_crosswalk.py`: dated snapshot (2026-12-24, 71,249 bytes, pinned with a `retrieval` field) of NCIt CHEBI_ID and FDA UNII properties for the 365 NCIt codes on CIViC therapies (NCI EVS API, CC BY 4.0, licence page checked 2026-12-24) and the Wikidata items carrying those UNIIs (CC0).
- `lab_biomedical.drug_crosswalk`: SAME_AS assertions from CIViC therapies to SIGNOR drugs; identifiers only, links only to exported entities, a therapy reaching two graph entities is rejected. Export: `export_assertions.py drug-crosswalk 2026-12-24 --civic ... --targets ...`.
- `queries/mechanism_to_clinic.cypher`: SIGNOR inhibition of a protein joined through SAME_AS to CIViC predictive evidence on the gene's profiles (excluded variants not followed).
- Explorer: `--crosswalk` draws a linked CIViC therapy and SIGNOR drug as one node ("Same drug in CIViC").
- `pyproject.toml`: `pythonpath = ["tests"]`, so the integration tests import the adapter fixtures when run on their own (previously they depended on the full suite importing them first).

## Unresolved

- Monitoring feeds return their full archives, so a first live run queues about 2,460 candidates, 1,615 of them releases on one axis. Whether to limit feed items to the 14-day window used for the other sources is a review-policy decision.
- Seven configured monitoring sources fail permanently and need new addresses or removal: the Anthropic, Shreyas Doshi, Hamel Husain and Julie Zhuo feeds and the OwkinScience GitHub organisation (404), and FierceBiotech and Ethan Evans (403 to automated clients).
- Six single-source deals remain marked unverified; `assets.yaml` stays empty until assets are sourced.
- OmniPath turns 53,646 `COMPLEX:` endpoints into `UniProt:COMPLEX:` without error, and has no licence of its own; it stays local until the adapter and a per-resource licence filter are done.
- Docker is not installed in the development WSL, so the Compose path runs only in CI. Local Neo4j validation uses the 5.26 Community tarball.
- The lab copy of the explorer loads Cytoscape from a CDN.
- `export_signor.py` duplicates `export_assertions.py signor`. The CIViC raw adapter emits `clinical_evidence` while `clinical_evidence.cypher` expects the interchange adapter's `BIOMARKER`. `lab_datasets.load_registry` reads a flat schema that `datasets/registry.json` does not use, and nothing calls it.
- `lab_datasets` outside `http.py` (the GDC and TCGA helpers) is not strictly typed.
- The LiteLLM version used by the gateway is not pinned.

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
| `ruff check packages tests scripts projects/biotech-landscape projects/biomedical-knowledge-graph` | clean |
| integration tests against the original `upsert.cypher` | 2 of 6 fail, as intended |
| `fetch_sources.py hgnc signor civic omnipath`, second run | all files reused and checksum-verified |
| HGNC file md5 against the GCS object hash | match |
| HGNC 2026-10-06 export and load into Neo4j, twice | 20,377 assertions, 40,539 entities, unchanged on reload |
| GitHub Actions on `kg-04-05-neo4j-datasets` | run 48367248442 green, including Neo4j integration tests on the Compose service |

### 2026-12-09, branch `kg-06-normalisation`

| Check | Result |
| --- | --- |
| root and biotech-landscape `pytest` with local Neo4j | 232 passed (8 Neo4j integration) |
| `ruff check packages tests scripts projects/biotech-landscape projects/biomedical-knowledge-graph` | clean |
| HGNC quality report | 45,233 approved loci, 20,377 links, 0 malformed accessions, 71 accessions shared by several genes, 1,012 non-coding loci with UniProt ids, 0 rejects |
| SIGNOR export and quality report | 43,711 assertions, 16 rejects, 263 pairs with opposite signs, 60 of 8,290 proteins without an HGNC gene, 308 EGFR assertions |
| Neo4j load of HGNC and SIGNOR with `--replace`, then plain reload | 20,377 + 43,711 assertions, unchanged on reload |
| EGFR neighbourhood query | 322 rows (165 upstream, 156 downstream SIGNOR; 1 HGNC) |

### 2026-12-19, CIViC layer and explorer (local Neo4j 5.26.23 tarball)

| Check | Result |
| --- | --- |
| root and biotech-landscape `pytest` with local Neo4j | 243 passed (9 Neo4j integration, incl. the clinical projection) |
| `ruff check packages tests scripts projects/biotech-landscape projects/biomedical-knowledge-graph` | clean |
| CIViC API snapshot against the 01-Dec-2026 release | all 5,030 release items present; interaction types agree; 3 names contain commas; 1 item (EID8811) changed after release |
| CIViC export | 18,353 assertions, 1 reject; 1,776/1,776 gene variants and 464/464 fusion partners mapped to HGNC; 3 excluded-variant links |
| CIViC quality report | 5,030 evidence items, 447 therapies (365 with NCIt), 11 sensitivity/resistance conflicts (3 EGFR), 270 EGFR evidence items via variants |
| Neo4j load of HGNC, SIGNOR, CIViC with `--replace`, then plain CIViC reload | 20,377 + 43,711 + 18,353 assertions, unchanged on reload |
| Clinical projection, level A–B predictive | 946 edges across CIViC; 90 for EGFR's 106 profiles |
| Explorer export (SIGNOR + HGNC + CIViC, EGFR) | 454 unique nodes, 806 edges, no dangling endpoints |
| jsdom + headless Cytoscape on lab and blog explorer pages | layer, species, relation and conflict counts match the export; CIViC links; gene ← variant ← profile chain |
| Explorer viewed in a browser by the owner | molecular layer checked; clinical layer not yet viewed |

### 2026-12-24, drug crosswalk (local Neo4j 5.26.23 tarball, reinstalled)

| Check | Result |
| --- | --- |
| `ruff check` (CI scope), `ruff format --check` on changed files | clean |
| root and biotech-landscape `pytest` with local Neo4j | 251 passed (10 Neo4j integration, incl. the mechanism-to-clinic join and its removal without SAME_AS) |
| same, no Neo4j | 241 passed, 1 skipped (integration module) |
| Crosswalk export | 146 SAME_AS of 365 NCIt-coded therapies, 0 rejects; 60 both routes (agreeing), 85 Wikidata only, 1 NCIt only; targets 127 ChEBI, 11 DrugBank, 8 PubChem |
| `fetch_sources.py hgnc signor civic drug-crosswalk` | 9 files verified against pinned sha256 |
| Neo4j load of all four with `--replace`, then integration tests | 160,859 nodes, 247,761 relationships (78,268 entities, 82,587 assertions, 4 sources); unchanged after reload and after the test run |
| `mechanism_to_clinic.cypher`, EGFR, levels A–B | 10 drug–significance groups over 69 evidence items (gefitinib, erlotinib, afatinib, lapatinib, cetuximab, panitumumab); identical to a plain-Python join over the JSONL |
| Explorer export with `--crosswalk` | 446 nodes (8 drugs shown once instead of twice), 806 edges, no dangling endpoints |
| Entity-graph shape (`graph_shape.py`, four processed releases, seed 0) | 53,329 of 78,268 entities linked; 72,001 entity pairs (717 self-link assertions apart); 5,484 pairs with several assertions; degree median 1, mean 2.7, p99 24, max 625 (DOID:14175); 11,996 components, largest 28,961; median shortest path 6, longest observed 20 (300 sources); 177 / 3,030 / 11,271 / 19,778 entities within 1–4 hops of EGFR; Neo4j store 174 MB |

## Published snapshots (2026-12-24)

- The two API snapshots are attached to the release [`kg-snapshots-2026-12-24`](https://github.com/asaha-dev/ai-lab/releases/tag/kg-snapshots-2026-12-24) (CIViC CC0; NCIt CC BY 4.0 with attribution, Wikidata CC0), and their registry entries carry the asset URLs.
- `fetch_sources.py` downloads a script-produced file when it has a published URL and verifies its sha256; a file with a `retrieval` field and no URL is still verified when present and otherwise names its script. A new snapshot still gets its own date and checksum.

| Check | Result |
| --- | --- |
| Release assets downloaded with `curl` | sha256 match the registry for both files |
| `fetch_sources.py drug-crosswalk` and `civic` into an empty `LAB_DATA_ROOT` | both snapshots downloaded and verified |
| `tests/test_fetch_sources.py` | 3 passed |

## Dataset readiness

| Dataset | Readiness | Basis |
| --- | --- | --- |
| MedMCQA, MedQA-USMLE-4-options, PubMedQA (labelled) | D2 | pinned Hub revision, licence from the dataset card, files checksummed |
| HGNC quarterly 2026-10-06 | D3 | CC0; normalised, quality report, loaded |
| SIGNOR Oct2026 | D3 | CC BY 4.0; normalised with 16 counted rejects, quality report, loaded |
| CIViC 01-Dec-2026 (5 TSVs) + API therapy snapshot 2026-12-19 | D3 | CC0; evidence-centred adapter, 1 counted reject, quality report, loaded |
| Drug crosswalk snapshot 2026-12-24 (NCIt + Wikidata) | D3 | CC BY 4.0 / CC0; identifier-only adapter, 0 rejects, loaded |
| OmniPath web service 2026-12-09 | D2 | per-resource licences, local only; complex identifiers mislabelled |
| All other catalog entries | D0 | identified only |

## Next task

KG-08 validation against a mechanism reference, then OmniPath (complex namespace, per-resource licence filter), and Docker in WSL for the Compose path.

## Home AI Lab import (2026-12-26)

- Imported the gateway, benchmarks and dashboard into `projects/home-ai-lab/` (since moved to `infra/home-ai-lab/`), preserving relative imports and existing external benchmark data paths. Source files remain in the original repository pending validation.
- Runtime validation pending: local provider connectivity, authenticated LiteLLM requests, routing, both benchmark runners and dashboard routes. No existing runtime validation is superseded. Do not remove the original checkout or data until these checks pass.

- Unified storage follow-up: benchmark runners and dashboard now resolve paths through `lab_storage`. Local data migration reported complete; runtime checks remain pending.

- Workspace consolidation: Bio-RL and Research Radar are now workspace members; aligned PyYAML constraints and root test discovery. Root lock regeneration and runtime validation pending on KP. Nested locks retained until successful resolution.

- Research Landscape: consolidated Biotech Landscape and Research Radar into one project and dependency declaration. Radar ingestion/review retained; shared persistence and source normalization pending. Regenerate root lock and validate locally.

- Radar namespace and shared state integration; narrowed inference exception handling. Local validation pending.

## Data-centric refactor (2026-12-26, branch `home-ai-lab-consolidation`)

Shared data products now have owning packages, and the applications consume them:

| Product | Owner | Storage (under `LAB_DATA_ROOT`) |
| --- | --- | --- |
| publications, publication embeddings | `lab_publications` | `databases/publications.sqlite`, `indexes/publications/` |
| technology releases | `lab_releases` | `databases/technology-releases.sqlite` |
| molecular entities, biological assertions, clinical evidence, knowledge graph | `lab_biomedical` | `processed/{source}/{release}/`, Neo4j |
| organisations, industry events | `lab_industry` | `packages/industry/data/` (curated, in Git) |
| medical QA (Bio-RL) | `bio_rl` | `raw/{dataset}/{revision}/`, `processed/medical-qa/` |

- `datasets/registry.json` gained `conventions` and `products` (owner, layer, storage, schema, releases or inputs, redistribution, consumers); a test checks every contract against the code and registry. Knowledge-graph releases keep `processed/{source}/{release}/` because published reproduction commands use those paths.
- `lab_datasets.http` is the one HTTP layer for sources (injected clients, timeouts, retry of 429/5xx honouring Retry-After up to 60 s, rate limits, transient vs permanent errors). Europe PMC and OpenAlex moved out of Research Landscape; the radar's arXiv, PubMed, Semantic Scholar, GitHub and RSS fetchers were rewritten as package adapters on it.
- Publications deduplicate on exact identifiers (DOI, PMID, PMCID, arXiv, OpenAlex, S2, Europe PMC); a record matching two publications is reported as a conflict and not merged. Each source record is kept with its raw payload.
- `biotech_landscape` is now `research_landscape`; the radar became `research_landscape.monitoring` with axes in `profiles.yaml` and review state in `state/research-landscape/landscape.sqlite`. The page build is still not implemented.
- `projects/research-radar` and `projects/biotech-landscape` were removed after migration. Home AI Lab moved to `infra/home-ai-lab/`. Bio-RL's duplicate Ruff, mypy and dev configuration was removed; there is one lock.
- CI runs `ruff check .`, `ruff format --check .`, strict mypy on the typed packages, pytest and the Neo4j integration tests.

Local data migration (`scripts/migrate_data.py`; inventories in `backups/migration-2026-12-26/`). After verification and a passing test run, the migration's backup copies and the pre-consolidation backups of 2026-12-09 were removed. Every file in them was first matched to a live copy, a commit in this repository, a pushed private repository or the migrated stores:

| Moved | Verification |
| --- | --- |
| `raw/bio-rl/{medmcqa,medqa_usmle4,pubmedqa_labeled}` → `raw/{id}/{revision}/` with per-release manifests | sha256 and Parquet row counts match the registry (182,822 / 6,150 / 4,183; 10,178 / 1,273; 1,000) |
| `results/clinical-knowledge-graph` → `results/biomedical-knowledge-graph` | 8 files, sha256 |
| `state/console.sqlite3` → `state/home-ai-lab/` | SQLite backup API; integrity ok; 3 rows |
| research-radar candidates (203) and seen ids (296) → technology-releases store and landscape state | every id, axis and review flag present; 173 legacy dates were stored truncated without a year and are left empty, with the original text kept in provenance |
| legacy OpenAlex paper store (25 rows, read from the 2026-12-09 backup, unchanged) → publications store | all 25 resolvable by OpenAlex id; 20 carry a DOI. Later deleted with the store (they belonged to the retired biopharma project); the next refresh starts an empty store |
| unreviewed page-import extractions → `raw/page-import/2026-12-09/` | 4 files, sha256; later deleted (unsourced, never committed) |
| causal simulation CSVs → `results/causal-treatment-effects/` | 2 files, sha256 |
| project `.env` → `secrets/research-landscape.env` | renamed without reading; mode unchanged |

A second `--apply` after `--finalize` reports every step done and changes nothing.

| Check (local, Python 3.12) | Result |
| --- | --- |
| `uv lock`, `uv sync --all-packages --locked` | 114 packages resolved; ok |
| `ruff check .`, `ruff format --check .` | clean (132 files) |
| strict mypy on storage, HTTP, publications, releases, industry, Research Landscape, Bio-RL | no issues in 37 files |
| `uv run --all-packages pytest -q` | 311 passed, 1 skipped (Neo4j module; no local Neo4j) |
| consumers against migrated data | Bio-RL manifests current for all three; `BiomedicalData().missing()` empty; `research-landscape validate`: 30 organisations, 45 deals |

An independent review of the branch found eight defects, all fixed with regression tests:

- **Monitoring:**
  - An item fetched by several axes now goes to the first axis whose keyword filter it passes. Previously it was dropped if the first axis's filter failed.
  - An item counts as seen if any identifier on any copy was seen before.
  - Axis queries are validated when the profiles load.
  - Malformed GitHub or RSS items are skipped one at a time.
- **HTTP:** non-transport errors from httpx, such as redirect loops, become permanent `SourceError`s, so one feed can no longer abort the run.
- **Migration:**
  - Only the verified radar files are removed, and a folder holding other files is kept.
  - The radar state under the data root is imported as well as the checkout copy.
  - Legacy paper seen ids (`pubmed:`, `arxiv:`, `s2:`) are translated to canonical identifiers.
  - The secret file is copied and then unlinked when it has to cross filesystems.
  - A step that fails is reported without stopping the remaining steps.

  None of these cases occurred in the local data: the radar held only RSS ids, and both stores are on the same filesystem. A rerun of `--apply` changed nothing.

Left open at the time, and completed in the validation below: local Neo4j integration tests, live API runs, the page build and typing for `lab_biomedical`.

## Repository rename (2026-12-26)

The repository was renamed from `ai-scientist-lab` to `ai-lab` (GitHub redirects the old URLs) and the private companion from `ai-scientist-private` to `ai-lab-private`. AI Scientist continues as an initiative within AI Lab. The workspace project is `ai-lab`; package and module names and the data root (`LAB_DATA_ROOT`, `~/ai-scientist-data`) are unchanged. After the rename: `uv sync --all-packages --locked`, Ruff, format check and strict mypy clean; 311 passed, 1 skipped (Neo4j); release assets download from the new URL and match their registry checksums.

## Consolidation validation (2026-12-26)

Changes made during validation:

- `research-landscape build` renders the self-contained HTML page.
- `lab_biomedical` passes strict mypy, ships `py.typed` and is checked in CI.
- The gateway command now uses `uvx`. The previous `uv run --no-project` picked up the workspace environment from inside the repository and failed on an OpenTelemetry import.
- `publications` reports a source outage as a message with exit code 1; `monitor` returns 1 when nothing at all was fetched (a feeds-only axis with 0 items previously counted as success).
- Offline tests for Home AI Lab, which had none.

| Check (local, Python 3.12.3, uv 0.13.7) | Result |
| --- | --- |
| `uv sync --all-packages --locked`, `uv lock --check`, `uv pip check` | ok, 114 packages resolved |
| `ruff check .`, `ruff format --check .` | clean |
| strict mypy, CI scope including `lab_biomedical` | no issues in 52 files |
| `pytest`, no Neo4j | 333 passed, 1 skipped (integration module) |
| Neo4j integration tests, disposable Neo4j 5.26.23 tarball | 10 passed |
| Registry files against pinned sha256 | 16 of 16 match; crosswalk snapshot also downloads into an empty root |
| Knowledge graph rebuilt from raw into a temporary root | all 11 processed files, 3 quality reports and the EGFR export byte-identical |
| Loaded graph | 160,859 nodes, 247,761 relationships, unchanged after reloading CIViC; every assertion has one subject, object and source |
| Queries | EGFR neighbourhood 322 rows; 263 opposite-sign pairs; 946 level A–B projected edges; mechanism to clinic: 6 drugs, 10 groups, 69 distinct evidence items |
| `graph_shape.py` | matches the 2026-12-24 figures |
| `publications` live (two organisations, temporary root) | 11 records into 10 publications; second run 0 new |
| `monitor` live (temporary root) | 7 of 7 axes; 2,499 new, 2,461 queued; second run 0 new; three Nature feeds returned 503 |
| `publications` with the network blocked | exit code 1, watermarks unchanged |
| Page | 30 organisations, 45 deals; no external assets; viewed in headless Edge |
| Explorer, both layers | renders in headless Edge |
| Home AI Lab live | gateway rejects unauthenticated calls and serves 5 models; router, both benchmark runners (5 cases each), embeddings, comparison across 4 chat models and all console pages work |
| Local data | 4 SQLite stores pass `integrity_check`; no broken links |
