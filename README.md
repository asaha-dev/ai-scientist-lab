# AI Scientist Lab

A research monorepo for exploring AI systems, foundation models and computational biology through reproducible experiments and scientific applications.

## Goals

- Understand model architectures, training, inference and evaluation through implementation.
- Explore knowledge representation, retrieval, biological modeling and scientific reasoning.
- Build reusable data and compute infrastructure for reproducible research.
- Keep scientific implementations portable across local machines and cloud environments.

## Structure

| Directory | Purpose |
| --- | --- |
| [experiments/](experiments/) | Self-contained model and algorithm experiments |
| [projects/](projects/) | Integrated scientific applications |
| [packages/](packages/) | Shared Python libraries |
| [datasets/](datasets/) | Dataset manifests and provenance |
| [infra/](infra/) | Portable infrastructure definitions |
| [configs/](configs/) | Environment configuration examples |
| [docs/](docs/) | Architecture and engineering conventions |

## Design principles

Local-first, cloud-ready. Keep datasets, weights and checkpoints outside Git; identify them by version and checksum. Separate scientific logic from storage, model serving and compute through explicit interfaces. Use independently reproducible environments when dependencies conflict. Prefer open tools and appropriately licensed data.

## Development

Use Python, uv, Ruff and pytest. Windows development can use WSL2. See each experiment or project for its dependencies and execution instructions.
