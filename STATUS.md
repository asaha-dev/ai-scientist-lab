# Status

Working state for resuming development. Research plans live in a separate private repository, not here.

## Branch

- `main`: PR #1 (the consolidation and the fixes below) was merged on 2026-12-09 as `de8561c`, with a merge commit so the imported histories are kept. CI on `main` is green.
- Work on feature branches; merge to `main` only with the owner's approval.
- `kg-04-05-neo4j-datasets` (2026-12-09, `2390647`, pushed; CI run 48367248442 green including the Compose Neo4j integration tests): KG-04 and KG-05. Not merged.
- `kg-06-normalisation` (stacked on the branch above, uncommitted at time of writing): KG-06 for HGNC and SIGNOR.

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

## KG-06 progress (branch `kg-06-normalisation`)

- `Assertion` gains `attributes`: normalised, queryable qualifiers stored as node properties (`SET a += row.attributes`), while `context` keeps the original record. Assertion ids hash attributes too, so all assertion ids changed; reload with `--replace`.
- `Reject` records and `rejects.jsonl`: an adapter given a rejects list counts unrepresentable rows instead of aborting (strict mode still raises).
- `EntityRecord` and `upsert_entities.cypher`: labels, kinds, synonyms and cross-references as entity properties, never used to merge. HGNC supplies gene symbols; SIGNOR supplies endpoint labels and types.
- `load_graph.py --replace` deletes a release's assertions before reloading (found when a re-normalised HGNC export doubled the release to 40,754 assertions); `--entities` loads entity attributes.
- `export.cypher` returns node properties and `lab_biomedical.graph.export_rows` rebuilds canonical rows, attributes included.
- SIGNOR adapter rewritten: namespaces per source database (UniProt, CHEBI, PubChem.compound, SIGNOR, RNAcentral, DrugBank), complexes/families/phenotypes kept as SIGNOR entities (not expanded to members), species/BTO/mechanism/residue/directness/PubMed as attributes, `evidence_class = molecular_mechanistic`.
- `lab_biomedical.quality.profile_assertions` and `quality_report.py` write per-source reports to `data/results/clinical-knowledge-graph/quality/`.

## Explorer (branch `kg-09-egfr-explorer`, stacked on `kg-06-normalisation`)

- `lab_biomedical.subgraph`: neighbourhood selection by identifier (optional species filter that keeps unrecorded species) and conflicting-pair detection.
- `export_explorer.py` rewritten: reads processed releases, refuses any release not pinned with redistribution permitted (OmniPath is refused), embeds licence and citation, adds labels, kinds, sign, context attributes and conflict flags.
- Explorer page: colour by entity kind and sign, dashed conflicting pairs, filters for source, relationship, sign, species and conflicts, details with PubMed/UniProt/HGNC/ChEBI links built from validated ids, source attribution. `?data=` takes a same-origin relative path; `explorer/local` is a Git-ignored symlink to the export folder.
- Checked with jsdom and headless Cytoscape 3.30.4 against the real EGFR export (load, every filter, details links, text-only rendering of hostile input); not yet viewed in a real browser.

## CIViC clinical layer (uncommitted, on `kg-09-egfr-explorer` alongside the explorer work)

- `lab_biomedical.civic` rewritten: each accepted evidence item is a node with HAS_PROFILE, IN_DISEASE and WITH_THERAPY assertions carrying type, direction, significance, level and citation (`evidence_class = clinical`, unsigned); profile -HAS_VARIANT-> variant (role component/excluded, profile logic read from names with AND, OR, NOT and brackets) -VARIANT_OF-> HGNC gene via Entrez cross-references; fusions -FUSION_PARTNER-> partner genes. Pure functions over read rows; rejects counted.
- `fetch_civic_therapies.py`: dated GraphQL snapshot of accepted evidence therapies (5,061 items, `raw/civic/api-2026-12-19/evidence-therapies.json`, pinned in the registry with a `retrieval` field; `fetch_sources.py` verifies such files instead of downloading them). Joined to the release by evidence id; therapy names are compared by comma-split pieces because three names contain commas.
- `queries/clinical_projection.cypher` and `lab_biomedical.subgraph.clinical_layer`: evidence -> profile -> therapy projection under an explicit rule; combinations flagged, excluded variants not followed.
- Explorer: `--clinical` adds EGFR's CIViC layer (variants, profiles, 210 projected edges); Layer filter; clinical colours; CIViC evidence links; species filter applies to molecular records only; rings by hop distance from the focus.
- `quality_report.py civic` adds a CIViC profile (evidence types and levels, disease and therapy coverage, compound profiles, gene mapping, sensitivity/resistance conflicts, EGFR subset).

## Unresolved

- biotech-landscape's curated data was reviewed and committed. Ten records not yet backed by a source (one deal, one compute cluster, six clinical assets, two regulatory events) are held back locally until each is sourced; `assets.yaml` is empty until then. Six single-source deals and three profile points remain marked unverified.
- biotech-landscape's CLI is a placeholder. When built, it should open `PaperStore` at `LocalStorage().path("databases/biotech-landscape.db")`.
- The clinical-knowledge-graph explorer loads Cytoscape from a CDN, so it needs network access. Its layout has only been checked headlessly.
- Remaining adapter failure (KG-06): OmniPath turns 53,646 `COMPLEX:` endpoints into `UniProt:COMPLEX:` without error. SIGNOR is fixed: 16 of 43,727 records rejected (10 PubChem substance ids filed under ChEBI, 6 with an empty required field).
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
| GitHub Actions on `kg-04-05-neo4j-datasets` | run 48367248442 green, including Neo4j integration tests on the Compose service |

### 2026-12-09, branch `kg-06-normalisation`

| Check | Result |
| --- | --- |
| root and biotech-landscape `pytest` with local Neo4j | 232 passed (8 Neo4j integration) |
| `ruff check packages tests scripts projects/biotech-landscape projects/clinical-knowledge-graph` | clean |
| HGNC quality report | 45,233 approved loci, 20,377 links, 0 malformed accessions, 71 accessions shared by several genes, 1,012 non-coding loci with UniProt ids, 0 rejects |
| SIGNOR export and quality report | 43,711 assertions, 16 rejects, 263 pairs with opposite signs, 60 of 8,290 proteins without an HGNC gene, 308 EGFR assertions |
| Neo4j load of HGNC and SIGNOR with `--replace`, then plain reload | 20,377 + 43,711 assertions, unchanged on reload |
| EGFR neighbourhood query | 322 rows (165 upstream, 156 downstream SIGNOR; 1 HGNC) |

### 2026-12-19, CIViC layer and explorer (local Neo4j 5.26.23 tarball)

| Check | Result |
| --- | --- |
| root and biotech-landscape `pytest` with local Neo4j | 243 passed (9 Neo4j integration, incl. the clinical projection) |
| `ruff check packages tests scripts projects/biotech-landscape projects/clinical-knowledge-graph` | clean |
| CIViC API snapshot against the 01-Dec-2026 release | all 5,030 release items present; interaction types agree; 3 names contain commas; 1 item (EID8811) changed after release |
| CIViC export | 18,353 assertions, 1 reject; 1,776/1,776 gene variants and 464/464 fusion partners mapped to HGNC; 3 excluded-variant links |
| CIViC quality report | 5,030 evidence items, 447 therapies (365 with NCIt), 11 sensitivity/resistance conflicts (3 EGFR), 270 EGFR evidence items via variants |
| Neo4j load of HGNC, SIGNOR, CIViC with `--replace`, then plain CIViC reload | 20,377 + 43,711 + 18,353 assertions, unchanged on reload |
| Clinical projection, level A–B predictive | 946 edges across CIViC; 90 for EGFR's 106 profiles |
| Explorer export (SIGNOR + HGNC + CIViC, EGFR) | 454 unique nodes, 806 edges, no dangling endpoints |
| jsdom + headless Cytoscape on lab and blog explorer pages | layer, species, relation and conflict counts match the export; CIViC links; gene ← variant ← profile chain |
| Explorer viewed in a browser by the owner | molecular layer checked; clinical layer not yet viewed |

## Dataset readiness

| Dataset | Readiness | Basis |
| --- | --- | --- |
| MedMCQA, MedQA-USMLE-4-options, PubMedQA (labelled) | D2 | pinned Hub revision, licence from the dataset card, files checksummed |
| HGNC quarterly 2026-10-06 | D3 | CC0; normalised, quality report, loaded |
| SIGNOR Oct2026 | D3 | CC BY 4.0; normalised with 16 counted rejects, quality report, loaded |
| CIViC 01-Dec-2026 (5 TSVs) + API therapy snapshot 2026-12-19 | D3 | CC0; evidence-centred adapter, 1 counted reject, quality report, loaded |
| OmniPath web service 2026-12-09 | D2 | per-resource licences, local only; complex identifiers mislabelled |
| All other catalog entries | D0 | identified only |

## Next task

View the clinical layer in the browser; commit the explorer and CIViC work as two commits; extend the EGFR post with the clinical layer before publishing. Then Then OmniPath (complex namespace, per-resource licence filter), and install Docker in WSL for the Compose path.
