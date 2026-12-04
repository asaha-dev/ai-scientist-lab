# Shared data

Run from the monorepo root: `uv sync --all-packages`, then `uv run python -c 'from lab_storage import LocalStorage; LocalStorage().initialize()'`. Run tests with `uv run --all-packages pytest tests projects/biopharma-landscape/tests`.

The default root is repository/data; LAB_DATA_ROOT can override it. Dataset manifests are JSON in datasets/registry.json. Add verified HTTPS URLs, versions, filenames, licenses and SHA-256 values before downloading. The registry is intentionally empty until sources are verified. Downloads reuse checksum-matching files and reject corrupt files. Concurrent downloads may duplicate network transfer; no distributed locking is provided.

Existing biopharma database: stop the application, back up projects/biopharma-landscape/data/biopharma.db, then copy it to data/databases/biopharma.db only if the destination does not exist. Preserve the original until verified. If SQLite WAL is active, use SQLite backup rather than copying live files.

Local storage is implemented; cloud adapters and config-file loading are not yet implemented.
