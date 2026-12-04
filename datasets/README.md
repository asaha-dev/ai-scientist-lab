# Dataset registry

Track source URLs, releases, licenses, checksums and preprocessing metadata here. Store dataset contents outside Git.

All experiments share the repository-root `data/` directory (Git ignored). Use `raw/`, `processed/`, `indexes/`, `models/`, `checkpoints/`, `graphs/`, `results/` and `backups/` under it. Resolve paths relative to the repository root, with optional `LAB_DATA_ROOT` override. Do not duplicate downloads per experiment.
