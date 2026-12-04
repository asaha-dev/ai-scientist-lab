#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo 'Install uv first'; exit 1; }
command -v docker >/dev/null || { echo 'Install Docker Compose first'; exit 1; }
uv sync --all-packages
uv run python -c 'from lab_storage import LocalStorage; LocalStorage().initialize()'
uv run --all-packages pytest tests projects/biopharma-landscape/tests
