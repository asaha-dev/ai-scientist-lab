# Shared data

Run from the monorepo root: `uv sync --all-packages`, then `uv run python -c 'from lab_storage import LocalStorage; LocalStorage().initialize()'`. Run tests with `uv run --all-packages pytest -q`.

`LAB_DATA_ROOT` sets the data root; set it to an absolute path outside the repository (the fallback is the Git-ignored `data/` at the repository root). The layout is organised by data product:

| Path | Holds |
| --- | --- |
| `raw/{source}/{release}/` | source files as published, with checksums in the registry |
| `processed/{product}/` | normalised records; knowledge-graph sources keep `processed/{source}/{release}/` |
| `databases/{product}.sqlite` | queryable products such as `publications` and `technology-releases` |
| `indexes/{product}/` | derived query representations, such as publication embeddings |
| `graphs/`, `models/`, `checkpoints/` | graph exports, model weights and training checkpoints |
| `results/{experiment-or-application}/` | outputs of an experiment or application |
| `state/{application}/` | application state, such as review history and fetch watermarks |
| `backups/` | SQLite backups and migration snapshots |
| `secrets/` | local credentials (mode 700); read by applications through environment variables, never by shared packages |

Dataset manifests are JSON in `datasets/registry.json`. Add verified HTTPS URLs, versions, filenames, licences and SHA-256 values before downloading. `scripts/fetch_sources.py <id>...` fetches registered files into the shared root and verifies them; for a source that publishes no checksum, `--pin` records the observed size and SHA-256 on first acquisition, after its release and terms have been checked. Downloads reuse checksum-matching files and reject corrupt files. Concurrent downloads may duplicate network transfer; no distributed locking is provided.

SQLite products are backed up with the SQLite backup API (`lab_storage.backup_sqlite`, `PublicationStore.backup`), which is safe while a writer is open. `scripts/migrate_data.py` moved earlier project-local data into this layout: it runs as a dry run by default, `--apply` backs up, copies and verifies, and `--finalize` re-verifies before removing originals. A destination that exists with different content stops the run.

Local storage is implemented; cloud adapters are not.
