# AI Lab

My AI research, engineering experiments and companion code for my technical articles, spanning machine learning systems, foundation models, agents, decision models and scientific AI.

AI Scientist is one research initiative within the lab: I'm interested in how foundation models, knowledge graphs, causal inference and agents can help us understand biological mechanisms. I use the lab to work through methods, reproduce results from the literature and explore new research questions.

## Architecture

I organise the lab around data products rather than projects. A shared package owns each product: how it is acquired, its schema, identifiers and provenance. Projects and experiments read the products through those packages, and keep only their own configuration, state and results.

```
 external sources ──► packages/  (adapters, schemas, normalisation, stores)
                        │
                        ▼
   LAB_DATA_ROOT   raw/{source}/            as published, checksummed
                   processed/{product}/     normalised records
                   databases/{product}.sqlite
                   indexes/{product}/  graphs/
                        │
                        ▼
   projects/, experiments/  ──►  results/{name}/  state/{name}/  checkpoints/
```

- `packages/` — shared data products and the HTTP, storage and identifier utilities they use.
- `projects/` — larger research implementations.
- `experiments/` — notebooks, simulations and model experiments.
- `datasets/` — the registry of sources, releases, licences, checksums and product contracts.
- `infra/` — local infrastructure: Neo4j, and the inference gateway and benchmarks.

Data, graphs, embeddings, checkpoints and results live outside Git under `LAB_DATA_ROOT`. Every source release is pinned by version and checksum, and each record keeps its source, release and source identifier, so results can be traced back to their inputs. I develop locally before moving experiments to larger compute environments.

## Development

Python 3.12 with one uv workspace and lock, Ruff, mypy and pytest. GitHub Actions runs the same checks, including Neo4j integration tests. Individual experiment READMEs document methods, commands and results.

Research notes: [arpitasaha.dev](https://arpitasaha.dev)

## Licence

[MIT](LICENSE). Third-party datasets and models retain their respective licences.
