# Shared data

Run from the monorepo root: `uv sync --all-packages`, then `uv run python -c 'from lab_storage import LocalStorage; LocalStorage().initialize()'`. Run tests with `uv run --all-packages pytest tests projects/biotech-landscape/tests`.

The default root is repository/data; LAB_DATA_ROOT can override it. Dataset manifests are JSON in datasets/registry.json. Add verified HTTPS URLs, versions, filenames, licenses and SHA-256 values before downloading. `scripts/fetch_sources.py <id>...` fetches registered files into the shared root and verifies them; for a source that publishes no checksum, `--pin` records the observed size and SHA-256 on first acquisition, after its release and terms have been checked. Downloads reuse checksum-matching files and reject corrupt files. Concurrent downloads may duplicate network transfer; no distributed locking is provided.

Project databases live under `data/databases/`, for example `biotech-landscape.db` for the landscape paper store. When moving an existing database there, stop any writer, back it up, copy only if the destination does not exist, and keep the original until the copy is verified. If SQLite WAL is active, use the SQLite backup API rather than copying live files.

Local storage is implemented; cloud adapters and config-file loading are not yet implemented.
