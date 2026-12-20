# AI Scientist Lab

My research and experiments in AI, computational biology and scientific discovery.

I'm interested in how foundation models, knowledge graphs, causal inference and agents can help us understand biological mechanisms. I use this lab to work through methods, reproduce results from the literature and explore new research questions.

## Architecture

I keep experiments in a monorepo so they can share data and libraries while retaining independent environments where needed.

- `experiments/` — notebooks, simulations and model experiments.
- `projects/` — larger research implementations.
- `packages/` — shared data acquisition, storage and biomedical identifier utilities.
- `datasets/` — dataset sources, versions, licences and checksums.
- `infra/` — infrastructure configuration.

Raw and processed data, graphs, embeddings, checkpoints and results live outside Git. `LAB_DATA_ROOT` controls the shared data location. I develop locally before moving experiments to larger compute environments.

## Development

Python, uv, Ruff and pytest. GitHub Actions runs automated validation. Individual experiment READMEs document methods, commands and results.

Research notes: [arpitasaha.dev](https://arpitasaha.dev)

## Licence

[MIT](LICENSE). Third-party datasets and models retain their respective licences.
