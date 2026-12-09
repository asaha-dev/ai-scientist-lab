# Engineering conventions

Use uv, typed Python, Ruff and pytest. Keep functions small and dependencies explicit. Prefer dependency injection at storage, model and compute boundaries. Never commit secrets, private research plans, restricted data or large generated artifacts. Preserve experiment reproducibility and document execution commands. Do not provision paid infrastructure without explicit approval.

Read [STATUS.md](STATUS.md) before starting work and update it when you finish. Shared packages and `projects/biotech-landscape` form the root uv workspace (Python 3.12); experiments or projects with conflicting dependencies (currently `experiments/bio-rl` and `projects/research-radar`) are excluded from it and keep their own environments.
